import csv
import io
import logging
from decimal import Decimal
from typing import Any, Dict, List

import openpyxl
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core.constants import CategoriaEstudante, StatusElegibilidade
from core.models import Estudante
from core.validators import validar_matricula_estrita

logger = logging.getLogger(__name__)


class StudentBatchService:
    MAX_BYTES = 5 * 1024 * 1024  # 5 MB

    @classmethod
    def _ler_linhas_csv(cls, conteudo: bytes) -> List[Dict[str, str]]:
        texto = None
        for enc in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                texto = conteudo.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if texto is None:
            raise ValidationError("Não foi possível decodificar o arquivo CSV.")

        amostra = texto[:2048]
        delim = ";" if amostra.count(";") >= amostra.count(",") else ","
        reader = csv.DictReader(io.StringIO(texto), delimiter=delim)
        if not reader.fieldnames:
            raise ValidationError("Arquivo CSV vazio ou sem cabeçalho.")
        return [
            {str(k).strip().lower(): ("" if v is None else str(v).strip()) for k, v in row.items() if k is not None}
            for row in reader
        ]

    @classmethod
    def _ler_linhas_xlsx(cls, arquivo_upload) -> List[Dict[str, str]]:
        arquivo_upload.seek(0)
        wb = openpyxl.load_workbook(arquivo_upload, read_only=True, data_only=True)
        try:
            ws = wb.active
            rows_iter = ws.iter_rows(values_only=True)
            try:
                cabecalho_raw = next(rows_iter)
            except StopIteration:
                raise ValidationError("Planilha XLSX vazia.")

            headers = [str(c).strip().lower() if c is not None else "" for c in cabecalho_raw]
            linhas = []
            for row in rows_iter:
                if not any(v is not None and str(v).strip() != "" for v in row):
                    continue
                item = {}
                for idx, h in enumerate(headers):
                    if not h:
                        continue
                    val = row[idx] if idx < len(row) else None
                    if val is None:
                        item[h] = ""
                    elif isinstance(val, int):
                        item[h] = str(val)
                    else:
                        item[h] = str(val).strip()
                linhas.append(item)
            return linhas
        finally:
            wb.close()

    @classmethod
    def validar_planilha(cls, arquivo_upload, max_bytes: int = MAX_BYTES) -> Dict[str, Any]:
        if not arquivo_upload:
            raise ValidationError("Selecione um arquivo CSV ou XLSX.")
        if getattr(arquivo_upload, "size", 0) > max_bytes:
            raise ValidationError("O arquivo excede o limite máximo de 5 MB.")

        nome = (getattr(arquivo_upload, "name", "") or "").lower()
        if nome.endswith(".csv"):
            conteudo = arquivo_upload.read()
            linhas_raw = cls._ler_linhas_csv(conteudo)
        elif nome.endswith(".xlsx"):
            linhas_raw = cls._ler_linhas_xlsx(arquivo_upload)
        else:
            raise ValidationError("Formato não suportado. Envie um arquivo .csv ou .xlsx.")

        if not linhas_raw:
            raise ValidationError("Nenhuma linha de dados encontrada na planilha.")

        erros_por_linha = []
        linhas_validas = []
        matriculas_vistas = set()

        for idx, row in enumerate(linhas_raw, start=2):
            mat = (row.get("matricula") or "").strip()
            nome_est = (row.get("nome_completo") or "").strip()
            cat = (row.get("categoria") or CategoriaEstudante.GERAL).strip().upper()
            status = (row.get("status_elegibilidade") or StatusElegibilidade.ATIVO).strip().upper()
            pronome = (row.get("pronome") or "Ele/Dele").strip() or "Ele/Dele"
            motivo = (row.get("motivo_inelegibilidade") or "").strip()

            erros_linha = []
            try:
                validar_matricula_estrita(mat)
            except ValidationError as e:
                erros_linha.append(str(e.message if hasattr(e, "message") else e))

            if mat in matriculas_vistas:
                erros_linha.append(f"Matrícula '{mat}' duplicada na planilha.")
            elif mat:
                matriculas_vistas.add(mat)

            if not nome_est:
                erros_linha.append("Nome completo é obrigatório.")
            if cat not in CategoriaEstudante.values:
                erros_linha.append(f"Categoria inválida '{cat}'.")
            if status not in StatusElegibilidade.values:
                erros_linha.append(f"Status inválido '{status}'.")

            if erros_linha:
                erros_por_linha.append({"linha": idx, "matricula": mat, "erros": erros_linha})
            else:
                linhas_validas.append({
                    "matricula": mat,
                    "nome_completo": nome_est[:200],
                    "categoria": cat,
                    "status_elegibilidade": status,
                    "pronome": pronome[:40],
                    "motivo_inelegibilidade": motivo[:255],
                })

        existentes = set(
            Estudante.objects.filter(matricula__in=[l["matricula"] for l in linhas_validas]).values_list("matricula", flat=True)
        )
        novos = [l for l in linhas_validas if l["matricula"] not in existentes]
        atualizacoes = [l for l in linhas_validas if l["matricula"] in existentes]

        return {
            "total_lidas": len(linhas_raw),
            "total_validas": len(linhas_validas),
            "novos": novos,
            "atualizacoes": atualizacoes,
            "linhas_validas": linhas_validas,
            "erros_por_linha": erros_por_linha,
        }

    @classmethod
    @transaction.atomic
    def aplicar_importacao(cls, linhas_validas: List[Dict[str, Any]], operador=None) -> Dict[str, int]:
        if not linhas_validas:
            raise ValidationError("Nenhuma linha válida para importar.")

        matriculas = [l["matricula"] for l in linhas_validas]
        existentes_map = {e.matricula: e for e in Estudante.objects.filter(matricula__in=matriculas)}

        para_criar = []
        para_atualizar = []
        agora = timezone.now()

        for item in linhas_validas:
            isento = item["categoria"] in (CategoriaEstudante.BOLSISTA, CategoriaEstudante.ALOJADO)
            if item["matricula"] in existentes_map:
                est = existentes_map[item["matricula"]]
                est.nome_completo = item["nome_completo"]
                est.categoria = item["categoria"]
                est.status_elegibilidade = item["status_elegibilidade"]
                est.pronome = item["pronome"]
                est.motivo_inelegibilidade = item["motivo_inelegibilidade"]
                if isento:
                    est.permite_dois_almocos_por_janta = True
                    est.permite_duas_jantas_por_almoco = True
                est.atualizado_em = agora
                para_atualizar.append(est)
            else:
                para_criar.append(
                    Estudante(
                        matricula=item["matricula"],
                        nome_completo=item["nome_completo"],
                        categoria=item["categoria"],
                        status_elegibilidade=item["status_elegibilidade"],
                        pronome=item["pronome"],
                        motivo_inelegibilidade=item["motivo_inelegibilidade"],
                        saldo=Decimal("0.00"),
                        permite_dois_almocos_por_janta=isento,
                        permite_duas_jantas_por_almoco=isento,
                    )
                )

        if para_criar:
            Estudante.objects.bulk_create(para_criar, batch_size=500)
        if para_atualizar:
            Estudante.objects.bulk_update(
                para_atualizar,
                [
                    "nome_completo",
                    "categoria",
                    "status_elegibilidade",
                    "pronome",
                    "motivo_inelegibilidade",
                    "permite_dois_almocos_por_janta",
                    "permite_duas_jantas_por_almoco",
                    "atualizado_em",
                ],
                batch_size=500,
            )

        logger.info(
            "Importação em lote executada por %s: %d criados, %d atualizados.",
            getattr(operador, "username", "sistema"),
            len(para_criar),
            len(para_atualizar),
        )
        return {"criados": len(para_criar), "atualizados": len(para_atualizar)}

    @classmethod
    @transaction.atomic
    def atualizar_elegibilidade_lote(
        cls,
        estudante_ids: List[int],
        novo_status: str,
        motivo: str = "",
        operador=None,
    ) -> int:
        if not estudante_ids:
            raise ValidationError("Selecione pelo menos um estudante.")
        if novo_status not in StatusElegibilidade.values:
            raise ValidationError("Status de elegibilidade inválido.")

        motivo_limpo = (motivo or "").strip()
        if novo_status != StatusElegibilidade.ATIVO and not motivo_limpo:
            raise ValidationError("Informe o motivo da alteração de elegibilidade.")

        atualizados = Estudante.objects.filter(pk__in=estudante_ids).update(
            status_elegibilidade=novo_status,
            motivo_inelegibilidade=motivo_limpo[:255] if novo_status != StatusElegibilidade.ATIVO else "",
            atualizado_em=timezone.now(),
        )
        logger.info(
            "Elegibilidade em lote (%s) aplicada a %d estudantes por %s.",
            novo_status,
            atualizados,
            getattr(operador, "username", "sistema"),
        )
        return atualizados
