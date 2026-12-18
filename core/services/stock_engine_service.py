import logging
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple, Union

from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.constants import StatusInventario, StatusLote, TipoMovimentacaoEstoque
from core.models import (
    AlmoxarifadoLocal,
    Fornecedor,
    Insumo,
    InventarioEstoque,
    LoteInsumo,
    MovimentacaoEstoque,
    RequisicaoProducao,
)

logger = logging.getLogger(__name__)


# ==============================================================================
# EXCEÇÕES DE DOMÍNIO DO MOTOR DE ESTOQUE
# ==============================================================================

class EstoqueException(Exception):
    """Exceção base para operações de estoque."""
    pass


class EstoqueInsuficienteError(EstoqueException):
    """Lançada quando a quantidade requerida de um insumo excede os lotes ativos válidos."""
    pass


class LoteInvalidoError(EstoqueException):
    """Lançada quando um lote informado não existe, está vencido ou não pertence ao insumo."""
    pass


class RequisicaoJaDispensadaError(EstoqueException):
    """Lançada ao tentar dispensar uma requisição de produção que já foi atendida/finalizada."""
    pass


class InventarioBloqueadoError(EstoqueException):
    """Lançada ao tentar movimentar insumos em um local atualmente em auditoria/inventário."""
    pass


_CHAVE_NFE_RE = re.compile(r"^\d{44}$")


def _sanitizar_log(valor: Any) -> str:
    return re.sub(r"[\r\n]+", " ", str(valor or "")).strip()


def _validar_decimal_estoque(
    valor: Any,
    casas: int = 3,
    permitir_zero: bool = False,
    maximo: Decimal = Decimal("999999.999"),
    campo: str = "quantidade",
) -> Decimal:
    try:
        dec = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        raise EstoqueException(f"Valor inválido informado para {campo}.")

    if not dec.is_finite():
        raise EstoqueException(f"O campo {campo} deve ser um número finito.")

    quant = Decimal("1").scaleb(-casas)
    dec = dec.quantize(quant, rounding=ROUND_HALF_UP)
    zero = Decimal("0").quantize(quant)

    if permitir_zero:
        if dec < zero:
            raise EstoqueException(f"O campo {campo} não pode ser negativo.")
    else:
        if dec <= zero:
            raise EstoqueException(f"O campo {campo} deve ser estritamente positivo.")

    if dec > maximo:
        raise EstoqueException(f"O campo {campo} excede o limite máximo permitido.")
    return dec


def _verificar_local_em_inventario(local_id: int) -> None:
    if InventarioEstoque.objects.filter(
        local_id=local_id,
        status=StatusInventario.ABERTO,
    ).exists():
        raise InventarioBloqueadoError(
            "Operação bloqueada: o local de armazenamento está com inventário físico em andamento."
        )


# ==============================================================================
# SERVIÇO PRINCIPAL: MOTOR DE ESTOQUE & LIVRO-RAZÃO (STOCK LEDGER)
# ==============================================================================

class StockEngineService:
    """
    Motor Transacional de Controle de Almoxarifado e Estoque (Fase 3).
    Garante integridade contábil e sanitária com:
      - Despacho FEFO (First Expire, First Out) ordenado por data de validade estrita.
      - Recálculo contábil de Preço Médio Ponderado (PMP) na entrada de NF-e.
      - Livro-Razão Imutável (MovimentacaoEstoque) auditando cada grama movimentada.
      - Bloqueio pessimista com `select_for_update()` sob transação atômica.
    """

    @classmethod
    def registrar_entrada_nf(
        cls,
        fornecedor_id: int,
        numero_nota_fiscal: str,
        chave_acesso_nfe: str,
        data_emissao: date,
        itens: List[Dict[str, Any]],
        operador,
        observacoes: str = "",
    ) -> Dict[str, Any]:
        """
        Registra a entrada de mercadorias no almoxarifado a partir de uma Nota Fiscal (NF-e).
        Cria os lotes físicos (LoteInsumo), recalcula o PMP do insumo e grava o lançamento no ledger.

        Estrutura esperada de cada item em `itens`:
        {
            "insumo_id": int,
            "numero_lote": str,
            "local_armazenamento_id": int,
            "data_validade": date | str (YYYY-MM-DD),
            "data_fabricacao": Optional[date | str],
            "quantidade": Decimal | float,
            "custo_unitario": Decimal | float,
        }
        """
        if not itens:
            raise EstoqueException("A entrada de nota fiscal deve conter pelo menos um item.")
        if operador is None:
            raise EstoqueException("Operador obrigatório para registrar entrada de nota fiscal.")

        fornecedor = Fornecedor.objects.filter(pk=fornecedor_id, ativo=True).first()
        if not fornecedor:
            raise EstoqueException(f"Fornecedor ID {fornecedor_id} não encontrado ou inativo.")

        numero_nota_fiscal = str(numero_nota_fiscal or "").strip()
        if not numero_nota_fiscal:
            raise EstoqueException("O número da nota fiscal é obrigatório.")

        chave_acesso_nfe = re.sub(r"\s+", "", str(chave_acesso_nfe or ""))
        if chave_acesso_nfe and not _CHAVE_NFE_RE.fullmatch(chave_acesso_nfe):
            raise EstoqueException("A chave de acesso da NF-e deve conter exatamente 44 dígitos numéricos.")

        hoje = timezone.localtime(timezone.now()).date()

        if LoteInsumo.objects.filter(
            fornecedor=fornecedor,
            numero_nota_fiscal=numero_nota_fiscal,
        ).exists():
            raise EstoqueException(
                f"A Nota Fiscal '{numero_nota_fiscal}' já foi lançada anteriormente para este fornecedor."
            )

        if chave_acesso_nfe and LoteInsumo.objects.filter(chave_acesso_nfe=chave_acesso_nfe).exists():
            raise EstoqueException("Esta chave de acesso da NF-e já foi registrada anteriormente no estoque.")

        lotes_criados = []
        movimentacoes = []
        valor_total_nota = Decimal("0.00")

        itens_ordenados = sorted(
            enumerate(itens, 1),
            key=lambda par: (
                int(par[1].get("insumo_id"))
                if str(par[1].get("insumo_id", "")).isdigit()
                else 0
            ),
        )

        with transaction.atomic():
            for idx, raw_item in itens_ordenados:
                insumo_id = raw_item.get("insumo_id")
                insumo = Insumo.objects.select_for_update().filter(pk=insumo_id).first()
                if not insumo:
                    raise EstoqueException(f"Item #{idx}: Insumo ID {insumo_id} não cadastrado.")

                local_id = raw_item.get("local_armazenamento_id")
                local = AlmoxarifadoLocal.objects.filter(pk=local_id, ativo=True).first()
                if not local:
                    raise EstoqueException(f"Item #{idx}: Local de armazenamento ID {local_id} não encontrado ou inativo.")

                _verificar_local_em_inventario(local.pk)

                qtd = _validar_decimal_estoque(
                    raw_item.get("quantidade"),
                    casas=3,
                    permitir_zero=False,
                    campo=f"quantidade do item #{idx} ({insumo.nome})",
                )
                custo_unit = _validar_decimal_estoque(
                    raw_item.get("custo_unitario"),
                    casas=4,
                    permitir_zero=True,
                    maximo=Decimal("999999.9999"),
                    campo=f"custo unitário do item #{idx} ({insumo.nome})",
                )

                num_lote = str(raw_item.get("numero_lote", "")).strip()
                if not num_lote:
                    raise EstoqueException(f"Item #{idx} ({insumo.nome}): O número do lote do fabricante é obrigatório.")

                # Valida datas
                val_dt = raw_item.get("data_validade")
                if isinstance(val_dt, str):
                    try:
                        val_dt = datetime.strptime(val_dt.strip(), "%Y-%m-%d").date()
                    except ValueError:
                        raise EstoqueException(f"Item #{idx} ({insumo.nome}): Data de validade inválida.")
                if not isinstance(val_dt, date):
                    raise EstoqueException(f"Item #{idx} ({insumo.nome}): A data de validade é obrigatória.")
                if val_dt < hoje:
                    raise EstoqueException(
                        f"Item #{idx} ({insumo.nome}): Não é permitido dar entrada em lote já vencido ({val_dt:%d/%m/%Y})."
                    )

                fab_dt = raw_item.get("data_fabricacao")
                if isinstance(fab_dt, str) and fab_dt.strip():
                    try:
                        fab_dt = datetime.strptime(fab_dt.strip(), "%Y-%m-%d").date()
                    except ValueError:
                        raise EstoqueException(f"Item #{idx} ({insumo.nome}): Data de fabricação inválida.")
                elif not isinstance(fab_dt, date):
                    fab_dt = None

                if fab_dt and fab_dt > val_dt:
                    raise EstoqueException(
                        f"Item #{idx} ({insumo.nome}): A data de fabricação não pode ser posterior à validade."
                    )

                # 1. Cria LoteInsumo
                lote = LoteInsumo.objects.create(
                    insumo=insumo,
                    numero_lote=num_lote,
                    fornecedor=fornecedor,
                    local_armazenamento=local,
                    data_fabricacao=fab_dt,
                    data_validade=val_dt,
                    quantidade_inicial=qtd,
                    quantidade_atual=qtd,
                    custo_unitario_aquisicao=custo_unit,
                    status=StatusLote.ATIVO,
                    numero_nota_fiscal=numero_nota_fiscal,
                    chave_acesso_nfe=chave_acesso_nfe,
                )
                lotes_criados.append(lote)

                # 2. Recálculo do Preço Médio Ponderado (PMP):
                # PMP_novo = ((Qtd_ant * PMP_ant) + (Qtd_ent * Custo_ent)) / (Qtd_ant + Qtd_ent)
                saldo_anterior = insumo.estoque_atual
                saldo_para_pmp = max(Decimal("0.000"), saldo_anterior)
                pmp_anterior = insumo.custo_unitario or Decimal("0.0000")

                if (saldo_para_pmp + qtd) > Decimal("0.000"):
                    novo_pmp = ((saldo_para_pmp * pmp_anterior) + (qtd * custo_unit)) / (saldo_para_pmp + qtd)
                else:
                    novo_pmp = custo_unit

                novo_saldo = saldo_anterior + qtd
                insumo.estoque_atual = novo_saldo
                insumo.custo_unitario = round(novo_pmp, 4)
                insumo.save(update_fields=["estoque_atual", "custo_unitario", "atualizado_em"])

                # 3. Lançamento no Livro-Razão (MovimentacaoEstoque)
                valor_movimento = round(qtd * custo_unit, 2)
                valor_total_nota += valor_movimento

                mov = MovimentacaoEstoque.objects.create(
                    insumo=insumo,
                    lote=lote,
                    local_destino=local,
                    tipo=TipoMovimentacaoEstoque.ENTRADA_COMPRA,
                    quantidade=qtd,
                    saldo_anterior=saldo_anterior,
                    saldo_posterior=novo_saldo,
                    custo_unitario_momento=custo_unit,
                    valor_total_movimento=valor_movimento,
                    documento_fiscal=f"NF {numero_nota_fiscal}".strip(),
                    operador=operador,
                    observacao_motivo=observacoes or f"Entrada de mercadorias via NF-e {numero_nota_fiscal} ({fornecedor.nome_fantasia}).",
                )
                movimentacoes.append(mov)

        logger.info(
            "Entrada de NF %s por %s concluída com sucesso: %s lotes, valor total R$ %s.",
            _sanitizar_log(numero_nota_fiscal),
            _sanitizar_log(getattr(operador, "username", str(operador))),
            len(lotes_criados),
            valor_total_nota,
        )

        return {
            "sucesso": True,
            "numero_nota_fiscal": numero_nota_fiscal,
            "fornecedor": fornecedor.nome_fantasia,
            "total_lotes_criados": len(lotes_criados),
            "valor_total_nota": float(valor_total_nota),
            "lotes": [l.id for l in lotes_criados],
            "movimentacoes": [m.id for m in movimentacoes],
        }

    @classmethod
    def debitar_insumo_fefo(
        cls,
        insumo_id: int,
        quantidade_necessaria: Optional[Decimal] = None,
        operador = None,
        requisicao: Optional[RequisicaoProducao] = None,
        motivo: str = "",
        tipo_movimentacao: str = TipoMovimentacaoEstoque.SAIDA_COZINHA,
        quantidade: Optional[Decimal] = None,
    ) -> List[MovimentacaoEstoque]:
        """
        Executa a baixa automatizada de um insumo aplicando a regra sanitária FEFO (First Expire, First Out).
        Consome prioritariamente os lotes válidos mais próximos do vencimento.
        Garante transação atômica e bloqueio pessimista contra concorrência.
        """
        if operador is None:
            raise EstoqueException("Operador obrigatório para movimentação de estoque.")

        qtd_alvo = quantidade_necessaria if quantidade_necessaria is not None else quantidade
        if qtd_alvo is None:
            raise EstoqueException("A quantidade requerida para baixa deve ser informada.")

        quantidade_necessaria = _validar_decimal_estoque(
            qtd_alvo,
            casas=3,
            permitir_zero=False,
            campo="quantidade requerida para baixa",
        )

        with transaction.atomic():
            insumo = Insumo.objects.select_for_update().filter(pk=insumo_id).first()
            if not insumo:
                raise EstoqueException(f"Insumo ID {insumo_id} não cadastrado.")

            hoje = timezone.localtime(timezone.now()).date()

            # Busca lotes válidos, ativos e não-vencidos ordenados por vencimento ascendente
            lotes = list(
                LoteInsumo.objects.select_for_update()
                .filter(
                    insumo=insumo,
                    status=StatusLote.ATIVO,
                    quantidade_atual__gt=Decimal("0.000"),
                    data_validade__gte=hoje,
                )
                .order_by("data_validade", "id")
            )

            total_disponivel_lotes = sum((l.quantidade_atual for l in lotes), Decimal("0.000"))

            if total_disponivel_lotes < quantidade_necessaria:
                raise EstoqueInsuficienteError(
                    f"Saldo insuficiente para o insumo '{insumo.nome}' (SKU: {insumo.codigo_sku}). "
                    f"Disponível em lotes vigentes: {total_disponivel_lotes:.3f} {insumo.unidade_base}, "
                    f"Requerido: {quantidade_necessaria:.3f} {insumo.unidade_base}."
                )

            qtd_restante = quantidade_necessaria
            movimentos = []

            for lote in lotes:
                if qtd_restante <= Decimal("0.000"):
                    break

                _verificar_local_em_inventario(lote.local_armazenamento_id)

                deducao = min(lote.quantidade_atual, qtd_restante)
                saldo_anterior_insumo = insumo.estoque_atual

                # Atualiza lote
                lote.quantidade_atual -= deducao
                if lote.quantidade_atual == Decimal("0.000"):
                    lote.status = StatusLote.ESGOTADO
                lote.save(update_fields=["quantidade_atual", "status", "atualizado_em"])

                # Atualiza saldo consolidado do insumo em memória (impede negativo)
                insumo.estoque_atual = max(Decimal("0.000"), insumo.estoque_atual - deducao)

                # Grava no livro-razão (Stock Ledger)
                valor_movimento = round(deducao * lote.custo_unitario_aquisicao, 2)
                mov = MovimentacaoEstoque.objects.create(
                    insumo=insumo,
                    lote=lote,
                    local_origem=lote.local_armazenamento,
                    tipo=tipo_movimentacao,
                    quantidade=deducao,
                    saldo_anterior=saldo_anterior_insumo,
                    saldo_posterior=insumo.estoque_atual,
                    custo_unitario_momento=lote.custo_unitario_aquisicao,
                    valor_total_movimento=valor_movimento,
                    requisicao_origem=requisicao,
                    operador=operador,
                    observacao_motivo=motivo or (
                        f"Baixa FEFO para atendimento de requisição {requisicao.codigo if requisicao else 'MANUAL'} "
                        f"(Lote: {lote.numero_lote}, Val: {lote.data_validade:%d/%m/%Y})."
                    ),
                )
                movimentos.append(mov)
                qtd_restante -= deducao

            if movimentos:
                insumo.save(update_fields=["estoque_atual", "atualizado_em"])

            return movimentos

    @classmethod
    def registrar_perda_avaria(
        cls,
        insumo_id: Optional[int] = None,
        quantidade: Decimal = Decimal("0.000"),
        operador = None,
        lote_id: Optional[int] = None,
        motivo: str = "",
        tipo_movimentacao: str = TipoMovimentacaoEstoque.PERDA_AVARIA,
    ) -> Union[MovimentacaoEstoque, List[MovimentacaoEstoque]]:
        """
        Registra descarte, avaria ou quebra de embalagem de um insumo,
        deduzindo do lote informado ou pelo critério FEFO se nenhum for apontado.
        """
        if operador is None:
            raise EstoqueException("Operador obrigatório para registrar perda/avaria.")

        tipos_permitidos = {
            TipoMovimentacaoEstoque.PERDA_AVARIA,
            TipoMovimentacaoEstoque.SAIDA_VALIDADE,
            TipoMovimentacaoEstoque.SAIDA_DESCARTE_CONTAMINACAO,
        }
        if tipo_movimentacao == "SAIDA_AVARIA":
            tipo_movimentacao = TipoMovimentacaoEstoque.PERDA_AVARIA
        if tipo_movimentacao not in tipos_permitidos:
            raise EstoqueException(f"Tipo de movimentação de perda inválido: {tipo_movimentacao}.")

        quantidade = _validar_decimal_estoque(
            quantidade,
            casas=3,
            permitir_zero=False,
            campo="quantidade avariada",
        )

        with transaction.atomic():
            if lote_id and not insumo_id:
                lote_pre = LoteInsumo.objects.filter(pk=lote_id).first()
                if not lote_pre:
                    raise LoteInvalidoError(f"Lote ID {lote_id} não cadastrado.")
                insumo_id = lote_pre.insumo_id

            insumo = Insumo.objects.select_for_update().filter(pk=insumo_id).first()
            if not insumo:
                raise EstoqueException(f"Insumo ID {insumo_id} não cadastrado.")

            if lote_id:
                lote = LoteInsumo.objects.select_for_update().filter(pk=lote_id, insumo=insumo).first()
                if not lote:
                    raise LoteInvalidoError(f"Lote ID {lote_id} não encontrado para o insumo '{insumo.nome}'.")

                _verificar_local_em_inventario(lote.local_armazenamento_id)

                if lote.status in (StatusLote.ESGOTADO, StatusLote.REJEITADO):
                    raise LoteInvalidoError(
                        f"O lote {lote.numero_lote} não pode sofrer baixa de perda/avaria (status: {lote.get_status_display()})."
                    )

                if lote.quantidade_atual < quantidade:
                    raise EstoqueInsuficienteError(
                        f"Quantidade avariada ({quantidade}) excede o saldo do lote {lote.numero_lote} ({lote.quantidade_atual})."
                    )

                saldo_anterior_insumo = insumo.estoque_atual
                lote.quantidade_atual -= quantidade
                if lote.quantidade_atual == Decimal("0.000"):
                    lote.status = StatusLote.ESGOTADO
                lote.save(update_fields=["quantidade_atual", "status", "atualizado_em"])

                insumo.estoque_atual = max(Decimal("0.000"), insumo.estoque_atual - quantidade)
                insumo.save(update_fields=["estoque_atual", "atualizado_em"])

                valor_movimento = round(quantidade * lote.custo_unitario_aquisicao, 2)
                mov = MovimentacaoEstoque.objects.create(
                    insumo=insumo,
                    lote=lote,
                    local_origem=lote.local_armazenamento,
                    tipo=tipo_movimentacao,
                    quantidade=quantidade,
                    saldo_anterior=saldo_anterior_insumo,
                    saldo_posterior=insumo.estoque_atual,
                    custo_unitario_momento=lote.custo_unitario_aquisicao,
                    valor_total_movimento=valor_movimento,
                    operador=operador,
                    observacao_motivo=motivo or f"Descarte/Avaria registrado no Lote {lote.numero_lote}.",
                )
                return mov

            # Caso não informe lote específico, debita via FEFO
            return cls.debitar_insumo_fefo(
                insumo_id=insumo_id,
                quantidade_necessaria=quantidade,
                operador=operador,
                motivo=motivo or "Perda/Avaria por baixa FEFO.",
                tipo_movimentacao=tipo_movimentacao,
            )

    @classmethod
    def transferir_lote_local(
        cls,
        lote_id: int,
        novo_local_id: int,
        operador,
        motivo: str = "",
    ) -> MovimentacaoEstoque:
        """
        Transfere a localização física de um lote entre almoxarifados/câmaras frias.
        """
        with transaction.atomic():
            lote_ref = LoteInsumo.objects.filter(pk=lote_id).values("insumo_id").first()
            if not lote_ref:
                raise LoteInvalidoError(f"Lote ID {lote_id} não cadastrado.")

            # Lock consistente: Insumo antes de LoteInsumo para evitar deadlocks
            insumo = Insumo.objects.select_for_update().filter(pk=lote_ref["insumo_id"]).first()
            lote = (
                LoteInsumo.objects.select_for_update()
                .select_related("local_armazenamento")
                .filter(pk=lote_id)
                .first()
            )
            if not lote or not insumo:
                raise LoteInvalidoError(f"Lote ID {lote_id} não cadastrado.")

            if lote.status != StatusLote.ATIVO or lote.quantidade_atual <= Decimal("0.000"):
                raise LoteInvalidoError(
                    f"O lote {lote.numero_lote} não está ativo ou não possui saldo disponível para transferência."
                )

            novo_local = AlmoxarifadoLocal.objects.filter(pk=novo_local_id, ativo=True).first()
            if not novo_local:
                raise EstoqueException(f"Local de destino ID {novo_local_id} não encontrado ou inativo.")

            if lote.local_armazenamento_id == novo_local.id:
                raise EstoqueException(f"O lote já está alocado no local '{novo_local.nome}'.")

            _verificar_local_em_inventario(lote.local_armazenamento_id)
            _verificar_local_em_inventario(novo_local.pk)

            local_origem = lote.local_armazenamento
            lote.local_armazenamento = novo_local
            lote.save(update_fields=["local_armazenamento", "atualizado_em"])

            mov = MovimentacaoEstoque.objects.create(
                insumo=insumo,
                lote=lote,
                local_origem=local_origem,
                local_destino=novo_local,
                tipo=TipoMovimentacaoEstoque.TRANSFERENCIA_ENTRE_LOCAIS,
                quantidade=lote.quantidade_atual,
                saldo_anterior=insumo.estoque_atual,
                saldo_posterior=insumo.estoque_atual,
                custo_unitario_momento=lote.custo_unitario_aquisicao,
                valor_total_movimento=round(lote.quantidade_atual * lote.custo_unitario_aquisicao, 2),
                operador=operador,
                observacao_motivo=motivo or f"Transferência de '{local_origem.nome}' para '{novo_local.nome}'.",
            )
            return mov

    @classmethod
    def obter_resumo_kpis_almoxarifado(cls) -> Dict[str, Any]:
        """
        Retorna as métricas executivas consolidadas do estoque para exibição nos dashboards.
        """
        agora_local = timezone.localtime(timezone.now())
        hoje = agora_local.date()
        em_7_dias = hoje + timedelta(days=7)

        # 1. Valor Financeiro Total Imobilizado em Estoque (separando Útil vs Vencido)
        lotes_com_saldo = LoteInsumo.objects.filter(
            status__in=[StatusLote.ATIVO, StatusLote.VENCIDO],
            quantidade_atual__gt=Decimal("0.000"),
        )
        lotes_uteis = lotes_com_saldo.filter(status=StatusLote.ATIVO, data_validade__gte=hoje)
        lotes_vencidos = lotes_com_saldo.filter(
            Q(status=StatusLote.VENCIDO) | Q(data_validade__lt=hoje)
        )
        expr_valor = ExpressionWrapper(
            F("quantidade_atual") * F("custo_unitario_aquisicao"),
            output_field=DecimalField(max_digits=16, decimal_places=4),
        )
        capital_util_reais = lotes_uteis.aggregate(total=Sum(expr_valor))["total"] or Decimal("0.00")
        capital_vencido_reais = lotes_vencidos.aggregate(total=Sum(expr_valor))["total"] or Decimal("0.00")
        total_lotes_vencidos = lotes_vencidos.count()
        valor_total_imobilizado = capital_util_reais + capital_vencido_reais

        # 2. Itens abaixo do Estoque Mínimo (filtrado em SQL)
        abaixo_minimo_qs = Insumo.objects.filter(
            ativo=True,
            estoque_atual__lte=F("estoque_minimo"),
        ).order_by("nome")
        total_abaixo_minimo = abaixo_minimo_qs.count()
        abaixo_minimo_top = list(abaixo_minimo_qs[:10])

        # 3. Lotes com Validade Crítica nos próximos 7 dias
        lotes_criticos_qs = LoteInsumo.objects.filter(
            status=StatusLote.ATIVO,
            quantidade_atual__gt=Decimal("0.000"),
            data_validade__gte=hoje,
            data_validade__lte=em_7_dias,
        ).select_related("insumo", "local_armazenamento").order_by("data_validade")
        total_lotes_criticos = lotes_criticos_qs.count()
        lotes_criticos_top = list(lotes_criticos_qs[:10])

        # 4. Movimentações Registradas Hoje (início do dia no fuso horário local)
        inicio_hoje = agora_local.replace(hour=0, minute=0, second=0, microsecond=0)
        total_movimentacoes_hoje = MovimentacaoEstoque.objects.filter(data_hora__gte=inicio_hoje).count()

        # 5. Métricas Sanitárias de Saldo Útil e Requisições Pendentes
        from core.models import RequisicaoProducao, StatusRequisicaoProducao
        insumos_saldo_util = Insumo.objects.filter(ativo=True).annotate(
            saldo_util=Coalesce(
                Sum(
                    "lotes__quantidade_atual",
                    filter=Q(lotes__status=StatusLote.ATIVO, lotes__data_validade__gte=hoje),
                ),
                Decimal("0.000"),
                output_field=DecimalField(max_digits=14, decimal_places=3),
            )
        )
        total_insumos_abaixo_minimo_util = insumos_saldo_util.filter(saldo_util__lte=F("estoque_minimo")).count()
        total_insumos_sem_saldo_util = insumos_saldo_util.filter(saldo_util__lte=Decimal("0.000")).count()
        total_requisicoes_pendentes = RequisicaoProducao.objects.filter(
            status=StatusRequisicaoProducao.APROVADA
        ).count()

        return {
            "valor_total_imobilizado": float(valor_total_imobilizado),
            "capital_imobilizado_reais": float(valor_total_imobilizado),
            "capital_util_reais": float(capital_util_reais),
            "capital_vencido_reais": float(capital_vencido_reais),
            "total_lotes_vencidos": total_lotes_vencidos,
            "total_insumos_abaixo_minimo_util": total_insumos_abaixo_minimo_util,
            "total_insumos_sem_saldo_util": total_insumos_sem_saldo_util,
            "total_requisicoes_pendentes": total_requisicoes_pendentes,
            "total_abaixo_minimo": total_abaixo_minimo,
            "itens_abaixo_minimo": [
                {
                    "id": ins.pk,
                    "sku": ins.codigo_sku,
                    "nome": ins.nome,
                    "saldo": float(ins.estoque_atual),
                    "minimo": float(ins.estoque_minimo),
                    "unidade": ins.unidade_base,
                }
                for ins in abaixo_minimo_top
            ],
            "total_lotes_criticos": total_lotes_criticos,
            "lotes_vencendo_7_dias": total_lotes_criticos,
            "lotes_criticos": [
                {
                    "id": l.pk,
                    "lote": l.numero_lote,
                    "insumo": l.insumo.nome,
                    "validade": l.data_validade.strftime("%d/%m/%Y"),
                    "dias_restantes": (l.data_validade - hoje).days,
                    "saldo": float(l.quantidade_atual),
                    "unidade": l.insumo.unidade_base,
                    "local": l.local_armazenamento.nome,
                }
                for l in lotes_criticos_top
            ],
            "total_movimentacoes_hoje": total_movimentacoes_hoje,
        }

    @classmethod
    def cancelar_inventario(
        cls,
        inventario_id: int,
        operador,
        motivo: str = "",
    ):
        from core.models import InventarioEstoque, StatusInventario
        if operador is None:
            raise EstoqueException("Operador obrigatório para cancelar inventário.")
        with transaction.atomic():
            inv = InventarioEstoque.objects.select_for_update().filter(pk=inventario_id).first()
            if not inv:
                raise EstoqueException(f"Inventário #{inventario_id} não encontrado.")
            if inv.status == StatusInventario.APROVADO:
                raise EstoqueException("Inventário já aprovado não pode ser cancelado.")
            if inv.status == StatusInventario.CANCELADO:
                raise EstoqueException("Inventário já está cancelado.")
            inv.status = StatusInventario.CANCELADO
            obs_extra = f"[Cancelado por {operador.username}: {motivo.strip() or 'Sem motivo informado'}]"
            inv.observacoes = f"{inv.observacoes}\n{obs_extra}".strip() if inv.observacoes else obs_extra
            inv.save(update_fields=["status", "observacoes"])
            return inv
