import io
import logging
import math
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as xml_escape

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from django.db import transaction
from django.utils import timezone

from core.models import (
    CardapioRefeicao,
    ComponenteIngrediente,
    Insumo,
)
from core.services.demand_forecasting_service import DemandForecastingService

logger = logging.getLogger(__name__)


def _safe_excel_text(value: Any) -> str:
    text = "" if value is None else str(value)
    stripped = text.lstrip(" \t\r\n")
    if (stripped and stripped[0] in ("=", "+", "-", "@", "|")) or (text and text[0] in ("\t", "\r", "\n")):
        return f"'{text}"
    return text


def _set_safe_text_cell(ws, row: int, column: int, value: Any):
    cell = ws.cell(row=row, column=column, value=_safe_excel_text(value))
    cell.data_type = "s"
    return cell


class ProcurementService:
    """
    Motor de Cálculo de Compras e Gestão de Suprimentos (Fase 5 - Procurement & Bill of Materials).
    Converte as grades de cardápio e projeções de comensais (P85/P50) em ordens industriais de insumos
    aplicando as fórmulas de Engenharia de Alimentos:
      - Fator de Correção (FC) = Peso Bruto / Peso Líquido
      - PBP = PLP * FC
      - Demanda Bruta Total = Σ (N_comensais * PBP)
      - Ordem de Compra = max(0, DemandaBruta * (1 + MargemSegurança) + EstoqueMínimo - EstoqueAtual)
    Gera exportações em Excel (.xlsx) e relatórios executivos em PDF para fornecedores licitados.
    """

    @classmethod
    def calcular_ordem_compras(
        cls,
        data_inicio: date,
        data_fim: date,
        margem_seguranca: float = 0.04,
        split_proteina_animal: float = 0.88,
        usar_p85: bool = True,
        conferencia_estoque: Optional[Dict[int, float]] = None,
    ) -> Dict[str, Any]:
        """
        Calcula a explosão de Ficha Técnica (BOM) para todas as refeições no período informado.
        """
        if data_fim < data_inicio:
            raise ValueError("A data final deve ser maior ou igual à data inicial.")
        if (data_fim - data_inicio).days > 90:
            raise ValueError("O período máximo permitido para cálculo de compras é de 90 dias.")

        conferencia_estoque = conferencia_estoque or {}
        margem_seguranca = float(margem_seguranca)
        split_proteina_animal = float(split_proteina_animal)

        if not math.isfinite(margem_seguranca) or not (0.0 <= margem_seguranca <= 1.0):
            raise ValueError("A margem de segurança deve ser um número finito entre 0% e 100%.")
        if not math.isfinite(split_proteina_animal) or not (0.0 <= split_proteina_animal <= 1.0):
            raise ValueError("A proporção de proteína animal deve estar entre 0% e 100%.")
        for k, v in conferencia_estoque.items():
            fv = float(v)
            if not math.isfinite(fv) or fv < 0.0:
                raise ValueError("Os valores de conferência de estoque devem ser finitos e não negativos.")

        # Busca todos os cardápios cadastrados no período com pré-carregamento eficiente das FTPs
        cardapios = list(
            CardapioRefeicao.objects.filter(
                data_refeicao__gte=data_inicio,
                data_refeicao__lte=data_fim,
            )
            .select_related(
                "proteina_principal",
                "proteina_secundaria",
                "opcao_vegana",
                "guarnicao",
                "bebida",
                "fruta",
            )
            .prefetch_related(
                "acompanhamentos__itens_ficha_tecnica__insumo",
                "saladas__itens_ficha_tecnica__insumo",
                "bebidas__itens_ficha_tecnica__insumo",
                "sobremesas__itens_ficha_tecnica__insumo",
                "proteina_principal__itens_ficha_tecnica__insumo",
                "proteina_secundaria__itens_ficha_tecnica__insumo",
                "opcao_vegana__itens_ficha_tecnica__insumo",
                "guarnicao__itens_ficha_tecnica__insumo",
                "bebida__itens_ficha_tecnica__insumo",
                "fruta__itens_ficha_tecnica__insumo",
            )
            .order_by("data_refeicao", "tipo_refeicao")
        )

        demanda_bruta_por_insumo: Dict[int, float] = {}
        insumos_map: Dict[int, Insumo] = {}
        refeicoes_detalhes: List[Dict[str, Any]] = []

        total_comensais_previstos = 0

        for cardapio in cardapios:
            # Previsão de presença pela IA (Fase 3)
            cat_prot = (
                cardapio.proteina_principal.categoria_proteica
                if cardapio.proteina_principal and cardapio.proteina_principal.categoria_proteica
                else "Bovina"
            )
            previsao = DemandForecastingService.prever_demanda(
                data_refeicao=cardapio.data_refeicao,
                tipo_refeicao=cardapio.tipo_refeicao,
                categoria_proteina=cat_prot,
                cardapio=cardapio,
            )

            comensais_totais = previsao["presenca_prevista_p85"] if usar_p85 else previsao["presenca_prevista_p50"]
            total_comensais_previstos += comensais_totais

            # Divisão entre quem consome proteína animal e opção vegana
            comensais_animal = int(round(comensais_totais * split_proteina_animal))
            comensais_vegano = max(0, comensais_totais - comensais_animal)

            # Componentes e suas respectivas populações atendidas
            componentes_com_publico: List[Tuple[Optional[ComponenteCardapio], int]] = [
                (cardapio.proteina_principal, comensais_animal),
                (cardapio.opcao_vegana, comensais_vegano),
                (cardapio.guarnicao, comensais_totais),
            ]

            if cardapio.proteina_secundaria:
                # Se houver segunda proteína, divide o público animal
                comensais_cada_prot = int(round(comensais_animal / 2))
                componentes_com_publico[0] = (cardapio.proteina_principal, comensais_cada_prot)
                componentes_com_publico.append((cardapio.proteina_secundaria, comensais_cada_prot))

            for acomp in cardapio.acompanhamentos.all():
                componentes_com_publico.append((acomp, comensais_totais))

            for salada in cardapio.saladas.all():
                componentes_com_publico.append((salada, comensais_totais))

            bebidas = list(cardapio.bebidas.all()) or ([cardapio.bebida] if cardapio.bebida else [])
            for beb in bebidas:
                componentes_com_publico.append((beb, comensais_totais))

            sobremesas = list(cardapio.sobremesas.all()) or ([cardapio.fruta] if cardapio.fruta else [])
            for sob in sobremesas:
                componentes_com_publico.append((sob, comensais_totais))

            # Explosão da FTP: acumula a demanda bruta de cada insumo
            for comp, publico in componentes_com_publico:
                if not comp:
                    continue
                for item_ftp in comp.itens_ficha_tecnica.all():
                    insumo = item_ftp.insumo
                    insumos_map[insumo.pk] = insumo
                    demanda_turno = float(item_ftp.quantidade_bruta_porcao) * publico
                    demanda_bruta_por_insumo[insumo.pk] = (
                        demanda_bruta_por_insumo.get(insumo.pk, 0.0) + demanda_turno
                    )

            refeicoes_detalhes.append({
                "cardapio_id": cardapio.pk,
                "data_refeicao": cardapio.data_refeicao.isoformat(),
                "data_formatada": cardapio.data_refeicao.strftime("%d/%m/%Y"),
                "tipo_refeicao": cardapio.tipo_refeicao,
                "tipo_refeicao_display": cardapio.get_tipo_refeicao_display(),
                "proteina_principal_nome": cardapio.proteina_principal.nome if cardapio.proteina_principal else "-",
                "opcao_vegana_nome": cardapio.opcao_vegana.nome if cardapio.opcao_vegana else "-",
                "comensais_previstos": comensais_totais,
                "p50": previsao["presenca_prevista_p50"],
                "p85": previsao["presenca_prevista_p85"],
                "calorias_totais": float(cardapio.calorias_totais),
            })

        # Processa a necessidade de compras para cada insumo demandado
        itens_compras: List[Dict[str, Any]] = []
        custo_total_compra = 0.0
        custo_total_demanda_bruta = 0.0
        economia_estoque_atual = 0.0

        # Carrega também os insumos ativos que não tiveram demanda para permitir conferência completa de estoque se desejado
        from django.db.models import DecimalField, Q, Sum
        from django.db.models.functions import Coalesce
        from core.constants import StatusLote
        hoje_ref = timezone.localdate()
        todos_insumos = {
            i.pk: i
            for i in Insumo.objects.filter(ativo=True).annotate(
                saldo_util=Coalesce(
                    Sum(
                        "lotes__quantidade_atual",
                        filter=Q(lotes__status=StatusLote.ATIVO, lotes__data_validade__gte=hoje_ref),
                    ),
                    Decimal("0.000"),
                    output_field=DecimalField(max_digits=14, decimal_places=3),
                )
            )
        }
        insumos_alvo = set(demanda_bruta_por_insumo.keys()) | set(conferencia_estoque.keys())

        for insumo_id in sorted(insumos_alvo):
            insumo = todos_insumos.get(insumo_id)
            if not insumo:
                continue

            demanda_bruta = round(demanda_bruta_por_insumo.get(insumo_id, 0.0), 3)
            demanda_com_margem = round(demanda_bruta * (1.0 + margem_seguranca), 3)

            # Estoque físico considerado: usa valor de conferência rápida se informado, senão valor do banco
            if insumo_id in conferencia_estoque:
                estoque_atual = float(conferencia_estoque[insumo_id])
            else:
                estoque_atual = float(insumo.estoque_atual)

            estoque_minimo = float(insumo.estoque_minimo)
            custo_unitario = float(insumo.custo_unitario)

            # Fórmula oficial Bandex / Engenharia de Alimentos
            necessidade_liquida = demanda_com_margem + estoque_minimo - estoque_atual
            qtd_a_comprar = max(0.0, round(necessidade_liquida, 3))

            custo_item_total = round(qtd_a_comprar * custo_unitario, 2)
            custo_demanda_pura = round(demanda_bruta * custo_unitario, 2)

            custo_total_compra += custo_item_total
            custo_total_demanda_bruta += custo_demanda_pura
            economia_estoque_atual += min(demanda_com_margem, estoque_atual) * custo_unitario

            status_estoque = "CRITICO" if estoque_atual < estoque_minimo else ("ALERTA" if estoque_atual <= estoque_minimo * 1.2 else "OK")

            itens_compras.append({
                "insumo_id": insumo.pk,
                "codigo_sku": insumo.codigo_sku,
                "nome": insumo.nome,
                "categoria_codigo": insumo.categoria,
                "categoria_display": insumo.get_categoria_display(),
                "unidade_base": insumo.unidade_base,
                "fator_correcao": float(insumo.fator_correcao),
                "custo_unitario": custo_unitario,
                "demanda_bruta": demanda_bruta,
                "demanda_com_margem": demanda_com_margem,
                "estoque_atual": estoque_atual,
                "estoque_minimo": estoque_minimo,
                "qtd_a_comprar": qtd_a_comprar,
                "custo_total": custo_item_total,
                "lead_time_dias": insumo.lead_time_dias,
                "status_estoque": status_estoque,
                "precisa_comprar": qtd_a_comprar > 0.0,
            })

        # Agrupamento e subtotais por categoria de insumo (representando fornecedores licitados)
        categorias_agrupadas: Dict[str, Dict[str, Any]] = {}
        for item in itens_compras:
            cat_nome = item["categoria_display"]
            if cat_nome not in categorias_agrupadas:
                categorias_agrupadas[cat_nome] = {
                    "categoria_nome": cat_nome,
                    "categoria_codigo": item["categoria_codigo"],
                    "total_itens": 0,
                    "itens_a_comprar": 0,
                    "custo_total_categoria": 0.0,
                    "itens": [],
                }
            categorias_agrupadas[cat_nome]["total_itens"] += 1
            if item["precisa_comprar"]:
                categorias_agrupadas[cat_nome]["itens_a_comprar"] += 1
            categorias_agrupadas[cat_nome]["custo_total_categoria"] = round(
                categorias_agrupadas[cat_nome]["custo_total_categoria"] + item["custo_total"], 2
            )
            categorias_agrupadas[cat_nome]["itens"].append(item)

        resumo_categorias = sorted(
            list(categorias_agrupadas.values()),
            key=lambda x: x["custo_total_categoria"],
            reverse=True,
        )

        dias_cobertos = (data_fim - data_inicio).days + 1

        return {
            "periodo": {
                "data_inicio": data_inicio.isoformat(),
                "data_inicio_formatada": data_inicio.strftime("%d/%m/%Y"),
                "data_fim": data_fim.isoformat(),
                "data_fim_formatada": data_fim.strftime("%d/%m/%Y"),
                "total_dias": dias_cobertos,
            },
            "parametros": {
                "margem_seguranca_percentual": round(margem_seguranca * 100, 1),
                "split_proteina_animal_percentual": round(split_proteina_animal * 100, 1),
                "modelo_previsao_utilizado": "P85 (Segurança Estatística)" if usar_p85 else "P50 (Operacional Cozinha)",
            },
            "totais": {
                "total_refeicoes_planejadas": len(cardapios),
                "total_comensais_previstos": total_comensais_previstos,
                "total_insumos_analisados": len(itens_compras),
                "total_itens_comprar": sum(1 for i in itens_compras if i["precisa_comprar"]),
                "custo_total_compra": round(custo_total_compra, 2),
                "custo_demanda_bruta": round(custo_total_demanda_bruta, 2),
                "economia_estoque_atual": round(economia_estoque_atual, 2),
            },
            "resumo_por_categoria": resumo_categorias,
            "itens": itens_compras,
            "refeicoes": refeicoes_detalhes,
        }

    @classmethod
    @transaction.atomic
    def atualizar_estoque_fisico(
        cls,
        insumo_id: int,
        novo_estoque: float,
        operador=None,
    ) -> Insumo:
        """
        Atualiza o estoque atual de um insumo após conferência física.
        Quando um operador autenticado é informado, registra movimentação de ajuste
        no livro-razão e reconcilia os lotes ativos para manter a integridade FEFO.
        """
        try:
            novo_dec = Decimal(str(novo_estoque))
        except Exception:
            raise ValueError("Valor de estoque físico inválido.")

        if not novo_dec.is_finite() or novo_dec < Decimal("0.000"):
            raise ValueError("O estoque físico deve ser um número finito maior ou igual a zero.")

        novo_dec = round(novo_dec, 3)
        insumo = Insumo.objects.select_for_update().get(pk=insumo_id)
        saldo_anterior = insumo.estoque_atual
        diferenca = novo_dec - saldo_anterior

        if diferenca == Decimal("0.000"):
            return insumo

        from core.constants import StatusInventario, StatusLote, TipoMovimentacaoEstoque
        from core.models import InventarioEstoque, LoteInsumo, MovimentacaoEstoque
        from core.services.stock_engine_service import InventarioBloqueadoError

        locais_ids = list(
            LoteInsumo.objects.filter(insumo=insumo, status=StatusLote.ATIVO)
            .values_list("local_armazenamento_id", flat=True)
            .distinct()
        )
        if locais_ids and InventarioEstoque.objects.filter(
            local_id__in=locais_ids,
            status=StatusInventario.ABERTO,
        ).exists():
            raise InventarioBloqueadoError(
                "Operação bloqueada: existe um inventário aberto em andamento para o almoxarifado deste insumo."
            )

        if operador is not None:
            hoje = timezone.localtime(timezone.now()).date()
            lotes_ativos = list(
                LoteInsumo.objects.select_for_update()
                .filter(
                    insumo=insumo,
                    status=StatusLote.ATIVO,
                    data_validade__gte=hoje,
                )
                .order_by("data_validade", "criado_em")
            )

            movimentos_registrados = []
            saldo_corrente = saldo_anterior

            if diferenca < Decimal("0.000") and lotes_ativos:
                restante = abs(diferenca)
                for lote in lotes_ativos:
                    if restante <= Decimal("0.000"):
                        break
                    abate = min(lote.quantidade_atual, restante)
                    if abate > Decimal("0.000"):
                        lote.quantidade_atual -= abate
                        if lote.quantidade_atual == Decimal("0.000"):
                            lote.status = StatusLote.ESGOTADO
                        lote.save(update_fields=["quantidade_atual", "status", "atualizado_em"])

                        saldo_pos_lote = max(Decimal("0.000"), saldo_corrente - abate)
                        movimentos_registrados.append(
                            MovimentacaoEstoque(
                                insumo=insumo,
                                lote=lote,
                                local_origem=lote.local_armazenamento,
                                tipo=TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_FALTA,
                                quantidade=abate,
                                saldo_anterior=saldo_corrente,
                                saldo_posterior=saldo_pos_lote,
                                custo_unitario_momento=lote.custo_unitario_aquisicao,
                                valor_total_movimento=round(abate * lote.custo_unitario_aquisicao, 2),
                                operador=operador,
                                observacao_motivo="Ajuste rápido de conferência física via Painel de Compras/Suprimentos.",
                            )
                        )
                        saldo_corrente = saldo_pos_lote
                        restante -= abate

                if restante > Decimal("0.000"):
                    movimentos_registrados.append(
                        MovimentacaoEstoque(
                            insumo=insumo,
                            lote=None,
                            tipo=TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_FALTA,
                            quantidade=restante,
                            saldo_anterior=saldo_corrente,
                            saldo_posterior=novo_dec,
                            custo_unitario_momento=insumo.custo_unitario,
                            valor_total_movimento=round(restante * insumo.custo_unitario, 2),
                            operador=operador,
                            observacao_motivo="Ajuste complementar sem lote ativo correspondente.",
                        )
                    )
            elif diferenca > Decimal("0.000") and lotes_ativos:
                lote_ref = lotes_ativos[-1]
                lote_ref.quantidade_atual += diferenca
                lote_ref.save(update_fields=["quantidade_atual", "atualizado_em"])
                movimentos_registrados.append(
                    MovimentacaoEstoque(
                        insumo=insumo,
                        lote=lote_ref,
                        local_destino=lote_ref.local_armazenamento,
                        tipo=TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_SOBRA,
                        quantidade=diferenca,
                        saldo_anterior=saldo_anterior,
                        saldo_posterior=novo_dec,
                        custo_unitario_momento=insumo.custo_unitario,
                        valor_total_movimento=round(diferenca * insumo.custo_unitario, 2),
                        operador=operador,
                        observacao_motivo="Ajuste rápido de conferência física via Painel de Compras/Suprimentos.",
                    )
                )
            else:
                tipo_mov = (
                    TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_SOBRA
                    if diferenca > Decimal("0.000")
                    else TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_FALTA
                )
                qtd_abs = abs(diferenca)
                movimentos_registrados.append(
                    MovimentacaoEstoque(
                        insumo=insumo,
                        lote=None,
                        tipo=tipo_mov,
                        quantidade=qtd_abs,
                        saldo_anterior=saldo_anterior,
                        saldo_posterior=novo_dec,
                        custo_unitario_momento=insumo.custo_unitario,
                        valor_total_movimento=round(qtd_abs * insumo.custo_unitario, 2),
                        operador=operador,
                        observacao_motivo="Ajuste rápido de conferência física via Painel de Compras/Suprimentos.",
                    )
                )

            insumo.estoque_atual = novo_dec
            insumo.save(update_fields=["estoque_atual", "atualizado_em"])
            for mov in movimentos_registrados:
                mov.save()
            return insumo

        insumo.estoque_atual = novo_dec
        insumo.save(update_fields=["estoque_atual", "atualizado_em"])
        return insumo

    @classmethod
    def gerar_planilha_excel(cls, dados_compras: Dict[str, Any]) -> io.BytesIO:
        """
        Gera uma planilha Excel (.xlsx) altamente profissional, formatada para envio
        aos fornecedores e prestação de contas com Fórmulas e Estilos Bandex.
        """
        wb = openpyxl.Workbook()

        # Paleta de cores corporativa Bandex
        fill_header = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")  # Slate 800
        fill_sub_header = PatternFill(start_color="334155", end_color="334155", fill_type="solid")  # Slate 700
        fill_category_band = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")  # Slate 100
        fill_highlight = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid")  # Emerald 50
        fill_warning = PatternFill(start_color="FEF2F2", end_color="FEF2F2", fill_type="solid")  # Red 50

        font_title = Font(name="Calibri", size=16, bold=True, color="1E293B")
        font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        font_bold = Font(name="Calibri", size=10, bold=True, color="000000")
        font_regular = Font(name="Calibri", size=10, color="000000")
        font_danger = Font(name="Calibri", size=10, bold=True, color="DC2626")

        border_thin = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )
        border_total = Border(
            top=Side(style="thin", color="000000"),
            bottom=Side(style="double", color="000000"),
        )

        align_center = Alignment(horizontal="center", vertical="center")
        align_right = Alignment(horizontal="right", vertical="center")
        align_left = Alignment(horizontal="left", vertical="center")

        # -------------------------------------------------------------
        # ABA 1: ORDEM DE COMPRA POR INSUMO
        # -------------------------------------------------------------
        ws_ordem = wb.active
        ws_ordem.title = "Ordem de Compras"
        ws_ordem.views.sheetView[0].showGridLines = True

        # Título do Relatório
        ws_ordem["A1"] = "RESTAURANTE UNIVERSITÁRIO BANDEX - MAPA DE ORDEM DE COMPRAS"
        ws_ordem["A1"].font = font_title
        ws_ordem["A2"] = f"Período de Execução: {dados_compras['periodo']['data_inicio_formatada']} a {dados_compras['periodo']['data_fim_formatada']} | Comensais Previstos: {dados_compras['totais']['total_comensais_previstos']:,} ({dados_compras['parametros']['modelo_previsao_utilizado']})"
        ws_ordem["A2"].font = Font(name="Calibri", size=11, italic=True, color="64748B")

        headers = [
            "Código SKU",
            "Categoria",
            "Nome do Insumo",
            "Unidade",
            "Fator Corr. (FC)",
            "Demanda Bruta",
            "Margem Seg. (+4%)",
            "Estoque Atual",
            "Estoque Mínimo",
            "Qtd a Comprar",
            "Custo Unitário (R$)",
            "Custo Total (R$)",
            "Status Estoque",
        ]

        row_num = 4
        for col_idx, header in enumerate(headers, start=1):
            cell = ws_ordem.cell(row=row_num, column=col_idx, value=header)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = align_center
            cell.border = border_thin

        row_num += 1
        itens_ordenados = sorted(dados_compras["itens"], key=lambda x: (x["categoria_display"], x["nome"]))

        for item in itens_ordenados:
            _set_safe_text_cell(ws_ordem, row_num, 1, item["codigo_sku"]).alignment = align_center
            _set_safe_text_cell(ws_ordem, row_num, 2, item["categoria_display"]).alignment = align_left
            _set_safe_text_cell(ws_ordem, row_num, 3, item["nome"]).alignment = align_left
            _set_safe_text_cell(ws_ordem, row_num, 4, item["unidade_base"]).alignment = align_center

            c_fc = ws_ordem.cell(row=row_num, column=5, value=item["fator_correcao"])
            c_fc.number_format = "0.000"
            c_fc.alignment = align_right

            c_db = ws_ordem.cell(row=row_num, column=6, value=item["demanda_bruta"])
            c_db.number_format = "#,##0.000"
            c_db.alignment = align_right

            c_dm = ws_ordem.cell(row=row_num, column=7, value=item["demanda_com_margem"])
            c_dm.number_format = "#,##0.000"
            c_dm.alignment = align_right

            c_ea = ws_ordem.cell(row=row_num, column=8, value=item["estoque_atual"])
            c_ea.number_format = "#,##0.000"
            c_ea.alignment = align_right

            c_em = ws_ordem.cell(row=row_num, column=9, value=item["estoque_minimo"])
            c_em.number_format = "#,##0.000"
            c_em.alignment = align_right

            c_qc = ws_ordem.cell(row=row_num, column=10, value=item["qtd_a_comprar"])
            c_qc.number_format = "#,##0.000"
            c_qc.alignment = align_right
            c_qc.font = font_bold if item["precisa_comprar"] else font_regular
            if item["precisa_comprar"]:
                c_qc.fill = fill_highlight

            c_cu = ws_ordem.cell(row=row_num, column=11, value=item["custo_unitario"])
            c_cu.number_format = "R$ #,##0.00"
            c_cu.alignment = align_right

            c_ct = ws_ordem.cell(row=row_num, column=12, value=item["custo_total"])
            c_ct.number_format = "R$ #,##0.00"
            c_ct.alignment = align_right
            c_ct.font = font_bold if item["precisa_comprar"] else font_regular

            c_st = _set_safe_text_cell(ws_ordem, row_num, 13, item["status_estoque"])
            c_st.alignment = align_center
            if item["status_estoque"] == "CRITICO":
                c_st.font = font_danger
                c_st.fill = fill_warning

            for col_idx in range(1, 14):
                ws_ordem.cell(row=row_num, column=col_idx).border = border_thin

            row_num += 1

        # Linha de Totais da Ordem de Compras
        total_row = row_num
        ws_ordem.cell(row=total_row, column=1, value="TOTAL GERAL").font = font_bold
        ws_ordem.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=9)
        ws_ordem.cell(row=total_row, column=1).alignment = align_right

        total_formula = f"=SUM(L5:L{total_row - 1})" if total_row > 5 else 0.0
        c_total_val = ws_ordem.cell(
            row=total_row, column=12, value=total_formula
        )
        c_total_val.number_format = "R$ #,##0.00"
        c_total_val.font = font_bold
        c_total_val.alignment = align_right
        c_total_val.border = border_total

        # Ajuste dinâmico de largura de colunas
        for col in ws_ordem.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws_ordem.column_dimensions[col_letter].width = max(max_len + 3, 12)

        # -------------------------------------------------------------
        # ABA 2: RESUMO POR CATEGORIA / FORNECEDOR
        # -------------------------------------------------------------
        ws_fornec = wb.create_sheet(title="Resumo Fornecedores")
        ws_fornec.views.sheetView[0].showGridLines = True

        ws_fornec["A1"] = "RESUMO ORÇAMENTÁRIO POR CATEGORIA DE INSUMO / FORNECEDOR"
        ws_fornec["A1"].font = font_title
        ws_fornec["A2"] = f"Total Geral Previsto: R$ {dados_compras['totais']['custo_total_compra']:,.2f}"
        ws_fornec["A2"].font = Font(name="Calibri", size=11, bold=True, color="10B981")

        fornec_headers = ["Categoria de Fornecimento", "Total Itens", "Itens c/ Compra", "Total Orçamento (R$)", "% do Pedido"]
        for col_idx, h in enumerate(fornec_headers, start=1):
            c = ws_fornec.cell(row=4, column=col_idx, value=h)
            c.font = font_header
            c.fill = fill_sub_header
            c.alignment = align_center
            c.border = border_thin

        f_row = 5
        custo_global = max(0.01, dados_compras["totais"]["custo_total_compra"])

        for cat in dados_compras["resumo_por_categoria"]:
            _set_safe_text_cell(ws_fornec, f_row, 1, cat["categoria_nome"]).font = font_bold
            ws_fornec.cell(row=f_row, column=2, value=cat["total_itens"]).alignment = align_center
            ws_fornec.cell(row=f_row, column=3, value=cat["itens_a_comprar"]).alignment = align_center

            c_c = ws_fornec.cell(row=f_row, column=4, value=cat["custo_total_categoria"])
            c_c.number_format = "R$ #,##0.00"
            c_c.alignment = align_right

            pct = cat["custo_total_categoria"] / custo_global
            c_p = ws_fornec.cell(row=f_row, column=5, value=pct)
            c_p.number_format = "0.0%"
            c_p.alignment = align_right

            for col_idx in range(1, 6):
                ws_fornec.cell(row=f_row, column=col_idx).border = border_thin
            f_row += 1

        for col in ws_fornec.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws_fornec.column_dimensions[col_letter].width = max(max_len + 3, 15)

        # -------------------------------------------------------------
        # ABA 3: REFEIÇÕES ATENDIDAS
        # -------------------------------------------------------------
        ws_ref = wb.create_sheet(title="Refeições Planejadas")
        ws_ref.views.sheetView[0].showGridLines = True

        ws_ref["A1"] = "GRADE DE REFEIÇÕES ATENDIDAS NESTA ORDEM DE COMPRA"
        ws_ref["A1"].font = font_title

        ref_headers = ["Data", "Turno", "Proteína Principal", "Opção Vegana", "Comensais (P85)", "Calorias (kcal)"]
        for col_idx, h in enumerate(ref_headers, start=1):
            c = ws_ref.cell(row=3, column=col_idx, value=h)
            c.font = font_header
            c.fill = fill_sub_header
            c.alignment = align_center
            c.border = border_thin

        r_row = 4
        for r in dados_compras["refeicoes"]:
            _set_safe_text_cell(ws_ref, r_row, 1, r["data_formatada"]).alignment = align_center
            _set_safe_text_cell(ws_ref, r_row, 2, r["tipo_refeicao_display"]).alignment = align_center
            _set_safe_text_cell(ws_ref, r_row, 3, r["proteina_principal_nome"]).alignment = align_left
            _set_safe_text_cell(ws_ref, r_row, 4, r["opcao_vegana_nome"]).alignment = align_left

            c_com = ws_ref.cell(row=r_row, column=5, value=r["comensais_previstos"])
            c_com.number_format = "#,##0"
            c_com.alignment = align_right

            c_kc = ws_ref.cell(row=r_row, column=6, value=r["calorias_totais"])
            c_kc.number_format = "#,##0.0"
            c_kc.alignment = align_right

            for col_idx in range(1, 7):
                ws_ref.cell(row=r_row, column=col_idx).border = border_thin
            r_row += 1

        for col in ws_ref.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws_ref.column_dimensions[col_letter].width = max(max_len + 3, 15)

        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer

    @classmethod
    def gerar_documento_pdf(cls, dados_compras: Dict[str, Any]) -> io.BytesIO:
        """
        Gera um documento PDF oficial em formato paisagem (Landscape A4)
        contendo o mapa detalhado de suprimentos, ordens por categoria e assinaturas.
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=landscape(A4),
            rightMargin=1.5 * cm,
            leftMargin=1.5 * cm,
            topMargin=1.5 * cm,
            bottomMargin=1.5 * cm,
        )

        styles = getSampleStyleSheet()

        style_title = ParagraphStyle(
            name="TitleStyle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            textColor=colors.HexColor("#0F172A"),
        )
        style_subtitle = ParagraphStyle(
            name="SubTitleStyle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#475569"),
        )
        style_th = ParagraphStyle(
            name="TableHeaderStyle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            alignment=1,  # Center
            textColor=colors.white,
        )
        style_td = ParagraphStyle(
            name="TableCellStyle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=9,
            textColor=colors.HexColor("#1E293B"),
        )
        style_td_right = ParagraphStyle(
            name="TableCellRightStyle",
            parent=style_td,
            alignment=2,  # Right
        )
        style_td_bold_right = ParagraphStyle(
            name="TableCellBoldRightStyle",
            parent=style_td,
            fontName="Helvetica-Bold",
            alignment=2,  # Right
        )

        story = []

        # Cabeçalho Institucional
        story.append(Paragraph("UNIVERSIDADE PÚBLICA — RESTAURANTE UNIVERSITÁRIO BANDEX", style_title))
        sub_text = (
            f"<b>MAPA INSTITUCIONAL DE ORDEM DE COMPRAS &amp; SUPRIMENTOS (MÓDULO DE IA)</b><br/>"
            f"Período: {xml_escape(str(dados_compras['periodo']['data_inicio_formatada']))} a {xml_escape(str(dados_compras['periodo']['data_fim_formatada']))} "
            f"({dados_compras['periodo']['total_dias']} dias) | "
            f"Total de Comensais Previstos: {dados_compras['totais']['total_comensais_previstos']:,} | "
            f"Margem de Segurança: {xml_escape(str(dados_compras['parametros']['margem_seguranca_percentual']))}% | "
            f"Emitido em: {timezone.localtime(timezone.now()).strftime('%d/%m/%Y às %H:%M')}"
        )
        story.append(Paragraph(sub_text, style_subtitle))
        story.append(Spacer(1, 0.4 * cm))

        # Quadro de Indicadores Resumidos
        totais = dados_compras["totais"]
        kpi_data = [
            [
                Paragraph("<b>Refeições Programadas:</b>", style_td),
                Paragraph(str(totais["total_refeicoes_planejadas"]), style_td_bold_right),
                Paragraph("<b>Insumos Demandados:</b>", style_td),
                Paragraph(str(totais["total_insumos_analisados"]), style_td_bold_right),
                Paragraph("<b>Itens com Compra Ativa:</b>", style_td),
                Paragraph(str(totais["total_itens_comprar"]), style_td_bold_right),
                Paragraph("<b>Custo Total Estimado:</b>", style_td),
                Paragraph(f"R$ {totais['custo_total_compra']:,.2f}", style_td_bold_right),
            ]
        ]
        t_kpi = Table(kpi_data, colWidths=[3.2 * cm, 1.8 * cm, 3.2 * cm, 1.8 * cm, 3.2 * cm, 1.8 * cm, 3.2 * cm, 3.5 * cm])
        t_kpi.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t_kpi)
        story.append(Spacer(1, 0.5 * cm))

        # Tabela Detalhada de Itens a Comprar
        headers_table = [
            Paragraph("SKU", style_th),
            Paragraph("Categoria", style_th),
            Paragraph("Nome do Insumo", style_th),
            Paragraph("Unid.", style_th),
            Paragraph("FC", style_th),
            Paragraph("Demanda Bruta", style_th),
            Paragraph("Demanda + Margem", style_th),
            Paragraph("Estoque Físico", style_th),
            Paragraph("Estoque Mín.", style_th),
            Paragraph("Qtd Comprar", style_th),
            Paragraph("Custo Unit.", style_th),
            Paragraph("Custo Total", style_th),
        ]

        table_rows = [headers_table]

        itens_a_exibir = sorted(dados_compras["itens"], key=lambda x: (x["categoria_display"], x["nome"]))

        for item in itens_a_exibir:
            cor_qtd = colors.HexColor("#047857") if item["precisa_comprar"] else colors.HexColor("#64748B")
            p_qtd = Paragraph(
                f"<b>{item['qtd_a_comprar']:,.3f}</b>",
                ParagraphStyle("P_QTD", parent=style_td_bold_right, textColor=cor_qtd),
            )

            row = [
                Paragraph(xml_escape(str(item["codigo_sku"])), style_td),
                Paragraph(xml_escape(str(item["categoria_display"])[:20]), style_td),
                Paragraph(xml_escape(str(item["nome"])[:32]), style_td),
                Paragraph(xml_escape(str(item["unidade_base"])), ParagraphStyle("P_UN", parent=style_td, alignment=1)),
                Paragraph(f"{item['fator_correcao']:.3f}", style_td_right),
                Paragraph(f"{item['demanda_bruta']:,.3f}", style_td_right),
                Paragraph(f"{item['demanda_com_margem']:,.3f}", style_td_right),
                Paragraph(f"{item['estoque_atual']:,.3f}", style_td_right),
                Paragraph(f"{item['estoque_minimo']:,.3f}", style_td_right),
                p_qtd,
                Paragraph(f"R$ {item['custo_unitario']:.2f}", style_td_right),
                Paragraph(f"R$ {item['custo_total']:,.2f}", style_td_bold_right),
            ]
            table_rows.append(row)

        # Linha Totalizadora
        row_total = [
            Paragraph("<b>TOTAL GERAL</b>", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph("", style_td),
            Paragraph(f"<b>R$ {totais['custo_total_compra']:,.2f}</b>", style_td_bold_right),
        ]
        table_rows.append(row_total)

        col_widths = [
            2.0 * cm,  # SKU
            3.0 * cm,  # Categoria
            5.8 * cm,  # Nome
            1.2 * cm,  # Unid
            1.3 * cm,  # FC
            2.2 * cm,  # Demanda Bruta
            2.3 * cm,  # Demanda Margem
            2.0 * cm,  # Estoque Físico
            1.8 * cm,  # Estoque Mín
            2.2 * cm,  # Qtd Comprar
            2.0 * cm,  # Custo Unit
            2.5 * cm,  # Custo Total
        ]

        t_itens = Table(table_rows, colWidths=col_widths, repeatRows=1)
        t_style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("INNERGRID", (0, 0), (-1, -2), 0.3, colors.HexColor("#E2E8F0")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F1F5F9")),
            ("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#0F172A")),
        ]

        # Zebrado nas linhas
        for i in range(1, len(table_rows) - 1):
            if i % 2 == 0:
                t_style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F8FAFC")))

        t_itens.setStyle(TableStyle(t_style))
        story.append(t_itens)
        story.append(Spacer(1, 0.8 * cm))

        # Bloco de Assinaturas Institucionais
        signatures_data = [
            [
                Paragraph("____________________________________________<br/><b>Nutricionista Responsável Técnico</b><br/>CRN / Matrícula Funcional", style_subtitle),
                Paragraph("____________________________________________<br/><b>Gestão de Suprimentos & Almoxarifado</b><br/>Aprovado para Cotação / Licitação", style_subtitle),
            ]
        ]
        t_sig = Table(signatures_data, colWidths=[13.5 * cm, 13.5 * cm])
        t_sig.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))

        story.append(KeepTogether([t_sig]))

        doc.build(story)
        buffer.seek(0)
        return buffer
