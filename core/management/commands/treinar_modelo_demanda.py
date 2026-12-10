import os
import json
from datetime import datetime
import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error
from django.core.management.base import BaseCommand
from django.conf import settings

from core.models import MetricaConsumoRefeicao
from core.services.demand_forecasting_service import (
    DemandForecastingService,
    MODELOS_DIR,
    MODEL_PATH,
    METADATA_PATH,
)


def calcular_wape(y_true, y_pred) -> float:
    """
    WAPE: Weighted Absolute Percentage Error = sum(|y - y_hat|) / sum(y)
    Métrica padrão da indústria para previsão de demanda na cadeia de suprimentos.
    """
    denom = np.sum(y_true)
    if denom == 0:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom) * 100.0


class Command(BaseCommand):
    help = "Fase 3: Treina e valida os modelos de Machine Learning (LightGBM P50 e P85) com validação temporal (Walk-Forward)."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE(">>> Iniciando Fase 3: Treinamento e Validação da Inteligência Artificial..."))

        # 1. Carregar dados consolidados do Data Mart
        qs = MetricaConsumoRefeicao.objects.all().order_by("data_refeicao", "tipo_refeicao")
        total_amostras = qs.count()

        if total_amostras < 50:
            self.stdout.write(self.style.ERROR(
                f"Apenas {total_amostras} métricas no Data Mart. Execute 'manage.py consolidar_data_mart' primeiro."
            ))
            return

        self.stdout.write(f"1. Carregando {total_amostras} registros analíticos do Data Mart...")

        features_list = []
        targets_list = []

        for m in qs:
            feats = DemandForecastingService.extrair_features_turno(
                data_refeicao=m.data_refeicao,
                tipo_refeicao=m.tipo_refeicao,
                categoria_proteina=m.categoria_proteina_principal or "Bovina",
            )
            features_list.append(feats)
            targets_list.append(m.total_checkins)

        X = pd.DataFrame(features_list)
        y = np.array(targets_list)

        self.stdout.write(f"   -> Matriz de Features X formatada: {X.shape[0]} linhas x {X.shape[1]} colunas.")

        # 2. Validação Temporal (Time-Series Walk-Forward Validation)
        self.stdout.write("2. Executando Validação Temporal Walk-Forward (TimeSeriesSplit com 5 splits)...")
        tscv = TimeSeriesSplit(n_splits=5)
        fold = 1
        scores_wape = []
        scores_mae = []
        scores_mape = []

        for train_idx, val_idx in tscv.split(X):
            X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
            y_train, y_val = y[train_idx], y[val_idx]

            # Modelo de avaliação (P50 Mediana)
            model_eval = LGBMRegressor(
                objective="quantile",
                alpha=0.50,
                n_estimators=180,
                learning_rate=0.04,
                num_leaves=31,
                min_child_samples=10,
                random_state=42,
                verbose=-1,
            )
            model_eval.fit(X_train, y_train)
            preds = model_eval.predict(X_val)

            mae = mean_absolute_error(y_val, preds)
            mape = mean_absolute_percentage_error(y_val, preds) * 100.0
            wape = calcular_wape(y_val, preds)

            scores_mae.append(mae)
            scores_mape.append(mape)
            scores_wape.append(wape)

            self.stdout.write(
                f"   Fold {fold}: Treino={len(train_idx)} | Validação={len(val_idx)} -> "
                f"MAE={mae:.1f} comensais | MAPE={mape:.2f}% | WAPE={wape:.2f}%"
            )
            fold += 1

        media_mae = float(np.mean(scores_mae))
        media_mape = float(np.mean(scores_mape))
        media_wape = float(np.mean(scores_wape))

        self.stdout.write(self.style.SUCCESS(
            f"   -> RESULTADO MÉDIO DE VALIDAÇÃO TEMPORAL:\n"
            f"      - MAE Médio:  {media_mae:.2f} comensais\n"
            f"      - MAPE Médio: {media_mape:.2f}%\n"
            f"      - WAPE Médio: {media_wape:.2f}% (Excelente: < 4%)"
        ))

        # 3. Treinar modelos finais em todo o conjunto de dados
        self.stdout.write("3. Treinando modelos finais de produção P50 (Mediana) e P85 (Teto de Compras)...")

        model_p50 = LGBMRegressor(
            objective="quantile",
            alpha=0.50,
            n_estimators=250,
            learning_rate=0.03,
            num_leaves=31,
            min_child_samples=10,
            random_state=42,
            verbose=-1,
        )
        model_p50.fit(X, y)

        model_p85 = LGBMRegressor(
            objective="quantile",
            alpha=0.85,
            n_estimators=250,
            learning_rate=0.03,
            num_leaves=31,
            min_child_samples=10,
            random_state=42,
            verbose=-1,
        )
        model_p85.fit(X, y)

        # 4. Serializar e Salvar Artefatos Versionados
        self.stdout.write("4. Salvando artefatos do modelo em core/ai_models/...")
        os.makedirs(MODELOS_DIR, exist_ok=True)

        bundle = {
            "model_p50": model_p50,
            "model_p85": model_p85,
            "feature_names": list(X.columns),
            "versao": "1.0.0",
            "treinado_em": datetime.now().isoformat(),
            "metricas": {
                "mae": round(media_mae, 2),
                "mape": round(media_mape, 2),
                "wape": round(media_wape, 2),
            },
        }

        joblib.dump(bundle, MODEL_PATH)

        metadata = {
            "modelo_versao": "1.0.0",
            "algoritmo": "LightGBM Quantile Regressor",
            "treinado_em": bundle["treinado_em"],
            "total_amostras": total_amostras,
            "features": list(X.columns),
            "metricas_validacao": bundle["metricas"],
            "caminho_artefato": os.path.relpath(MODEL_PATH, settings.BASE_DIR).replace("\\", "/"),
        }

        with open(METADATA_PATH, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=4, ensure_ascii=False)

        # Limpar cache do serviço em runtime
        DemandForecastingService._modelo_carregado = None

        self.stdout.write(self.style.SUCCESS(
            f"   -> Modelo serializado com sucesso em {MODEL_PATH}\n"
            f"   -> Metadados gravados em {METADATA_PATH}"
        ))
        self.stdout.write(self.style.SUCCESS(">>> FASE 3 CONCLUÍDA COM SUCESSO!"))
