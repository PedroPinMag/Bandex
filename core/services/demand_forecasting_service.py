import hashlib
import hmac
import json
import logging
import os
import threading
from datetime import date
from typing import Any, Dict, Optional

import lightgbm as lgb
import numpy as np
import pandas as pd
from django.conf import settings

from core.constants import TipoRefeicao
from core.models import (
    CardapioRefeicao,
    CalendarioAcademico,
    MetricaConsumoRefeicao,
)

logger = logging.getLogger(__name__)


CATEGORIAS_PROTEINA_MAP = {
    "bovina": 0,
    "aves (frango)": 1,
    "frango": 1,
    "suína": 2,
    "suina": 2,
    "pescado": 3,
    "peixe": 3,
    "ovos": 4,
    "proteína vegetal": 5,
    "vegetal": 5,
    "outras carnes": 6,
    "outras": 6,
}

TIPO_REFEICAO_MAP = {
    TipoRefeicao.ALMOCO: 0,
    TipoRefeicao.JANTAR: 1,
    TipoRefeicao.CAFE: 2,
}

FALLBACK_MEDIA_TURNO = {
    TipoRefeicao.CAFE: 550.0,
    TipoRefeicao.ALMOCO: 2100.0,
    TipoRefeicao.JANTAR: 1400.0,
}

MODELOS_DIR = os.path.join(settings.BASE_DIR, "core", "ai_models")
MODEL_P50_PATH = os.path.join(MODELOS_DIR, "demand_forecaster_p50.txt")
MODEL_P85_PATH = os.path.join(MODELOS_DIR, "demand_forecaster_p85.txt")
METADATA_PATH = os.path.join(MODELOS_DIR, "metadata.json")

_MODELO_LOCK = threading.Lock()


def _calcular_sha256_arquivo(caminho: str) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()


class DemandForecastingService:
    """
    Serviço de Inferência e Treinamento do Modelo Preditivo de Demanda (Fase 3).
    Prediz P50 (estimativa mediana operacional) e P85 (margem de segurança para compras).
    """

    _modelo_carregado = None

    @classmethod
    def extrair_features_turno(
        cls,
        data_refeicao: date,
        tipo_refeicao: str,
        categoria_proteina: str = "Bovina",
    ) -> Dict[str, Any]:
        """
        Extrai o vetor completo de features temporais, acadêmicas e de lag histórico
        para inferência ou treino.
        """
        dia_sem = data_refeicao.weekday()
        mes = data_refeicao.month
        dia_mes = data_refeicao.day

        # Contexto do Calendário Acadêmico
        cal = CalendarioAcademico.objects.filter(data=data_refeicao).first()
        is_letivo = int(cal.is_letivo) if cal else int(dia_sem < 5)
        semana_sem = cal.semana_semestre if cal else (1 if is_letivo else 0)
        is_provas = int(cal.is_semana_provas) if cal else 0
        is_recesso = int(cal.is_recesso) if cal else 0
        is_feriado = int(cal.is_feriado) if cal else 0
        is_emenda = int(cal.is_emenda_feriado) if cal else 0

        # Features Categóricas Codificadas
        tipo_idx = TIPO_REFEICAO_MAP.get(tipo_refeicao, 0)
        cat_norm = (categoria_proteina or "Bovina").lower().strip()
        prot_idx = CATEGORIAS_PROTEINA_MAP.get(cat_norm, 0)

        # Lags Históricos do Data Mart (MetricaConsumoRefeicao)
        # 1. Média móvel das últimas 4 ocorrências no mesmo dia da semana e turno
        ultimas_ocorrencias = (
            MetricaConsumoRefeicao.objects.filter(
                data_refeicao__lt=data_refeicao,
                tipo_refeicao=tipo_refeicao,
            )
            .order_by("-data_refeicao")[:40]
        )
        mesmo_dia_checkins = [
            m.total_checkins
            for m in ultimas_ocorrencias
            if m.data_refeicao.weekday() == dia_sem
        ][:4]

        media_mesmo_dia = (
            float(np.mean(mesmo_dia_checkins))
            if mesmo_dia_checkins
            else FALLBACK_MEDIA_TURNO.get(tipo_refeicao, 1400.0)
        )

        # 2. Média histórica de público quando esta categoria de proteína foi servida neste turno
        historico_proteina = list(
            MetricaConsumoRefeicao.objects.filter(
                data_refeicao__lt=data_refeicao,
                tipo_refeicao=tipo_refeicao,
                categoria_proteina_principal__iexact=categoria_proteina,
            )
            .values_list("total_checkins", flat=True)[:15]
        )
        media_prato = (
            float(np.mean(historico_proteina))
            if historico_proteina
            else media_mesmo_dia
        )

        return {
            "dia_semana": dia_sem,
            "mes": mes,
            "dia_do_mes": dia_mes,
            "tipo_refeicao_idx": tipo_idx,
            "categoria_proteina_idx": prot_idx,
            "semana_semestre": semana_sem,
            "is_letivo": is_letivo,
            "is_semana_provas": is_provas,
            "is_recesso": is_recesso,
            "is_feriado": is_feriado,
            "is_emenda_feriado": is_emenda,
            "media_mesmo_dia_semana_4sem": media_mesmo_dia,
            "media_historica_prato": media_prato,
        }

    @classmethod
    def carregar_modelo(cls):
        """
        Carrega os boosters LightGBM P50 e P85 a partir de formato texto nativo (sem pickle/joblib),
        verificando previamente os hashes SHA-256 registrados em metadata.json.
        """
        if cls._modelo_carregado is not None:
            return cls._modelo_carregado

        with _MODELO_LOCK:
            if cls._modelo_carregado is not None:
                return cls._modelo_carregado

            if not (os.path.exists(MODEL_P50_PATH) and os.path.exists(MODEL_P85_PATH) and os.path.exists(METADATA_PATH)):
                return None

            try:
                with open(METADATA_PATH, "r", encoding="utf-8") as f:
                    metadata = json.load(f)

                hash_p50_esperado = str(metadata.get("sha256_p50") or "").strip().lower()
                hash_p85_esperado = str(metadata.get("sha256_p85") or "").strip().lower()
                if not hash_p50_esperado or not hash_p85_esperado:
                    logger.error("Manifesto de integridade de modelo ML ausente em %s.", METADATA_PATH)
                    return None

                hash_p50_real = _calcular_sha256_arquivo(MODEL_P50_PATH)
                hash_p85_real = _calcular_sha256_arquivo(MODEL_P85_PATH)
                if not (
                    hmac.compare_digest(hash_p50_real, hash_p50_esperado)
                    and hmac.compare_digest(hash_p85_real, hash_p85_esperado)
                ):
                    logger.error("Falha na verificação de integridade SHA-256 dos arquivos de modelo ML.")
                    return None

                cls._modelo_carregado = {
                    "model_p50": lgb.Booster(model_file=MODEL_P50_PATH),
                    "model_p85": lgb.Booster(model_file=MODEL_P85_PATH),
                    "feature_names": metadata.get("features") or [],
                    "versao": metadata.get("modelo_versao", "1.0.0"),
                }
                return cls._modelo_carregado
            except Exception:
                logger.exception("Falha ao carregar boosters LightGBM em %s", MODELOS_DIR)
        return None

    @classmethod
    def prever_demanda(
        cls,
        data_refeicao: date,
        tipo_refeicao: str,
        categoria_proteina: Optional[str] = None,
        cardapio: Optional[CardapioRefeicao] = None,
    ) -> Dict[str, Any]:
        """
        Executa a predição da quantidade de comensais para o turno informado.
        Retorna:
          - presenca_prevista_p50 (estimativa mediana para cozinha)
          - presenca_prevista_p85 (teto de segurança para compras)
          - metodo_utilizado ('MACHINE_LEARNING' ou 'HEURISTICA_FAILSAFE')
          - confianca_estimada
        """
        if not categoria_proteina:
            if cardapio and cardapio.proteina_principal:
                categoria_proteina = cardapio.proteina_principal.categoria_proteica or cardapio.proteina_principal.nome
            else:
                categoria_proteina = "Bovina"

        features = cls.extrair_features_turno(data_refeicao, tipo_refeicao, categoria_proteina)
        df_features = pd.DataFrame([features])

        modelo = cls.carregar_modelo()

        if modelo is not None and "model_p50" in modelo and "model_p85" in modelo:
            try:
                m_p50 = modelo["model_p50"]
                m_p85 = modelo["model_p85"]
                feature_names = modelo.get("feature_names") or list(df_features.columns)
                df_ord = df_features[feature_names]

                pred_50 = int(round(float(m_p50.predict(df_ord)[0])))
                pred_85 = int(round(float(m_p85.predict(df_ord)[0])))

                # Garantir limites físicos e monotonicidade P85 >= P50
                pred_50 = max(20, pred_50)
                pred_85 = max(pred_50, pred_85)

                return {
                    "data_refeicao": str(data_refeicao),
                    "tipo_refeicao": tipo_refeicao,
                    "categoria_proteina": categoria_proteina,
                    "presenca_prevista_p50": pred_50,
                    "presenca_prevista_p85": pred_85,
                    "metodo_utilizado": "MACHINE_LEARNING",
                    "versao_modelo": modelo.get("versao", "1.0.0"),
                    "features_utilizadas": features,
                }
            except Exception:
                logger.exception(
                    "Falha na inferência ML para %s (%s); acionando heurística failsafe.",
                    data_refeicao,
                    tipo_refeicao,
                )

        # Fallback Determinístico de Segurança (Fail-safe)
        base = features["media_mesmo_dia_semana_4sem"]
        fator_letivo = 1.0 if features["is_letivo"] else 0.30
        if features["is_semana_provas"]:
            fator_letivo = 1.18
        if features["is_feriado"]:
            fator_letivo = 0.20

        p50_fallback = int(round(base * fator_letivo))
        p85_fallback = int(round(p50_fallback * 1.08))

        return {
            "data_refeicao": str(data_refeicao),
            "tipo_refeicao": tipo_refeicao,
            "categoria_proteina": categoria_proteina,
            "presenca_prevista_p50": max(20, p50_fallback),
            "presenca_prevista_p85": max(20, p85_fallback),
            "metodo_utilizado": "HEURISTICA_FAILSAFE",
            "versao_modelo": "fallback-rule-v1",
            "features_utilizadas": features,
        }


    @classmethod
    def obter_status_modelo(cls) -> dict:
        import json
        from pathlib import Path
        from django.conf import settings
        from core.models import MetricaConsumoRefeicao

        ai_dir = Path(settings.BASE_DIR) / "core" / "ai_models"
        meta_path = ai_dir / "metadata.json"
        if not meta_path.exists():
            return {"disponivel": False, "motivo": "metadata.json não encontrado."}
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception as e:
            return {"disponivel": False, "motivo": f"Erro ao ler metadata.json: {e}"}

        return {
            "disponivel": True,
            "modelo_versao": meta.get("modelo_versao", "N/A"),
            "treinado_em": meta.get("treinado_em", "N/A"),
            "total_amostras": meta.get("total_amostras", 0),
            "metricas_validacao": meta.get("metricas_validacao", {}),
            "total_metricas_banco": MetricaConsumoRefeicao.objects.count(),
        }
