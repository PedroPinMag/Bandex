import logging
import math
import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from django.db import transaction
from django.utils import timezone

from core.constants import StatusLote, StatusRequisicaoProducao, TipoRefeicao
from core.models import (
    CardapioRefeicao,
    ComponenteCardapio,
    ComponenteIngrediente,
    Insumo,
    ItemRequisicaoProducao,
    LoteInsumo,
    RequisicaoProducao,
)
from core.services.demand_forecasting_service import DemandForecastingService
from core.services.stock_engine_service import (
    EstoqueException,
    EstoqueInsuficienteError,
    RequisicaoJaDispensadaError,
    StockEngineService,
)

logger = logging.getLogger(__name__)


class KitchenRequisitionService:
    """
    Serviço Integrador entre Cardápios (Nutrição / FTP) e Estoque (Almoxarifado) - Fase 3.
    Responsável por:
      - Explosão automática de Fichas Técnicas de Preparo (BOM) para os comensais previstos.
      - Geração de Requisições de Produção auditadas para a Cozinha Central.
      - Análise de viabilidade/disponibilidade de estoque antes da produção.
      - Dispensa e baixa automatizada no livro-razão pelo método sanitário FEFO.
    """

    @classmethod
    def gerar_requisicao_de_cardapio(
        cls,
        cardapio_id: int,
        nutricionista,
        comensais_previstos: Optional[int] = None,
        split_proteina_animal: float = 0.88,
        observacoes: str = "",
    ) -> RequisicaoProducao:
        """
        Gera uma Requisição de Produção formal a partir de um CardapioRefeicao planejado.
        Calcula os insumos brutos necessários aplicando as FTPs dos pratos cadastrados.
        """
        split_proteina_animal = float(split_proteina_animal)
        if not math.isfinite(split_proteina_animal) or not (0.0 <= split_proteina_animal <= 1.0):
            raise EstoqueException("A proporção de proteína animal deve estar entre 0.0 e 1.0.")

        if comensais_previstos is not None and (int(comensais_previstos) < 0 or int(comensais_previstos) > 50000):
            raise EstoqueException("O número de comensais previstos deve estar entre 1 e 50.000.")

        cardapio = (
            CardapioRefeicao.objects.select_related(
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
            .filter(pk=cardapio_id)
            .first()
        )

        if not cardapio:
            raise EstoqueException(f"Cardápio ID {cardapio_id} não encontrado.")

        if RequisicaoProducao.objects.filter(
            cardapio=cardapio,
            status__in=[StatusRequisicaoProducao.APROVADA, StatusRequisicaoProducao.DISPENSADA],
        ).exists():
            raise EstoqueException(
                f"Já existe uma requisição ativa ou dispensada para o cardápio de {cardapio.data_refeicao:%d/%m/%Y} ({cardapio.get_tipo_refeicao_display()})."
            )

        # Determina comensais previstos: se não informado, consulta modelo de Forecast (IA)
        if comensais_previstos is None or comensais_previstos <= 0:
            cat_prot = (
                cardapio.proteina_principal.categoria_proteica
                if cardapio.proteina_principal and cardapio.proteina_principal.categoria_proteica
                else "Bovina"
            )
            try:
                previsao = DemandForecastingService.prever_demanda(
                    data_refeicao=cardapio.data_refeicao,
                    tipo_refeicao=cardapio.tipo_refeicao,
                    categoria_proteina=cat_prot,
                    cardapio=cardapio,
                )
                comensais_previstos = previsao["presenca_prevista_p85"]
            except Exception as e:
                logger.warning(f"Falha na inferência de demanda IA: {e}. Usando contingência padrão.")
                comensais_previstos = 1500 if cardapio.tipo_refeicao in [TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR] else 400

        # Divisão entre público carnívoro e vegano
        comensais_animal = int(round(comensais_previstos * split_proteina_animal))
        comensais_vegano = max(0, comensais_previstos - comensais_animal)

        componentes_com_publico: List[Tuple[Optional[ComponenteCardapio], int]] = [
            (cardapio.proteina_principal, comensais_animal),
            (cardapio.opcao_vegana, comensais_vegano),
            (cardapio.guarnicao, comensais_previstos),
        ]

        if cardapio.proteina_secundaria:
            comensais_cada = int(round(comensais_animal / 2))
            componentes_com_publico[0] = (cardapio.proteina_principal, comensais_cada)
            componentes_com_publico.append((cardapio.proteina_secundaria, comensais_cada))

        for acomp in cardapio.acompanhamentos.all():
            componentes_com_publico.append((acomp, comensais_previstos))

        for salada in cardapio.saladas.all():
            componentes_com_publico.append((salada, comensais_previstos))

        bebidas = list(cardapio.bebidas.all()) or ([cardapio.bebida] if cardapio.bebida else [])
        for beb in bebidas:
            componentes_com_publico.append((beb, comensais_previstos))

        sobremesas = list(cardapio.sobremesas.all()) or ([cardapio.fruta] if cardapio.fruta else [])
        for sob in sobremesas:
            componentes_com_publico.append((sob, comensais_previstos))

        # Explosão de FTP por Insumo
        demanda_por_insumo: Dict[int, Decimal] = {}
        insumos_map: Dict[int, Insumo] = {}

        for comp, publico in componentes_com_publico:
            if not comp:
                continue
            for item_ftp in comp.itens_ficha_tecnica.all():
                insumo = item_ftp.insumo
                insumos_map[insumo.pk] = insumo
                qtd_bruta_porcao = item_ftp.quantidade_bruta_porcao or Decimal("0.0000")
                qtd_total_componente = round(qtd_bruta_porcao * Decimal(str(publico)), 3)
                demanda_por_insumo[insumo.pk] = (
                    demanda_por_insumo.get(insumo.pk, Decimal("0.000")) + qtd_total_componente
                )

        codigo_req = f"REQ-{cardapio.data_refeicao.strftime('%Y%m%d')}-{cardapio.tipo_refeicao}-{uuid.uuid4().hex[:6].upper()}"

        with transaction.atomic():
            requisicao = RequisicaoProducao.objects.create(
                codigo=codigo_req,
                cardapio=cardapio,
                data_refeicao=cardapio.data_refeicao,
                tipo_refeicao=cardapio.tipo_refeicao,
                comensais_previstos=comensais_previstos,
                status=StatusRequisicaoProducao.APROVADA,
                nutricionista_responsavel=nutricionista,
                observacoes=observacoes or f"Requisição gerada via cardápio de {cardapio.data_refeicao:%d/%m/%Y}.",
            )

            ItemRequisicaoProducao.objects.bulk_create(
                [
                    ItemRequisicaoProducao(
                        requisicao=requisicao,
                        insumo=insumos_map[insumo_pk],
                        quantidade_teorica_calculada=qtd_total,
                    )
                    for insumo_pk, qtd_total in demanda_por_insumo.items()
                ]
            )

        logger.info(
            "Requisição %s criada com sucesso por %s para %s comensais: %s itens.",
            codigo_req,
            getattr(nutricionista, "username", str(nutricionista)),
            comensais_previstos,
            len(demanda_por_insumo),
        )
        return requisicao

    @classmethod
    def consultar_disponibilidade_requisicao(cls, requisicao_id: int) -> Dict[str, Any]:
        """
        Confronta as quantidades teóricas requisitadas com os saldos dos lotes ativos não-vencidos.
        Retorna diagnóstico completo antes da liberação física para a cozinha.
        """
        requisicao = (
            RequisicaoProducao.objects.prefetch_related("itens__insumo")
            .filter(pk=requisicao_id)
            .first()
        )
        if not requisicao:
            raise EstoqueException(f"Requisição ID {requisicao_id} não encontrada.")

        hoje = timezone.localtime(timezone.now()).date()
        itens_req = list(requisicao.itens.select_related("insumo").all())
        insumo_ids = [it.insumo_id for it in itens_req]

        # 1 única query para todos os lotes válidos de todos os insumos da requisição
        lotes_por_insumo: Dict[int, List[LoteInsumo]] = {iid: [] for iid in insumo_ids}
        if insumo_ids:
            lotes_qs = (
                LoteInsumo.objects.filter(
                    insumo_id__in=insumo_ids,
                    status=StatusLote.ATIVO,
                    quantidade_atual__gt=Decimal("0.000"),
                    data_validade__gte=hoje,
                )
                .select_related("local_armazenamento")
                .order_by("data_validade", "criado_em")
            )
            for lote in lotes_qs:
                lotes_por_insumo[lote.insumo_id].append(lote)

        itens_diagnostico = []
        todos_atendidos = True
        total_deficit_itens = 0

        for item in itens_req:
            insumo = item.insumo
            qtd_requerida = item.quantidade_teorica_calculada
            lotes_validos = lotes_por_insumo.get(insumo.pk, [])
            saldo_vigente = sum((l.quantidade_atual for l in lotes_validos), Decimal("0.000"))

            atende = saldo_vigente >= qtd_requerida
            deficit = max(Decimal("0.000"), qtd_requerida - saldo_vigente)

            if not atende:
                todos_atendidos = False
                total_deficit_itens += 1

            pct = (
                min(100.0, float(round((saldo_vigente / qtd_requerida) * 100, 1)))
                if qtd_requerida > Decimal("0.000")
                else 100.0
            )

            itens_diagnostico.append({
                "item_id": item.pk,
                "insumo_id": insumo.pk,
                "insumo_nome": insumo.nome,
                "sku": insumo.codigo_sku,
                "unidade": insumo.unidade_base,
                "quantidade_requerida": float(qtd_requerida),
                "saldo_vigente": float(saldo_vigente),
                "deficit": float(deficit),
                "percentual_cobertura": pct,
                "status_atendimento": "COBERTO" if atende else "DEFICIT",
                "lotes_candidatos": [
                    {
                        "lote": l.numero_lote,
                        "validade": l.data_validade.strftime("%d/%m/%Y"),
                        "saldo": float(l.quantidade_atual),
                        "local": l.local_armazenamento.nome,
                    }
                    for l in lotes_validos
                ],
            })

        return {
            "requisicao_id": requisicao.pk,
            "codigo": requisicao.codigo,
            "data_refeicao": requisicao.data_refeicao.strftime("%d/%m/%Y"),
            "tipo_refeicao": requisicao.get_tipo_refeicao_display(),
            "comensais_previstos": requisicao.comensais_previstos,
            "status_requisicao": requisicao.status,
            "pronto_para_dispensa": todos_atendidos,
            "total_itens": len(itens_diagnostico),
            "total_itens_com_deficit": total_deficit_itens,
            "itens": itens_diagnostico,
        }

    @classmethod
    def dispensar_requisicao_producao(
        cls,
        requisicao_id: int,
        almoxarife,
        conferir_saldo_antes: bool = True,
    ) -> Dict[str, Any]:
        """
        Realiza o atendimento e liberação física dos insumos da requisição para a cozinha.
        Dispara baixas FEFO atômicas no almoxarifado e atualiza a requisição para DISPENSADA.
        """
        with transaction.atomic():
            requisicao = (
                RequisicaoProducao.objects.select_for_update()
                .prefetch_related("itens__insumo")
                .filter(pk=requisicao_id)
                .first()
            )
            if not requisicao:
                raise EstoqueException(f"Requisição ID {requisicao_id} não encontrada.")

            if requisicao.status == StatusRequisicaoProducao.DISPENSADA:
                raise RequisicaoJaDispensadaError(
                    f"A requisição '{requisicao.codigo}' já foi dispensada anteriormente."
                )

            if requisicao.status == StatusRequisicaoProducao.CANCELADA:
                raise EstoqueException(
                    f"A requisição '{requisicao.codigo}' está cancelada e não pode ser dispensada."
                )

            if requisicao.status == StatusRequisicaoProducao.RASCUNHO:
                raise EstoqueException(
                    f"A requisição '{requisicao.codigo}' está em rascunho e precisa ser aprovada antes da dispensa."
                )

            # Conferência preventiva de saldo
            if conferir_saldo_antes:
                diagnostico = cls.consultar_disponibilidade_requisicao(requisicao_id)
                if not diagnostico["pronto_para_dispensa"]:
                    itens_falha = [
                        f"{i['insumo_nome']} (Falta: {i['deficit']:.2f} {i['unidade']})"
                        for i in diagnostico["itens"]
                        if i["status_atendimento"] == "DEFICIT"
                    ]
                    raise EstoqueInsuficienteError(
                        f"Não é possível dispensar a requisição {requisicao.codigo}. "
                        f"Estoque insuficiente nos seguintes insumos: {'; '.join(itens_falha)}."
                    )

            # Transição condicional atômica antes da baixa para impedir dupla dispensa em backends sem row lock
            agora_dispensa = timezone.now()
            linhas_atualizadas = RequisicaoProducao.objects.filter(
                pk=requisicao.pk,
                status=StatusRequisicaoProducao.APROVADA,
            ).update(
                status=StatusRequisicaoProducao.DISPENSADA,
                almoxarife_atendente=almoxarife,
                finalizado_em=agora_dispensa,
            )
            if linhas_atualizadas != 1:
                raise RequisicaoJaDispensadaError(
                    f"A requisição '{requisicao.codigo}' não está mais disponível para dispensa."
                )

            requisicao.status = StatusRequisicaoProducao.DISPENSADA
            requisicao.almoxarife_atendente = almoxarife
            requisicao.finalizado_em = agora_dispensa

            movimentacoes_totais = []
            itens_atendidos = []
            itens_ordenados = sorted(requisicao.itens.all(), key=lambda i: i.insumo_id)

            for item in itens_ordenados:
                qtd_baixa = item.quantidade_teorica_calculada
                if qtd_baixa <= Decimal("0.000"):
                    continue

                movs = StockEngineService.debitar_insumo_fefo(
                    insumo_id=item.insumo.pk,
                    quantidade_necessaria=qtd_baixa,
                    operador=almoxarife,
                    requisicao=requisicao,
                    motivo=f"Dispensa de produção para requisição {requisicao.codigo}.",
                )
                movimentacoes_totais.extend(movs)

                item.quantidade_efetivamente_entregue = qtd_baixa
                if movs:
                    item.lote_atendido = movs[0].lote
                item.save(update_fields=["quantidade_efetivamente_entregue", "lote_atendido"])

                itens_atendidos.append({
                    "insumo": item.insumo.nome,
                    "quantidade": float(qtd_baixa),
                    "unidade": item.insumo.unidade_base,
                    "lotes_consumidos": [m.lote.numero_lote for m in movs if m.lote],
                })

        logger.info(
            "Requisição %s dispensada com sucesso por %s: %s movimentações FEFO gravadas.",
            requisicao.codigo,
            getattr(almoxarife, "username", str(almoxarife)),
            len(movimentacoes_totais),
        )

        return {
            "sucesso": True,
            "requisicao_id": requisicao.pk,
            "codigo": requisicao.codigo,
            "status": requisicao.status,
            "almoxarife": getattr(almoxarife, "username", str(almoxarife)),
            "data_dispensa": timezone.localtime(requisicao.finalizado_em).strftime("%d/%m/%Y %H:%M"),
            "total_itens_dispensados": len(itens_atendidos),
            "total_movimentacoes_geradas": len(movimentacoes_totais),
            "itens": itens_atendidos,
        }

    @classmethod
    def cancelar_requisicao_producao(
        cls,
        requisicao_id: int,
        operador,
        motivo: str = "",
    ) -> RequisicaoProducao:
        if operador is None:
            raise EstoqueException("Operador obrigatório para cancelar requisição.")
        with transaction.atomic():
            requisicao = RequisicaoProducao.objects.select_for_update().filter(pk=requisicao_id).first()
            if not requisicao:
                raise EstoqueException(f"Requisição ID {requisicao_id} não encontrada.")
            if requisicao.status == StatusRequisicaoProducao.DISPENSADA:
                raise RequisicaoJaDispensadaError(
                    f"Requisição {requisicao.codigo} já foi dispensada e não pode ser cancelada."
                )
            if requisicao.status == StatusRequisicaoProducao.CANCELADA:
                raise EstoqueException(f"Requisição {requisicao.codigo} já está cancelada.")
            requisicao.status = StatusRequisicaoProducao.CANCELADA
            obs_extra = f"[Cancelada por {operador.username}: {motivo.strip() or 'Sem motivo informado'}]"
            requisicao.observacoes = f"{requisicao.observacoes}\n{obs_extra}".strip() if requisicao.observacoes else obs_extra
            requisicao.save(update_fields=["status", "observacoes", "atualizado_em"])
            return requisicao
