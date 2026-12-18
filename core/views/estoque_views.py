import logging
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View

from core.constants import (
    CategoriaInsumo,
    StatusInventario,
    StatusLote,
    StatusRequisicaoProducao,
    TipoMovimentacaoEstoque,
)
from core.models import (
    AlmoxarifadoLocal,
    CardapioRefeicao,
    Fornecedor,
    Insumo,
    InventarioEstoque,
    ItemInventario,
    LoteInsumo,
    MovimentacaoEstoque,
    RequisicaoProducao,
)
from core.permissions import PermissaoEstoqueMixin
from core.services.kitchen_requisition_service import KitchenRequisitionService
from core.services.stock_engine_service import (
    EstoqueException,
    EstoqueInsuficienteError,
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

        if filtro_status == "abaixo_minimo":
            insumos_qs = insumos_qs.filter(estoque_atual__lte=F("estoque_minimo"))
        elif filtro_status == "zerado":
            insumos_qs = insumos_qs.filter(estoque_atual__lte=Decimal("0.000"))

        insumos_lista = list(insumos_qs.order_by("nome"))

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
                ins_val = insumo_ids[i].strip() if i < len(insumo_ids) else ""
                lote_val = lotes[i].strip() if i < len(lotes) else ""
                qtd_val = quantidades[i].strip() if i < len(quantidades) else ""
                if not ins_val or not lote_val or not qtd_val:
                    continue

                if i >= len(locais_id) or i >= len(custos) or i >= len(validades):
                    messages.error(request, f"Item #{i + 1}: dados incompletos (local, custo ou validade ausente).")
                    return redirect("core:estoque_entrada_nf")

                item_dict = {
                    "insumo_id": int(ins_val),
                    "numero_lote": lote_val,
                    "local_armazenamento_id": int(locais_id[i]),
                    "quantidade": Decimal(qtd_val),
                    "custo_unitario": Decimal(custos[i].strip()),
                    "data_validade": validades[i].strip(),
                    "data_fabricacao": fabricacoes[i].strip() if i < len(fabricacoes) and fabricacoes[i].strip() else None,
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
        except (ValueError, TypeError, InvalidOperation):
            messages.error(request, "Dados inválidos informados nos campos da nota fiscal.")
            return redirect("core:estoque_entrada_nf")
        except Exception:
            logger.exception("Erro inesperado na entrada de nota fiscal.")
            messages.error(request, "Erro interno no processamento da entrada de nota fiscal.")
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

            tipo_movimentacao = request.POST.get("tipo_movimentacao", TipoMovimentacaoEstoque.PERDA_AVARIA).strip()

            mov = StockEngineService.registrar_perda_avaria(
                insumo_id=insumo_id,
                lote_id=lote_id,
                quantidade=quantidade,
                operador=request.user,
                motivo=motivo,
                tipo_movimentacao=tipo_movimentacao,
            )

            messages.success(
                request,
                f"Perda/Avaria registrada com sucesso! {quantidade} baixados no livro-razão de auditoria."
            )
            return redirect("core:estoque_hub")

        except EstoqueException as e:
            messages.error(request, f"Erro ao registrar avaria: {e}")
            return redirect("core:estoque_avaria_nova")
        except (ValueError, TypeError, InvalidOperation):
            messages.error(request, "Informe valores numéricos válidos para registrar a avaria.")
            return redirect("core:estoque_avaria_nova")
        except Exception:
            logger.exception("Erro inesperado no registro de perda/avaria.")
            messages.error(request, "Erro interno ao registrar perda/avaria.")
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
        ).prefetch_related("itens__insumo").annotate(
            total_itens=Count("itens")
        ).order_by("-data_refeicao", "-criado_em")

        if filtro_status:
            requisicoes_qs = requisicoes_qs.filter(status=filtro_status)

        if data_str:
            try:
                data_filtro = datetime.strptime(data_str, "%Y-%m-%d").date()
                requisicoes_qs = requisicoes_qs.filter(data_refeicao=data_filtro)
            except ValueError:
                pass

        # Cardápios futuros ou de hoje sem requisição ativa (exclui apenas APROVADA/DISPENSADA; CANCELADA pode gerar nova)
        hoje = timezone.localtime(timezone.now()).date()
        cardapios_sem_req = (
            CardapioRefeicao.objects.filter(data_refeicao__gte=hoje)
            .exclude(
                requisicoes_estoque__status__in=[
                    StatusRequisicaoProducao.APROVADA,
                    StatusRequisicaoProducao.DISPENSADA,
                ]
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
        except (ValueError, TypeError):
            messages.error(request, "Parâmetros inválidos para gerar a requisição.")
            return redirect("core:estoque_requisicoes")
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
        """Efetua a liberação física e débito sanitário FEFO, ou cancela a requisição."""
        acao = request.POST.get("acao", "dispensar").strip()
        try:
            if acao == "cancelar":
                motivo = request.POST.get("motivo", "").strip()
                req = KitchenRequisitionService.cancelar_requisicao_producao(
                    requisicao_id=pk,
                    operador=request.user,
                    motivo=motivo,
                )
                messages.success(request, f"Requisição {req.codigo} cancelada com sucesso.")
                return redirect("core:estoque_requisicao_detail", pk=pk)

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
        local_id_raw = request.POST.get("local_id", "").strip()
        obs = request.POST.get("observacoes", "").strip()

        try:
            local_id = int(local_id_raw)
        except (ValueError, TypeError):
            messages.error(request, "Local de armazenamento inválido.")
            return redirect("core:estoque_inventario")

        local = get_object_or_404(AlmoxarifadoLocal, pk=local_id, ativo=True)

        inv_existente = InventarioEstoque.objects.filter(
            local=local,
            status__in=[StatusInventario.ABERTO, StatusInventario.CONCILIADO],
        ).first()
        if inv_existente:
            messages.error(
                request,
                f"Já existe um inventário aberto para '{local.nome}' ({inv_existente.codigo}). "
                f"Conclua ou cancele o inventário atual antes de abrir outro.",
            )
            return redirect("core:estoque_inventario_contagem", pk=inv_existente.pk)

        # Gera código único de inventário com precisão de segundos + sufixo aleatório
        agora_local = timezone.localtime(timezone.now())
        hoje = agora_local.date()
        codigo_inv = (
            f"INV-{local.codigo[:8].upper()}-{hoje.strftime('%Y%m%d')}-"
            f"{agora_local.strftime('%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
        )

        with transaction.atomic():
            inventario = InventarioEstoque.objects.create(
                codigo=codigo_inv,
                local=local,
                responsavel_abertura=request.user,
                observacoes=obs or f"Inventário periódico aberto em {hoje:%d/%m/%Y}.",
                status=StatusInventario.ABERTO,
            )

            # Pré-carrega itens do local para conferência em lote (bulk_create)
            lotes_locais = LoteInsumo.objects.filter(
                local_armazenamento=local,
                status=StatusLote.ATIVO,
                quantidade_atual__gt=Decimal("0.000"),
            ).select_related("insumo")

            ItemInventario.objects.bulk_create(
                [
                    ItemInventario(
                        inventario=inventario,
                        insumo=lote.insumo,
                        lote=lote,
                        saldo_sistema_congelado=lote.quantidade_atual,
                        saldo_fisico_contado=lote.quantidade_atual,
                        diferenca=Decimal("0.000"),
                        custo_unitario_momento=lote.custo_unitario_aquisicao,
                    )
                    for lote in lotes_locais
                ]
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
            ).prefetch_related("itens_contados__insumo", "itens_contados__lote"),
            pk=pk,
        )

        itens = list(inventario.itens_contados.all())
        divergencia_total = sum((item.valor_divergencia for item in itens), Decimal("0.00"))

        context = {
            "inventario": inventario,
            "itens": itens,
            "divergencia_total": divergencia_total,
        }
        return render(request, "estoque/inventario_contagem.html", context)

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        acao = request.POST.get("acao", "salvar")

        if acao == "cancelar":
            try:
                motivo = request.POST.get("motivo", "").strip()
                inv = StockEngineService.cancelar_inventario(
                    inventario_id=pk,
                    operador=request.user,
                    motivo=motivo,
                )
                messages.success(request, f"Inventário {inv.codigo} cancelado com sucesso.")
            except EstoqueException as e:
                messages.error(request, str(e))
            return redirect("core:estoque_inventario_contagem", pk=pk)

        with transaction.atomic():
            inventario = get_object_or_404(
                InventarioEstoque.objects.select_for_update().select_related("local"),
                pk=pk,
            )

            if inventario.status in (StatusInventario.APROVADO, StatusInventario.CANCELADO):
                messages.warning(request, "Este inventário já foi encerrado e não aceita alterações.")
                return redirect("core:estoque_inventario_contagem", pk=pk)

            itens_ids = request.POST.getlist("item_id[]")
            contagens = request.POST.getlist("quantidade_contada[]")

            itens_existentes = {
                str(it.pk): it
                for it in inventario.itens_contados.select_related("insumo", "lote")
            }

            itens_para_atualizar = []
            for raw_id, raw_qtd in zip(itens_ids, contagens):
                item_obj = itens_existentes.get(str(raw_id).strip())
                raw_qtd_str = str(raw_qtd).strip()
                if not item_obj or not raw_qtd_str:
                    continue
                try:
                    qtd_contada = Decimal(raw_qtd_str)
                except InvalidOperation:
                    messages.error(request, f"Quantidade inválida informada para '{item_obj.insumo.nome}'.")
                    return redirect("core:estoque_inventario_contagem", pk=pk)

                if not qtd_contada.is_finite() or qtd_contada < Decimal("0.000"):
                    messages.error(
                        request,
                        f"A contagem física de '{item_obj.insumo.nome}' deve ser um número válido e não negativo.",
                    )
                    return redirect("core:estoque_inventario_contagem", pk=pk)

                item_obj.quantidade_contada = round(qtd_contada, 3)
                item_obj.calcular_divergencia()
                itens_para_atualizar.append(item_obj)

            if itens_para_atualizar:
                ItemInventario.objects.bulk_update(
                    itens_para_atualizar,
                    ["saldo_fisico_contado", "diferenca"],
                )

            if acao == "aprovar":
                # Finaliza o inventário e grava ajustes no ledger de estoque com bloqueio pessimista
                inventario.status = StatusInventario.APROVADO
                inventario.responsavel_aprovacao = request.user
                inventario.data_conclusao = timezone.now()

                itens_lista = sorted(
                    list(inventario.itens_contados.select_related("insumo", "lote")),
                    key=lambda it: (it.insumo_id, it.lote_id or 0),
                )

                total_div = Decimal("0.00")
                for it in itens_lista:
                    it.calcular_divergencia()
                    it.save(update_fields=["diferenca"])
                    total_div += it.valor_divergencia

                    # Ajusta saldo do lote se houver divergência
                    if it.lote_id and it.quantidade_contada != it.quantidade_sistema:
                        insumo_locked = Insumo.objects.select_for_update().get(pk=it.insumo_id)
                        lote_locked = LoteInsumo.objects.select_for_update().get(pk=it.lote_id)

                        delta = it.quantidade_contada - it.quantidade_sistema
                        tipo_ajuste = (
                            TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_SOBRA
                            if delta > 0
                            else TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_FALTA
                        )
                        saldo_ant = insumo_locked.estoque_atual
                        saldo_pos = saldo_ant + delta

                        lote_locked.quantidade_atual = max(Decimal("0.000"), it.quantidade_contada)
                        if lote_locked.quantidade_atual == Decimal("0.000"):
                            lote_locked.status = StatusLote.ESGOTADO
                        lote_locked.save(update_fields=["quantidade_atual", "status", "atualizado_em"])

                        insumo_locked.estoque_atual = max(Decimal("0.000"), saldo_pos)
                        insumo_locked.save(update_fields=["estoque_atual", "atualizado_em"])

                        MovimentacaoEstoque.objects.create(
                            insumo=insumo_locked,
                            lote=lote_locked,
                            local_origem=inventario.local if delta < 0 else None,
                            local_destino=inventario.local if delta > 0 else None,
                            tipo=tipo_ajuste,
                            quantidade=abs(delta),
                            saldo_anterior=saldo_ant,
                            saldo_posterior=insumo_locked.estoque_atual,
                            custo_unitario_momento=it.custo_unitario_momento,
                            valor_total_movimento=round(abs(delta) * it.custo_unitario_momento, 2),
                            operador=request.user,
                            observacao_motivo=f"Ajuste automático de auditoria {inventario.codigo}.",
                        )

                inventario.valor_total_divergencia = total_div
                inventario.save(
                    update_fields=[
                        "status",
                        "responsavel_aprovacao",
                        "data_conclusao",
                        "valor_total_divergencia",
                    ]
                )

                messages.success(
                    request,
                    f"Auditoria {inventario.codigo} APROVADA com sucesso! Lançamentos de conciliação gerados no ledger."
                )
            else:
                messages.success(request, "Contagens salvas com sucesso.")

        return redirect("core:estoque_inventario_contagem", pk=pk)


class InsumoCatalogoListView(PermissaoEstoqueMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        from django.core.paginator import Paginator
        q = request.GET.get("q", "").strip()
        categoria = request.GET.get("categoria", "").strip()
        qs = Insumo.objects.filter(ativo=True).order_by("nome")
        if q:
            qs = qs.filter(Q(nome__icontains=q) | Q(codigo_sku__icontains=q))
        if categoria:
            qs = qs.filter(categoria=categoria)
        paginator = Paginator(qs, 20)
        page_obj = paginator.get_page(request.GET.get("page"))
        return render(request, "estoque/insumos_list.html", {
            "active_menu": "insumos",
            "insumos": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
            "is_paginated": page_obj.has_other_pages(),
            "q": q,
            "categoria_filtro": categoria,
            "categorias": CategoriaInsumo.choices,
        })


class LoteGlobalListView(PermissaoEstoqueMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        from django.core.paginator import Paginator
        q = request.GET.get("q", "").strip()
        status_f = request.GET.get("status", "").strip()
        qs = LoteInsumo.objects.select_related("insumo", "local_armazenamento", "fornecedor").order_by("data_validade")
        if q:
            qs = qs.filter(Q(numero_lote__icontains=q) | Q(insumo__nome__icontains=q))
        if status_f:
            qs = qs.filter(status=status_f)
        paginator = Paginator(qs, 25)
        page_obj = paginator.get_page(request.GET.get("page"))
        return render(request, "estoque/lotes_list.html", {
            "active_menu": "lotes",
            "lotes": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
            "is_paginated": page_obj.has_other_pages(),
            "q": q,
            "status_filtro": status_f,
            "status_choices": StatusLote.choices,
        })


class LoteTransferirView(PermissaoEstoqueMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        destino_id = request.POST.get("local_destino_id")
        qtd_str = request.POST.get("quantidade", "").strip()
        motivo = request.POST.get("motivo", "").strip()
        try:
            StockEngineService.transferir_lote_local(
                lote_id=pk,
                local_destino_id=int(destino_id),
                quantidade=Decimal(qtd_str),
                operador=request.user,
                motivo=motivo,
            )
            messages.success(request, "Transferência de lote realizada com sucesso.")
        except (EstoqueException, ValueError, TypeError, InvalidOperation) as e:
            messages.error(request, f"Erro ao transferir lote: {e}")
        return redirect("core:estoque_lotes_list")


class LoteQuarentenaView(PermissaoEstoqueMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        lote = get_object_or_404(LoteInsumo, pk=pk)
        lote.status = StatusLote.QUARENTENA if lote.status != StatusLote.QUARENTENA else StatusLote.ATIVO
        lote.save(update_fields=["status", "atualizado_em"])
        messages.success(request, f"Status do lote {lote.numero_lote} alterado para {lote.get_status_display()}.")
        return redirect("core:estoque_lotes_list")


class MovimentacoesGlobalListView(PermissaoEstoqueMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        import csv
        from django.core.paginator import Paginator

        qs = MovimentacaoEstoque.objects.select_related(
            "insumo", "lote", "local_origem", "local_destino", "operador"
        ).order_by("-data_hora")

        tipo = request.GET.get("tipo", "").strip()
        q = request.GET.get("q", "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        if q:
            qs = qs.filter(Q(insumo__nome__icontains=q) | Q(documento_fiscal__icontains=q))

        if request.GET.get("export") == "csv":
            def _safe_csv(val):
                s = str(val or "")
                return f"'{s}" if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s

            resp = HttpResponse(content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = 'attachment; filename="livro_razao_estoque.csv"'
            writer = csv.writer(resp)
            writer.writerow(["Data/Hora", "Tipo", "Insumo", "Lote", "Quantidade", "Saldo Após", "Operador", "Motivo"])
            for m in qs[:5000]:
                writer.writerow([
                    timezone.localtime(m.data_hora).strftime("%d/%m/%Y %H:%M"),
                    m.get_tipo_display(),
                    _safe_csv(m.insumo.nome),
                    _safe_csv(m.lote.numero_lote if m.lote else ""),
                    f"{m.sinal_contabil}{m.quantidade}",
                    str(m.saldo_posterior),
                    _safe_csv(m.operador.username if m.operador else ""),
                    _safe_csv(m.observacao_motivo),
                ])
            return resp

        paginator = Paginator(qs, 30)
        page_obj = paginator.get_page(request.GET.get("page"))
        return render(request, "estoque/movimentacoes_list.html", {
            "active_menu": "movimentacoes",
            "movimentacoes": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
            "is_paginated": page_obj.has_other_pages(),
            "tipo_filtro": tipo,
            "q": q,
            "tipos_choices": TipoMovimentacaoEstoque.choices,
        })


class EstoqueInsumosBuscaAPIView(PermissaoEstoqueMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        from django.http import JsonResponse
        q = request.GET.get("q", "").strip()
        qs = Insumo.objects.filter(ativo=True)
        if q:
            qs = qs.filter(Q(nome__icontains=q) | Q(codigo_sku__icontains=q))
        results = [
            {
                "id": i.pk,
                "nome": i.nome,
                "sku": i.codigo_sku,
                "unidade": i.unidade_base,
                "custo_unitario": float(i.custo_unitario),
                "estoque_atual": float(i.estoque_atual),
            }
            for i in qs.order_by("nome")[:20]
        ]
        return JsonResponse({"results": results})


class EstoqueLotesBuscaAPIView(PermissaoEstoqueMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        from django.http import JsonResponse
        insumo_id = request.GET.get("insumo_id")
        q = request.GET.get("q", "").strip()
        qs = LoteInsumo.objects.filter(
            status=StatusLote.ATIVO,
            quantidade_atual__gt=Decimal("0.000"),
        ).select_related("insumo", "local_armazenamento")
        if insumo_id:
            qs = qs.filter(insumo_id=insumo_id)
        if q:
            qs = qs.filter(Q(numero_lote__icontains=q) | Q(insumo__nome__icontains=q))
        results = [
            {
                "id": l.pk,
                "numero_lote": l.numero_lote,
                "insumo": l.insumo.nome,
                "local": l.local_armazenamento.nome,
                "validade": l.data_validade.strftime("%d/%m/%Y"),
                "quantidade_atual": float(l.quantidade_atual),
                "custo_unitario": float(l.custo_unitario_aquisicao),
            }
            for l in qs.order_by("data_validade")[:20]
        ]
        return JsonResponse({"results": results})


class RequisicaoRomaneioPrintView(PermissaoEstoqueMixin, View):
    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        req = get_object_or_404(
            RequisicaoProducao.objects.select_related("cardapio", "nutricionista_responsavel").prefetch_related(
                "itens__insumo"
            ),
            pk=pk,
        )
        return render(request, "estoque/requisicao_romaneio_print.html", {"requisicao": req})
