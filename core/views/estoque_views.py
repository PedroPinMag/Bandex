import json
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View

from core.constants import (
    CategoriaInsumo,
    StatusInventario,
    StatusLote,
    StatusRequisicaoProducao,
    TipoLocalArmazenamento,
    TipoMovimentacaoEstoque,
    TipoRefeicao,
)
from core.models import (
    AlmoxarifadoLocal,
    CardapioRefeicao,
    Fornecedor,
    Insumo,
    InventarioEstoque,
    ItemInventario,
    ItemRequisicaoProducao,
    LoteInsumo,
    MovimentacaoEstoque,
    RequisicaoProducao,
)
from core.permissions import PermissaoEstoqueMixin
from core.services.kitchen_requisition_service import KitchenRequisitionService
from core.services.stock_engine_service import (
    EstoqueException,
    EstoqueInsuficienteError,
    LoteInvalidoError,
    RequisicaoJaDispensadaError,
    StockEngineService,
)

logger = logging.getLogger(__name__)


class EstoqueHubDashboardView(PermissaoEstoqueMixin, View):
    """
    Painel Central do Almoxarifado & Estoque (/estoque/).
    Exibe KPIs executivos, catálogo de matérias-primas com busca/filtros,
    alertas de validade crítica e movimentações recentes do livro-razão.
    """

    def get(self, request: HttpRequest) -> HttpResponse:
        kpis = StockEngineService.obter_resumo_kpis_almoxarifado()

        busca = request.GET.get("q", "").strip()
        filtro_categoria = request.GET.get("categoria", "").strip()
        filtro_status = request.GET.get("status", "").strip()

        insumos_qs = Insumo.objects.filter(ativo=True)

        if busca:
            insumos_qs = insumos_qs.filter(
                Q(nome__icontains=busca) | Q(codigo_sku__icontains=busca)
            )

        if filtro_categoria:
            insumos_qs = insumos_qs.filter(categoria=filtro_categoria)

        insumos_lista = list(insumos_qs.order_by("nome"))

        if filtro_status == "abaixo_minimo":
            insumos_lista = [i for i in insumos_lista if i.is_abaixo_estoque_minimo]
        elif filtro_status == "zerado":
            insumos_lista = [i for i in insumos_lista if i.estoque_atual <= Decimal("0.000")]

        # Movimentações mais recentes no ledger (audit trail)
        movimentacoes_recentes = (
            MovimentacaoEstoque.objects.select_related(
                "insumo", "lote", "operador", "local_origem", "local_destino"
            )
            .order_by("-data_hora")[:8]
        )

        # Lotes com validade mais urgente
        hoje = timezone.localtime(timezone.now()).date()
        lotes_urgentes = (
            LoteInsumo.objects.filter(
                status=StatusLote.ATIVO,
                quantidade_atual__gt=Decimal("0.000"),
                data_validade__gte=hoje,
            )
            .select_related("insumo", "local_armazenamento")
            .order_by("data_validade")[:6]
        )

        context = {
            "kpis": kpis,
            "insumos": insumos_lista,
            "total_insumos_encontrados": len(insumos_lista),
            "categorias": CategoriaInsumo.choices,
            "busca": busca,
            "filtro_categoria": filtro_categoria,
            "filtro_status": filtro_status,
            "movimentacoes_recentes": movimentacoes_recentes,
            "lotes_urgentes": lotes_urgentes,
            "hoje": hoje,
        }
        return render(request, "estoque/dashboard.html", context)


class EntradaNotaFiscalView(PermissaoEstoqueMixin, View):
    """
    Entrada de Mercadorias por NF-e (/estoque/entradas/nova/).
    Recebimento físico de mercadorias com conferência de lotes e recálculo de PMP.
    """

    def get(self, request: HttpRequest) -> HttpResponse:
        fornecedores = Fornecedor.objects.filter(ativo=True).order_by("nome_fantasia")
        locais = AlmoxarifadoLocal.objects.filter(ativo=True).order_by("nome")
        insumos = Insumo.objects.filter(ativo=True).order_by("nome")

        hoje = timezone.localtime(timezone.now()).date()

        context = {
            "fornecedores": fornecedores,
            "locais": locais,
            "insumos": insumos,
            "hoje": hoje.isoformat(),
        }
        return render(request, "estoque/entrada_nf.html", context)

    def post(self, request: HttpRequest) -> HttpResponse:
        try:
            fornecedor_id = int(request.POST.get("fornecedor_id", 0))
            numero_nf = request.POST.get("numero_nota_fiscal", "").strip()
            chave_nfe = request.POST.get("chave_acesso_nfe", "").strip()
            data_emissao_str = request.POST.get("data_emissao", "").strip()
            observacoes = request.POST.get("observacoes", "").strip()

            if not fornecedor_id or not numero_nf or not data_emissao_str:
                messages.error(request, "Por favor, preencha os dados do fornecedor, número e data da nota.")
                return redirect("core:estoque_entrada_nf")

            data_emissao = datetime.strptime(data_emissao_str, "%Y-%m-%d").date()

            # Processa itens dinâmicos do formulário
            insumo_ids = request.POST.getlist("item_insumo_id[]")
            lotes = request.POST.getlist("item_lote[]")
            locais_id = request.POST.getlist("item_local_id[]")
            quantidades = request.POST.getlist("item_quantidade[]")
            custos = request.POST.getlist("item_custo[]")
            validades = request.POST.getlist("item_validade[]")
            fabricacoes = request.POST.getlist("item_fabricacao[]")

            if not insumo_ids:
                messages.error(request, "A nota fiscal precisa conter pelo menos um item.")
                return redirect("core:estoque_entrada_nf")

            itens = []
            for i in range(len(insumo_ids)):
                if not insumo_ids[i] or not lotes[i] or not quantidades[i]:
                    continue

                item_dict = {
                    "insumo_id": int(insumo_ids[i]),
                    "numero_lote": lotes[i].strip(),
                    "local_armazenamento_id": int(locais_id[i]),
                    "quantidade": Decimal(str(quantidades[i])),
                    "custo_unitario": Decimal(str(custos[i])),
                    "data_validade": validades[i].strip(),
                    "data_fabricacao": fabricacoes[i].strip() if i < len(fabricacoes) and fabricacoes[i] else None,
                }
                itens.append(item_dict)

            if not itens:
                messages.error(request, "Nenhum item válido informado na nota fiscal.")
                return redirect("core:estoque_entrada_nf")

            resultado = StockEngineService.registrar_entrada_nf(
                fornecedor_id=fornecedor_id,
                numero_nota_fiscal=numero_nf,
                chave_acesso_nfe=chave_nfe,
                data_emissao=data_emissao,
                itens=itens,
                operador=request.user,
                observacoes=observacoes,
            )

            messages.success(
                request,
                f"Entrada da NF {numero_nf} processada com sucesso! "
                f"{resultado['total_lotes_criados']} lotes gerados e PMP recalculado (Total R$ {resultado['valor_total_nota']:.2f})."
            )
            return redirect("core:estoque_hub")

        except EstoqueException as e:
            messages.error(request, f"Erro no registro de estoque: {e}")
            return redirect("core:estoque_entrada_nf")
        except Exception as e:
            logger.exception("Erro inesperado na entrada de nota fiscal.")
            messages.error(request, f"Erro inesperado no processamento: {e}")
            return redirect("core:estoque_entrada_nf")


class RegistroAvariaView(PermissaoEstoqueMixin, View):
    """
    Registro de Perdas, Avarias e Quebras (/estoque/avarias/nova/).
    Audita baixas sanitárias com identificação de lote e motivo.
    """

    def get(self, request: HttpRequest) -> HttpResponse:
        hoje = timezone.localtime(timezone.now()).date()
        lotes_ativos = (
            LoteInsumo.objects.filter(
                status=StatusLote.ATIVO,
                quantidade_atual__gt=Decimal("0.000"),
            )
            .select_related("insumo", "local_armazenamento")
            .order_by("insumo__nome", "data_validade")
        )
        insumos = Insumo.objects.filter(ativo=True).order_by("nome")

        context = {
            "lotes_ativos": lotes_ativos,
            "insumos": insumos,
            "hoje": hoje,
        }
        return render(request, "estoque/avaria_form.html", context)

    def post(self, request: HttpRequest) -> HttpResponse:
        try:
            lote_id_str = request.POST.get("lote_id", "").strip()
            insumo_id_str = request.POST.get("insumo_id", "").strip()
            quantidade_str = request.POST.get("quantidade", "").strip()
            tipo_perda = request.POST.get("tipo_perda", "Quebra de embalagem").strip()
            justificativa = request.POST.get("justificativa", "").strip()

            if not quantidade_str:
                messages.error(request, "Informe a quantidade avariada.")
                return redirect("core:estoque_avaria_nova")

            quantidade = Decimal(quantidade_str)
            lote_id = int(lote_id_str) if lote_id_str else None
            insumo_id = int(insumo_id_str) if insumo_id_str else None

            if not lote_id and not insumo_id:
                messages.error(request, "Selecione um lote ou um insumo.")
                return redirect("core:estoque_avaria_nova")

            motivo = f"[{tipo_perda}] {justificativa}".strip()

            mov = StockEngineService.registrar_perda_avaria(
                insumo_id=insumo_id,
                lote_id=lote_id,
                quantidade=quantidade,
                operador=request.user,
                motivo=motivo,
            )

            messages.success(
                request,
                f"Perda/Avaria registrada com sucesso! {quantidade} baixados no livro-razão de auditoria."
            )
            return redirect("core:estoque_hub")

        except EstoqueException as e:
            messages.error(request, f"Erro ao registrar avaria: {e}")
            return redirect("core:estoque_avaria_nova")
        except Exception as e:
            logger.exception("Erro inesperado no registro de perda/avaria.")
            messages.error(request, f"Erro inesperado: {e}")
            return redirect("core:estoque_avaria_nova")


class RequisicoesProducaoListView(PermissaoEstoqueMixin, View):
    """
    Gestão de Requisições de Produção da Cozinha Central (/estoque/requisicoes/).
    """

    def get(self, request: HttpRequest) -> HttpResponse:
        filtro_status = request.GET.get("status", "").strip()
        data_str = request.GET.get("data", "").strip()

        requisicoes_qs = RequisicaoProducao.objects.select_related(
            "cardapio", "nutricionista_responsavel", "almoxarife_atendente"
        ).prefetch_related("itens__insumo").order_by("-data_refeicao", "-criado_em")

        if filtro_status:
            requisicoes_qs = requisicoes_qs.filter(status=filtro_status)

        if data_str:
            try:
                data_filtro = datetime.strptime(data_str, "%Y-%m-%d").date()
                requisicoes_qs = requisicoes_qs.filter(data_refeicao=data_filtro)
            except ValueError:
                pass

        # Cardápios futuros ou de hoje sem requisição
        hoje = timezone.localtime(timezone.now()).date()
        cardapios_sem_req = (
            CardapioRefeicao.objects.filter(
                data_refeicao__gte=hoje,
                requisicoes_estoque__isnull=True,
            )
            .select_related("proteina_principal", "opcao_vegana", "guarnicao")
            .order_by("data_refeicao", "tipo_refeicao")[:5]
        )

        context = {
            "requisicoes": requisicoes_qs[:30],
            "cardapios_sem_req": cardapios_sem_req,
            "status_choices": StatusRequisicaoProducao.choices,
            "filtro_status": filtro_status,
            "data_str": data_str,
            "hoje": hoje,
        }
        return render(request, "estoque/requisicoes_list.html", context)

    def post(self, request: HttpRequest) -> HttpResponse:
        """Ação rápida de geração de requisição a partir de um Cardápio planejado."""
        try:
            cardapio_id = int(request.POST.get("cardapio_id", 0))
            comensais_str = request.POST.get("comensais_previstos", "").strip()
            comensais = int(comensais_str) if comensais_str else None

            req = KitchenRequisitionService.gerar_requisicao_de_cardapio(
                cardapio_id=cardapio_id,
                nutricionista=request.user,
                comensais_previstos=comensais,
            )
            messages.success(
                request,
                f"Requisição {req.codigo} gerada via FTP com sucesso para {req.comensais_previstos} comensais!"
            )
            return redirect("core:estoque_requisicao_detail", pk=req.pk)
        except EstoqueException as e:
            messages.error(request, f"Erro ao gerar requisição: {e}")
            return redirect("core:estoque_requisicoes")


class RequisicaoProducaoDetailView(PermissaoEstoqueMixin, View):
    """
    Detalhe e Dispensa FEFO de Requisição de Produção (/estoque/requisicoes/<pk>/).
    Exibe o diagnóstico de cobertura de estoque e efetua a baixa nos lotes.
    """

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        requisicao = get_object_or_404(
            RequisicaoProducao.objects.select_related(
                "cardapio", "nutricionista_responsavel", "almoxarife_atendente"
            ).prefetch_related("itens__insumo"),
            pk=pk,
        )

        diagnostico = KitchenRequisitionService.consultar_disponibilidade_requisicao(pk)

        context = {
            "requisicao": requisicao,
            "diagnostico": diagnostico,
        }
        return render(request, "estoque/requisicao_detail.html", context)

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Efetua a liberação física e débito sanitário FEFO."""
        try:
            resultado = KitchenRequisitionService.dispensar_requisicao_producao(
                requisicao_id=pk,
                almoxarife=request.user,
                conferir_saldo_antes=True,
            )
            messages.success(
                request,
                f"Requisição {resultado['codigo']} DISPENSADA com sucesso! "
                f"{resultado['total_itens_dispensados']} insumos baixados pelo critério FEFO."
            )
            return redirect("core:estoque_requisicao_detail", pk=pk)
        except EstoqueInsuficienteError as e:
            messages.error(request, f"Saldo insuficiente: {e}")
            return redirect("core:estoque_requisicao_detail", pk=pk)
        except RequisicaoJaDispensadaError as e:
            messages.warning(request, str(e))
            return redirect("core:estoque_requisicao_detail", pk=pk)
        except EstoqueException as e:
            messages.error(request, f"Erro operacional de estoque: {e}")
            return redirect("core:estoque_requisicao_detail", pk=pk)


class InsumoLotesDetailView(PermissaoEstoqueMixin, View):
    """
    Rastreabilidade de Lotes e Extrato de Movimentações de um Insumo (/estoque/insumos/<pk>/lotes/).
    """

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        insumo = get_object_or_404(Insumo, pk=pk)
        hoje = timezone.localtime(timezone.now()).date()

        lotes = (
            LoteInsumo.objects.filter(insumo=insumo)
            .select_related("local_armazenamento", "fornecedor")
            .order_by("status", "data_validade")
        )

        movimentacoes = (
            MovimentacaoEstoque.objects.filter(insumo=insumo)
            .select_related("lote", "local_origem", "local_destino", "operador")
            .order_by("-data_hora")[:50]
        )

        context = {
            "insumo": insumo,
            "lotes": lotes,
            "movimentacoes": movimentacoes,
            "hoje": hoje,
        }
        return render(request, "estoque/insumo_lotes.html", context)


class InventarioEstoqueListView(PermissaoEstoqueMixin, View):
    """
    Auditoria e Balanço de Estoque Físico (/estoque/inventario/).
    Permite abrir processos de contagem cega por almoxarifado/câmara.
    """

    def get(self, request: HttpRequest) -> HttpResponse:
        inventarios = (
            InventarioEstoque.objects.select_related(
                "local", "responsavel_abertura", "responsavel_aprovacao"
            )
            .order_by("-data_abertura")
        )
        locais = AlmoxarifadoLocal.objects.filter(ativo=True).order_by("nome")

        context = {
            "inventarios": inventarios,
            "locais": locais,
            "status_choices": StatusInventario.choices,
        }
        return render(request, "estoque/inventario_list.html", context)

    def post(self, request: HttpRequest) -> HttpResponse:
        """Abertura de nova contagem de inventário físico."""
        local_id = request.POST.get("local_id")
        obs = request.POST.get("observacoes", "").strip()

        local = get_object_or_404(AlmoxarifadoLocal, pk=local_id)

        # Gera código único de inventário
        hoje = timezone.localtime(timezone.now()).date()
        codigo_inv = f"INV-{local.codigo[:8].upper()}-{hoje.strftime('%Y%m%d')}-{timezone.now().strftime('%H%M')}"

        with transaction.atomic():
            inventario = InventarioEstoque.objects.create(
                codigo=codigo_inv,
                local=local,
                responsavel_abertura=request.user,
                observacoes=obs or f"Inventário periódico aberto em {hoje:%d/%m/%Y}.",
                status=StatusInventario.ABERTO,
            )

            # Pré-carrega itens do local para conferência
            lotes_locais = LoteInsumo.objects.filter(
                local_armazenamento=local,
                status=StatusLote.ATIVO,
                quantidade_atual__gt=Decimal("0.000"),
            ).select_related("insumo")

            for lote in lotes_locais:
                ItemInventario.objects.create(
                    inventario=inventario,
                    insumo=lote.insumo,
                    lote=lote,
                    saldo_sistema_congelado=lote.quantidade_atual,
                    saldo_fisico_contado=lote.quantidade_atual,
                    diferenca=Decimal("0.000"),
                    custo_unitario_momento=lote.custo_unitario_aquisicao,
                )

        messages.success(request, f"Auditoria {codigo_inv} aberta para o local '{local.nome}'.")
        return redirect("core:estoque_inventario_contagem", pk=inventario.pk)


class InventarioContagemView(PermissaoEstoqueMixin, View):
    """
    Digitação e Conciliação de Inventário Físico (/estoque/inventario/<pk>/).
    """

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        inventario = get_object_or_404(
            InventarioEstoque.objects.select_related(
                "local", "responsavel_abertura", "responsavel_aprovacao"
            ).prefetch_related("itens__insumo", "itens__lote"),
            pk=pk,
        )

        itens = list(inventario.itens.all())
        divergencia_total = sum((item.valor_divergencia for item in itens), Decimal("0.00"))

        context = {
            "inventario": inventario,
            "itens": itens,
            "divergencia_total": divergencia_total,
        }
        return render(request, "estoque/inventario_contagem.html", context)

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        inventario = get_object_or_404(InventarioEstoque, pk=pk)

        acao = request.POST.get("acao", "salvar")

        if inventario.status == StatusInventario.APROVADO:
            messages.warning(request, "Este inventário já foi aprovado e finalizado.")
            return redirect("core:estoque_inventario_contagem", pk=pk)

        with transaction.atomic():
            itens_ids = request.POST.getlist("item_id[]")
            contagens = request.POST.getlist("quantidade_contada[]")

            for i in range(len(itens_ids)):
                item_obj = ItemInventario.objects.filter(
                    pk=itens_ids[i], inventario=inventario
                ).first()
                if item_obj and i < len(contagens) and contagens[i]:
                    qtd_contada = Decimal(str(contagens[i]))
                    item_obj.quantidade_contada = qtd_contada
                    item_obj.calcular_divergencia()
                    item_obj.save()

            if acao == "aprovar":
                # Finaliza o inventário e grava ajustes no ledger de estoque
                inventario.status = StatusInventario.APROVADO
                inventario.responsavel_aprovacao = request.user
                inventario.data_conclusao = timezone.now()

                total_div = Decimal("0.00")
                for it in inventario.itens.all():
                    it.calcular_divergencia()
                    it.save()
                    total_div += it.valor_divergencia

                    # Ajusta saldo do lote se houver divergência
                    if it.lote and it.quantidade_contada != it.quantidade_sistema:
                        delta = it.quantidade_contada - it.quantidade_sistema
                        tipo_ajuste = (
                            TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_SOBRA
                            if delta > 0
                            else TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_FALTA
                        )
                        saldo_ant = it.insumo.estoque_atual
                        saldo_pos = saldo_ant + delta

                        it.lote.quantidade_atual = max(Decimal("0.000"), it.quantidade_contada)
                        if it.lote.quantidade_atual == Decimal("0.000"):
                            it.lote.status = StatusLote.ESGOTADO
                        it.lote.save()

                        it.insumo.estoque_atual = max(Decimal("0.000"), saldo_pos)
                        it.insumo.save()

                        MovimentacaoEstoque.objects.create(
                            insumo=it.insumo,
                            lote=it.lote,
                            local_origem=inventario.local if delta < 0 else None,
                            local_destino=inventario.local if delta > 0 else None,
                            tipo=tipo_ajuste,
                            quantidade=abs(delta),
                            saldo_anterior=saldo_ant,
                            saldo_posterior=it.insumo.estoque_atual,
                            custo_unitario_momento=it.custo_unitario_momento,
                            valor_total_movimento=round(abs(delta) * it.custo_unitario_momento, 2),
                            operador=request.user,
                            observacao_motivo=f"Ajuste automático de auditoria {inventario.codigo}.",
                        )

                inventario.valor_total_divergencia = total_div
                inventario.save()

                messages.success(
                    request,
                    f"Auditoria {inventario.codigo} APROVADA com sucesso! Lançamentos de conciliação gerados no ledger."
                )
            else:
                messages.success(request, "Contagens salvas com sucesso.")

        return redirect("core:estoque_inventario_contagem", pk=pk)
