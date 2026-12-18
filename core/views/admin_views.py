import json
import logging
import re
from datetime import datetime, date, timedelta
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, HttpResponseForbidden, JsonResponse, StreamingHttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import TemplateView, ListView, DetailView, CreateView, UpdateView
from django.utils import timezone

from core.constants import TipoRefeicao, TipoComponenteCardapio, CategoriaInsumo
from core.forms import (
    ComponenteCardapioForm,
    ComponenteIngredienteFormSet,
    FuncionarioCreateForm,
    FuncionarioUpdateForm,
    PontoDeEntradaForm,
)
from core.models import (
    CalendarioAcademico,
    ConfiguracaoOperacional,
    CardapioRefeicao,
    ComponenteCardapio,
    Estudante,
    Insumo,
    LogAcessoBandejao,
    PerfilFuncionario,
    PontoDeEntrada,
    RefeicaoPreProgramada,
)
from core.permissions import PermissaoAdminMixin, PermissaoCardapiosMixin, PermissaoEstoqueMixin
from core.services.analytics_service import AnalyticsService
from core.services.menu_service import MenuService
from core.services.instagram_menu_service import InstagramMenuService, DIAS_SEMANA_PT
from core.services.menu_optimization_service import MenuOptimizationSolver
from core.services.procurement_service import ProcurementService

logger = logging.getLogger(__name__)


def _parse_request_data(request):
    if request.content_type and "application/json" in request.content_type:
        body = request.body.decode("utf-8") if request.body else "{}"
        parsed = json.loads(body or "{}")
        if not isinstance(parsed, dict):
            raise ValueError("Payload JSON deve ser um objeto.")
        return parsed
    return request.POST


def _parse_date_or_none(valor: str):
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        return None


def _parse_bool(valor, default: bool = False) -> bool:
    if valor is None:
        return default
    if isinstance(valor, bool):
        return valor
    return str(valor).strip().lower() in ("1", "true", "sim", "yes", "on")


def _parse_int_list(raw_val, campo: str):
    if raw_val is None:
        return []
    if not isinstance(raw_val, list):
        raise ValueError(f"O campo '{campo}' deve ser uma lista.")
    resultado = []
    for item in raw_val:
        val_int = int(item)
        if val_int <= 0:
            raise ValueError(f"O campo '{campo}' contém identificador inválido.")
        resultado.append(val_int)
    return resultado


class AdminDashboardLiveView(PermissaoAdminMixin, TemplateView):
    template_name = "administracao/dashboard_live.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        metricas = AnalyticsService.obter_metricas_tempo_real()
        context["metricas"] = metricas
        context["config"], _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        return context


class AlterarStatusTurnoAPIView(PermissaoAdminMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"error": "Payload JSON inválido."}, status=400)

        acao = data.get("acao")
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)

        if acao == "ABRIR_CAFE":
            config.cafe_aberto = True
            config.almoco_aberto = False
            config.jantar_aberto = False
            config.bloqueio_emergencia = False
        elif acao == "ABRIR_ALMOCO":
            config.cafe_aberto = False
            config.almoco_aberto = True
            config.jantar_aberto = False
            config.bloqueio_emergencia = False
        elif acao == "ABRIR_JANTAR":
            config.cafe_aberto = False
            config.almoco_aberto = False
            config.jantar_aberto = True
            config.bloqueio_emergencia = False
        elif acao == "FECHAR_TODOS":
            config.cafe_aberto = False
            config.almoco_aberto = False
            config.jantar_aberto = False
        elif acao == "TOGGLE_EMERGENCIA":
            config.bloqueio_emergencia = not config.bloqueio_emergencia
        else:
            return JsonResponse({"error": f"Ação '{acao}' não reconhecida."}, status=400)

        try:
            if request.user.is_authenticated:
                config.atualizado_por = request.user
            config.save()

            return JsonResponse({
                "sucesso": True,
                "turno_ativo": config.get_refeicao_ativa(),
                "cafe_aberto": config.cafe_aberto,
                "almoco_aberto": config.almoco_aberto,
                "jantar_aberto": config.jantar_aberto,
                "bloqueio_emergencia": config.bloqueio_emergencia,
            })
        except Exception:
            logger.exception("Erro ao alterar status do turno (%s).", acao)
            return JsonResponse({"error": "Erro interno ao atualizar o status do turno."}, status=500)


class LiveMetricsAPIView(PermissaoAdminMixin, View):
    def get(self, request, *args, **kwargs):
        metricas = AnalyticsService.obter_metricas_tempo_real()
        return JsonResponse(metricas)


# ==============================================================================
# GESTÃO DE CARDÁPIOS & VALOR CALÓRICO (REFORMULADO)
# ==============================================================================

class CardapioListCreateView(PermissaoCardapiosMixin, View):
    """
    Visão geral dos cardápios planejados, organizados por data e refeição,
    com atalho de destaque para a nova tela de cadastro de refeição.
    """
    template_name = "administracao/cardapios_list.html"

    def get(self, request, *args, **kwargs):
        hoje = timezone.localtime(timezone.now()).date()
        qs = CardapioRefeicao.objects.all().select_related(
            "proteina_principal",
            "proteina_secundaria",
            "opcao_vegana",
            "guarnicao",
            "bebida",
            "fruta",
        ).prefetch_related(
            "acompanhamentos",
            "saladas",
            "bebidas",
            "sobremesas",
        )

        data_inicio = request.GET.get("data_inicio", "").strip()
        data_fim = request.GET.get("data_fim", "").strip()
        tipo_refeicao = request.GET.get("tipo_refeicao", "").strip()
        if data_inicio:
            qs = qs.filter(data_refeicao__gte=data_inicio)
        if data_fim:
            qs = qs.filter(data_refeicao__lte=data_fim)
        if tipo_refeicao:
            qs = qs.filter(tipo_refeicao=tipo_refeicao)

        from django.core.paginator import Paginator
        paginator = Paginator(qs.order_by("-data_refeicao", "tipo_refeicao"), 18)
        page_obj = paginator.get_page(request.GET.get("page"))

        total_cardapios = CardapioRefeicao.objects.count()
        total_componentes = ComponenteCardapio.objects.filter(ativo=True).count()
        total_modelos = RefeicaoPreProgramada.objects.filter(ativo=True).count()

        visao = request.GET.get("visao", "lista").strip()
        semana_str = request.GET.get("semana", "").strip()
        try:
            data_ref_sem = datetime.strptime(semana_str, "%Y-%m-%d").date() if semana_str else hoje
        except ValueError:
            data_ref_sem = hoje
        segunda = data_ref_sem - timedelta(days=data_ref_sem.weekday())
        domingo = segunda + timedelta(days=6)

        grade_semana = []
        if visao == "grade":
            cardapios_sem = (
                CardapioRefeicao.objects.filter(data_refeicao__range=(segunda, domingo))
                .select_related("proteina_principal", "opcao_vegana", "guarnicao")
            )
            mapa_sem = {(c.data_refeicao, c.tipo_refeicao): c for c in cardapios_sem}
            dias_nomes = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
            for i in range(7):
                d = segunda + timedelta(days=i)
                grade_semana.append({
                    "data": d,
                    "data_iso": d.isoformat(),
                    "dia_nome": dias_nomes[i],
                    "cafe": mapa_sem.get((d, TipoRefeicao.CAFE)),
                    "almoco": mapa_sem.get((d, TipoRefeicao.ALMOCO)),
                    "jantar": mapa_sem.get((d, TipoRefeicao.JANTAR)),
                })

        return render(request, self.template_name, {
            "cardapios": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
            "is_paginated": page_obj.has_other_pages(),
            "hoje": hoje,
            "total_cardapios": total_cardapios,
            "total_componentes": total_componentes,
            "total_modelos": total_modelos,
            "data_inicio": data_inicio,
            "data_fim": data_fim,
            "tipo_refeicao": tipo_refeicao,
            "visao": visao,
            "grade_semana": grade_semana,
            "segunda_iso": segunda.isoformat(),
            "semana_anterior_iso": (segunda - timedelta(days=7)).isoformat(),
            "semana_proxima_iso": (segunda + timedelta(days=7)).isoformat(),
            "periodo_semana_label": f"{segunda:%d/%m/%Y} a {domingo:%d/%m/%Y}",
        })


class CardapioDuplicarSemanaView(PermissaoCardapiosMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            origem = datetime.strptime(request.POST.get("segunda_origem", "").strip(), "%Y-%m-%d").date()
            destino = datetime.strptime(request.POST.get("segunda_destino", "").strip(), "%Y-%m-%d").date()
            sobrescrever = request.POST.get("sobrescrever") == "on"
            seg_orig = origem - timedelta(days=origem.weekday())
            seg_dest = destino - timedelta(days=destino.weekday())
            res = MenuService.duplicar_semana(seg_orig, seg_dest, sobrescrever=sobrescrever)
            messages.success(request, f"Semana duplicada: {res['copiados']} cardápios copiados, {res['ignorados']} ignorados.")
        except (ValueError, ValidationError) as e:
            messages.error(request, str(e.message if hasattr(e, "message") else e))
        return redirect("core:cardapios_hub")


class CardapioDeleteView(PermissaoCardapiosMixin, View):
    def post(self, request, pk, *args, **kwargs):
        from core.models import RequisicaoProducao
        cardapio = get_object_or_404(CardapioRefeicao, pk=pk)
        if LogAcessoBandejao.objects.filter(cardapio=cardapio).exists() or RequisicaoProducao.objects.filter(cardapio=cardapio).exists():
            messages.error(
                request,
                "Não é possível excluir este cardápio porque já existem acessos na catraca ou requisições de cozinha vinculados a ele.",
            )
            return redirect("core:cardapios_hub")
        cardapio.delete()
        messages.success(request, "Cardápio excluído com sucesso.")
        return redirect("core:cardapios_hub")


class CardapioCadastrarView(PermissaoCardapiosMixin, View):
    """
    Tela avançada de cadastro e edição de refeição com:
    - Data e Refeição
    - Digitação de integrantes com dropdown de correspondência automática
    - Botão azul para adicionar personalizado com popup
    - Cálculo de calorias ao vivo
    """
    template_name = "administracao/cardapio_cadastrar.html"

    def get(self, request, pk=None, *args, **kwargs):
        cardapio_edit = None
        if pk:
            cardapio_edit = get_object_or_404(
                CardapioRefeicao.objects.select_related(
                    "proteina_principal",
                    "proteina_secundaria",
                    "opcao_vegana",
                    "guarnicao",
                    "bebida",
                    "fruta",
                ).prefetch_related(
                    "acompanhamentos",
                    "saladas",
                    "bebidas",
                    "sobremesas",
                ),
                pk=pk,
            )

        # Componentes ativos agrupados para uso inicial
        componentes = ComponenteCardapio.objects.filter(ativo=True).order_by("nome")
        componentes_json = [
            {
                "id": c.pk,
                "nome": c.nome,
                "tipo": c.tipo,
                "tipo_display": c.get_tipo_display(),
                "kcal": float(c.valor_energetico_kcal),
                "ingredientes": c.ingredientes or "",
            }
            for c in componentes
        ]

        # Modelos de refeição pré-programados
        modelos_preprogramados = [
            m.to_dict() for m in RefeicaoPreProgramada.objects.filter(ativo=True).prefetch_related(
                "acompanhamentos", "saladas", "bebidas", "sobremesas"
            ).select_related(
                "proteina_principal", "proteina_secundaria", "opcao_vegana", "guarnicao"
            )
        ]

        def _comp_dict(comp):
            return {
                "id": comp.pk,
                "nome": comp.nome,
                "kcal": float(comp.valor_energetico_kcal),
                "ingredientes": comp.ingredientes or "",
            }

        bebidas_edit = list(cardapio_edit.bebidas.all()) if cardapio_edit else []
        sobremesas_edit = list(cardapio_edit.sobremesas.all()) if cardapio_edit else []

        data_qs = request.GET.get("data", "").strip()
        turno_qs = request.GET.get("turno", "").strip().upper()
        if turno_qs not in dict(TipoRefeicao.choices):
            turno_qs = "ALMOCO"

        cardapio_data = {
            "id": cardapio_edit.pk if cardapio_edit else None,
            "data_refeicao": str(cardapio_edit.data_refeicao) if cardapio_edit else data_qs,
            "tipo_refeicao": cardapio_edit.tipo_refeicao if cardapio_edit else turno_qs,
            "proteina_principal": _comp_dict(cardapio_edit.proteina_principal) if cardapio_edit and cardapio_edit.proteina_principal else None,
            "proteina_secundaria": _comp_dict(cardapio_edit.proteina_secundaria) if cardapio_edit and cardapio_edit.proteina_secundaria else None,
            "opcao_vegana": _comp_dict(cardapio_edit.opcao_vegana) if cardapio_edit and cardapio_edit.opcao_vegana else None,
            "guarnicao": _comp_dict(cardapio_edit.guarnicao) if cardapio_edit and cardapio_edit.guarnicao else None,
            "acompanhamentos": [_comp_dict(a) for a in cardapio_edit.acompanhamentos.all()] if cardapio_edit else [],
            "saladas": [_comp_dict(s) for s in cardapio_edit.saladas.all()] if cardapio_edit else [],
            "bebidas": [_comp_dict(b) for b in bebidas_edit] if bebidas_edit else (
                [_comp_dict(cardapio_edit.bebida)] if cardapio_edit and cardapio_edit.bebida else []
            ),
            "sobremesas": [_comp_dict(f) for f in sobremesas_edit] if sobremesas_edit else (
                [_comp_dict(cardapio_edit.fruta)] if cardapio_edit and cardapio_edit.fruta else []
            ),
        }

        return render(request, self.template_name, {
            "cardapio_edit": cardapio_edit,
            "cardapio_data": cardapio_data,
            "componentes_data": componentes_json,
            "modelos_preprogramados_data": modelos_preprogramados,
        })

    def post(self, request, pk=None, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"error": "Payload JSON inválido."}, status=400)

        try:
            data_refeicao_str = str(data.get("data_refeicao", "")).strip()
            tipo_refeicao = str(data.get("tipo_refeicao", "")).strip()

            if not data_refeicao_str:
                return JsonResponse({"error": "A data da refeição é estritamente obrigatória. Por favor, selecione uma data no calendário."}, status=400)
            if not tipo_refeicao:
                return JsonResponse({"error": "O turno da refeição é obrigatório."}, status=400)

            data_refeicao = datetime.strptime(data_refeicao_str, "%Y-%m-%d").date()

            prot_id = data.get("proteina_principal_id")
            veg_id = data.get("opcao_vegana_id")
            guarn_id = data.get("guarnicao_id")

            if not prot_id or not veg_id or not guarn_id:
                return JsonResponse({"error": "Proteína principal, opção vegana e guarnição são obrigatórias."}, status=400)

            prot_princ = get_object_or_404(ComponenteCardapio, pk=prot_id)
            veg_opt = get_object_or_404(ComponenteCardapio, pk=veg_id)
            guarn = get_object_or_404(ComponenteCardapio, pk=guarn_id)

            prot_sec_id = data.get("proteina_secundaria_id")
            prot_sec = ComponenteCardapio.objects.filter(pk=prot_sec_id).first() if prot_sec_id else None

            acomp_ids = _parse_int_list(data.get("acompanhamentos_ids", []), "acompanhamentos_ids")
            saladas_ids = _parse_int_list(data.get("saladas_ids", []), "saladas_ids")
            bebidas_ids = _parse_int_list(data.get("bebidas_ids", []), "bebidas_ids")
            sobremesas_ids = _parse_int_list(data.get("sobremesas_ids", []), "sobremesas_ids")

            acompanhamentos = list(ComponenteCardapio.objects.filter(pk__in=acomp_ids))
            saladas = list(ComponenteCardapio.objects.filter(pk__in=saladas_ids))
            bebidas = list(ComponenteCardapio.objects.filter(pk__in=bebidas_ids))
            sobremesas = list(ComponenteCardapio.objects.filter(pk__in=sobremesas_ids))

            cardapio = MenuService.salvar_ou_atualizar_cardapio(
                data_refeicao=data_refeicao,
                tipo_refeicao=tipo_refeicao,
                proteina_principal=prot_princ,
                opcao_vegana=veg_opt,
                guarnicao=guarn,
                acompanhamentos=acompanhamentos,
                saladas=saladas,
                proteina_secundaria=prot_sec,
                bebidas=bebidas,
                sobremesas=sobremesas,
                cardapio_id=pk,
            )

            messages.success(request, f"Refeição ({cardapio.get_tipo_refeicao_display()} de {cardapio.data_refeicao.strftime('%d/%m/%Y')}) cadastrada com sucesso! Total: {cardapio.calorias_totais} kcal.")
            return JsonResponse({
                "sucesso": True,
                "cardapio_id": cardapio.pk,
                "calorias_totais": str(cardapio.calorias_totais),
                "redirect_url": reverse_lazy("core:cardapios_hub"),
            })

        except Http404:
            return JsonResponse({"error": "Um ou mais componentes culinários selecionados não foram encontrados."}, status=404)
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else str(e)
            return JsonResponse({"error": str(msg)}, status=400)
        except (ValueError, TypeError):
            return JsonResponse({"error": "Dados inválidos informados para o cardápio."}, status=400)
        except Exception:
            logger.exception("Erro inesperado ao processar cadastro de cardápio.")
            return JsonResponse({"error": "Erro interno ao processar cardápio."}, status=500)


class ComponenteBuscaAPIView(PermissaoCardapiosMixin, View):
    """
    Busca rápida de itens culinários com correspondência instantânea por texto e tipo.
    """
    def get(self, request, *args, **kwargs):
        q = request.GET.get("q", "").strip()
        tipo = request.GET.get("tipo", "").strip()

        qs = ComponenteCardapio.objects.filter(ativo=True)
        if tipo:
            qs = qs.filter(tipo=tipo)
        if q:
            qs = qs.filter(nome__icontains=q)

        resultados = [
            {
                "id": c.pk,
                "nome": c.nome,
                "tipo": c.tipo,
                "tipo_display": c.get_tipo_display(),
                "kcal": float(c.valor_energetico_kcal),
                "ingredientes": c.ingredientes or "",
            }
            for c in qs.order_by("-vezes_utilizado", "nome")[:20]
        ]
        return JsonResponse({"componentes": resultados})


class ComponenteRapidoAPIView(PermissaoCardapiosMixin, View):
    """
    Criação rápida de um item culinário via modal/popup instantâneo.
    Retorna o componente cadastrado para ser selecionado automaticamente.
    """
    def post(self, request, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"error": "Payload JSON inválido."}, status=400)

        try:
            nome = str(data.get("nome", "")).strip()
            tipo = str(data.get("tipo", "")).strip()
            kcal = data.get("valor_energetico_kcal")
            ingredientes = str(data.get("ingredientes", "")).strip()

            if not nome:
                return JsonResponse({"error": "O nome do item é obrigatório."}, status=400)
            if not tipo or tipo not in TipoComponenteCardapio.values:
                return JsonResponse({"error": f"Tipo '{tipo}' inválido."}, status=400)
            if kcal is None or str(kcal).strip() == "":
                return JsonResponse({"error": "O valor calórico (kcal) é obrigatório."}, status=400)

            kcal_dec = Decimal(str(kcal))
            if not kcal_dec.is_finite() or kcal_dec < Decimal("0"):
                return JsonResponse({"error": "O valor calórico (kcal) deve ser um número válido e não negativo."}, status=400)

            comp, created = ComponenteCardapio.objects.get_or_create(
                nome=nome,
                tipo=tipo,
                defaults={
                    "valor_energetico_kcal": kcal_dec,
                    "ingredientes": ingredientes,
                    "ativo": True,
                },
            )
            if not created:
                comp.valor_energetico_kcal = kcal_dec
                if ingredientes:
                    comp.ingredientes = ingredientes
                comp.ativo = True
                comp.save()

            return JsonResponse({
                "sucesso": True,
                "criado": created,
                "componente": {
                    "id": comp.pk,
                    "nome": comp.nome,
                    "tipo": comp.tipo,
                    "tipo_display": comp.get_tipo_display(),
                    "kcal": float(comp.valor_energetico_kcal),
                    "ingredientes": comp.ingredientes or "",
                },
            })
        except (InvalidOperation, ValueError, TypeError):
            return JsonResponse({"error": "Valor calórico (kcal) inválido."}, status=400)
        except Exception:
            logger.exception("Erro ao criar item culinário rápido.")
            return JsonResponse({"error": "Erro interno ao criar item culinário."}, status=500)


class RefeicaoPreProgramadaListAPIView(PermissaoCardapiosMixin, View):
    """
    Retorna lista de modelos de refeições pré-programadas em formato JSON.
    """
    def get(self, request, *args, **kwargs):
        modelos = [
            m.to_dict() for m in RefeicaoPreProgramada.objects.filter(ativo=True).prefetch_related(
                "acompanhamentos", "saladas", "bebidas", "sobremesas"
            ).select_related(
                "proteina_principal", "proteina_secundaria", "opcao_vegana", "guarnicao"
            )
        ]
        return JsonResponse({"modelos": modelos})


class RefeicaoPreProgramadaSalvarAPIView(PermissaoCardapiosMixin, View):
    """
    Salva a composição atual como uma nova refeição pré-programada (modelo).
    """
    def post(self, request, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"error": "Payload JSON inválido."}, status=400)

        try:
            nome = str(data.get("nome", "")).strip()
            if not nome:
                return JsonResponse({"error": "O nome do modelo de refeição é obrigatório."}, status=400)

            prot_id = data.get("proteina_principal_id")
            veg_id = data.get("opcao_vegana_id")
            guarn_id = data.get("guarnicao_id")

            if not prot_id or not veg_id or not guarn_id:
                return JsonResponse({"error": "Para salvar um modelo, informe pelo menos a Proteína Principal, Opção Vegana e Guarnição."}, status=400)

            proteina_principal = get_object_or_404(ComponenteCardapio, pk=prot_id)
            opcao_vegana = get_object_or_404(ComponenteCardapio, pk=veg_id)
            guarnicao = get_object_or_404(ComponenteCardapio, pk=guarn_id)

            proteina_secundaria = None
            prot_sec_id = data.get("proteina_secundaria_id")
            if prot_sec_id:
                proteina_secundaria = ComponenteCardapio.objects.filter(pk=prot_sec_id).first()

            tipo_padrao = str(data.get("tipo_refeicao_padrao") or TipoRefeicao.ALMOCO).strip()
            if tipo_padrao not in TipoRefeicao.values:
                return JsonResponse({"error": "Turno padrão de refeição inválido."}, status=400)

            modelo, created = RefeicaoPreProgramada.objects.update_or_create(
                nome=nome,
                defaults={
                    "descricao": str(data.get("descricao", "")).strip(),
                    "tipo_refeicao_padrao": tipo_padrao,
                    "proteina_principal": proteina_principal,
                    "proteina_secundaria": proteina_secundaria,
                    "opcao_vegana": opcao_vegana,
                    "guarnicao": guarnicao,
                    "ativo": True,
                }
            )

            if "acompanhamentos_ids" in data:
                acomp_ids = _parse_int_list(data["acompanhamentos_ids"], "acompanhamentos_ids")
                modelo.acompanhamentos.set(ComponenteCardapio.objects.filter(pk__in=acomp_ids))
            if "saladas_ids" in data:
                sal_ids = _parse_int_list(data["saladas_ids"], "saladas_ids")
                modelo.saladas.set(ComponenteCardapio.objects.filter(pk__in=sal_ids))
            if "bebidas_ids" in data:
                beb_ids = _parse_int_list(data["bebidas_ids"], "bebidas_ids")
                modelo.bebidas.set(ComponenteCardapio.objects.filter(pk__in=beb_ids))
            if "sobremesas_ids" in data:
                sob_ids = _parse_int_list(data["sobremesas_ids"], "sobremesas_ids")
                modelo.sobremesas.set(ComponenteCardapio.objects.filter(pk__in=sob_ids))

            return JsonResponse({
                "sucesso": True,
                "criado": created,
                "mensagem": f"Refeição pré-programada '{modelo.nome}' salva com sucesso!",
                "modelo": modelo.to_dict(),
            })
        except Http404:
            return JsonResponse({"error": "Componente culinário informado não foi encontrado."}, status=404)
        except (ValueError, TypeError):
            return JsonResponse({"error": "Parâmetros inválidos ao salvar refeição pré-programada."}, status=400)
        except Exception:
            logger.exception("Erro ao salvar refeição pré-programada.")
            return JsonResponse({"error": "Erro interno ao salvar refeição pré-programada."}, status=500)


class RefeicaoPreProgramadaExcluirAPIView(PermissaoCardapiosMixin, View):
    """
    Desativa um modelo pré-programado.
    """
    def post(self, request, pk, *args, **kwargs):
        try:
            modelo = get_object_or_404(RefeicaoPreProgramada, pk=pk)
            modelo.ativo = False
            modelo.save(update_fields=["ativo"])
            return JsonResponse({"sucesso": True, "mensagem": f"Refeição pré-programada '{modelo.nome}' desativada."})
        except Http404:
            return JsonResponse({"error": "Refeição pré-programada não encontrada."}, status=404)
        except Exception:
            logger.exception("Erro ao desativar modelo pré-programado pk=%s.", pk)
            return JsonResponse({"error": "Erro interno ao desativar modelo."}, status=500)


class ComponenteCreateView(PermissaoCardapiosMixin, CreateView):
    model = ComponenteCardapio
    form_class = ComponenteCardapioForm
    template_name = "cardapios/componente_form.html"
    success_url = reverse_lazy("core:componentes_list")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_menu"] = "componentes"
        ctx["componentes_recentes"] = ComponenteCardapio.objects.all().order_by("-id")[:15]
        if self.request.POST:
            ctx["formset"] = ComponenteIngredienteFormSet(self.request.POST, prefix="bom")
        else:
            ctx["formset"] = ComponenteIngredienteFormSet(prefix="bom")
        return ctx

    def form_valid(self, form):
        has_formset = "bom-TOTAL_FORMS" in self.request.POST
        formset = self.get_context_data()["formset"] if has_formset else None
        if has_formset and not formset.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        with transaction.atomic():
            comp = form.save()
            if has_formset:
                formset.instance = comp
                formset.save()
        if self.request.headers.get("x-requested-with") == "XMLHttpRequest" or self.request.content_type == "application/json":
            return JsonResponse({
                "sucesso": True,
                "id": comp.pk,
                "nome": comp.nome,
                "tipo": comp.tipo,
                "kcal": str(comp.valor_energetico_kcal),
                "ingredientes": comp.ingredientes or "",
            })
        messages.success(self.request, f"Componente '{comp.nome}' adicionado com sucesso!")
        return redirect("core:cardapios_hub")

    def form_invalid(self, form):
        if self.request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"sucesso": False, "erros": form.errors}, status=400)
        messages.error(self.request, "Erro ao adicionar componente.")
        return redirect("core:cardapios_hub")


class ComponenteListView(PermissaoCardapiosMixin, ListView):
    model = ComponenteCardapio
    template_name = "cardapios/componentes_list.html"
    context_object_name = "componentes"
    paginate_by = 25

    def get_queryset(self):
        qs = (
            ComponenteCardapio.objects.annotate(qtd_insumos=Count("itens_ficha_tecnica"))
            .order_by("tipo", "nome")
        )
        q = self.request.GET.get("q", "").strip()
        tipo = self.request.GET.get("tipo", "").strip()
        ativo = self.request.GET.get("ativo", "").strip()
        if q:
            qs = qs.filter(Q(nome__icontains=q) | Q(ingredientes__icontains=q))
        if tipo:
            qs = qs.filter(tipo=tipo)
        if ativo in ("1", "0"):
            qs = qs.filter(ativo=(ativo == "1"))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_menu"] = "componentes"
        ctx["tipos_choices"] = ComponenteCardapio._meta.get_field("tipo").choices
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["tipo_filtro"] = self.request.GET.get("tipo", "").strip()
        ctx["ativo_filtro"] = self.request.GET.get("ativo", "").strip()
        return ctx


class ComponenteUpdateView(PermissaoCardapiosMixin, UpdateView):
    model = ComponenteCardapio
    form_class = ComponenteCardapioForm
    template_name = "cardapios/componente_form.html"
    success_url = reverse_lazy("core:componentes_list")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_menu"] = "componentes"
        ctx["editando"] = True
        if self.request.POST:
            ctx["formset"] = ComponenteIngredienteFormSet(
                self.request.POST, instance=self.object, prefix="bom"
            )
        else:
            ctx["formset"] = ComponenteIngredienteFormSet(
                instance=self.object, prefix="bom"
            )
        return ctx

    def form_valid(self, form):
        ctx = self.get_context_data()
        formset = ctx["formset"]
        if not formset.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        with transaction.atomic():
            comp = form.save()
            formset.save()
        messages.success(self.request, f"Componente '{comp.nome}' atualizado com sucesso!")
        return redirect(self.success_url)


class ComponenteToggleAtivoView(PermissaoCardapiosMixin, View):
    def post(self, request, pk):
        comp = get_object_or_404(ComponenteCardapio, pk=pk)
        comp.ativo = not comp.ativo
        comp.save(update_fields=["ativo"])
        estado = "ativado" if comp.ativo else "desativado"
        messages.success(request, f"Componente '{comp.nome}' {estado}.")
        return redirect("core:componentes_list")


_CALENDARIO_TIPOS = [
    ("LETIVO", "Dia Letivo"),
    ("FERIADO", "Feriado"),
    ("RECESSO", "Recesso / Férias"),
    ("EMENDA", "Emenda de Feriado"),
    ("PROVAS", "Semana de Provas"),
]


def _calendario_defaults(tipo: str, descricao: str) -> dict:
    return {
        "is_letivo": tipo in ("LETIVO", "PROVAS"),
        "is_feriado": tipo == "FERIADO",
        "is_recesso": tipo == "RECESSO",
        "is_emenda_feriado": tipo == "EMENDA",
        "is_semana_provas": tipo == "PROVAS",
        "descricao_evento": descricao,
    }


class CalendarioAcademicoView(PermissaoAdminMixin, View):
    template_name = "administracao/calendario_academico.html"

    def get(self, request):
        hoje = timezone.localdate()
        ano = int(request.GET.get("ano", hoje.year))
        mes = int(request.GET.get("mes", hoje.month))
        if mes < 1 or mes > 12:
            mes = hoje.month
        dias = CalendarioAcademico.objects.filter(
            data__year=ano, data__month=mes
        ).order_by("data")
        return render(request, self.template_name, {
            "active_menu": "admin_calendario",
            "ano": ano,
            "mes": mes,
            "dias": dias,
            "tipos_dia": _CALENDARIO_TIPOS,
        })

    def post(self, request):
        data_str = request.POST.get("data", "").strip()
        tipo = request.POST.get("tipo", "LETIVO").strip()
        descricao = request.POST.get("descricao", "").strip()
        if data_str:
            try:
                data_obj = date.fromisoformat(data_str)
                CalendarioAcademico.objects.update_or_create(
                    data=data_obj,
                    defaults=_calendario_defaults(tipo, descricao),
                )
                messages.success(request, f"Dia {data_obj.strftime('%d/%m/%Y')} atualizado.")
            except ValueError:
                messages.error(request, "Data inválida.")
        return redirect(f"{reverse('core:admin_calendario')}?ano={request.POST.get('ano', '')}&mes={request.POST.get('mes', '')}")


class CalendarioAplicarPeriodoView(PermissaoAdminMixin, View):
    def post(self, request):
        inicio_str = request.POST.get("data_inicio", "").strip()
        fim_str = request.POST.get("data_fim", "").strip()
        tipo = request.POST.get("tipo", "RECESSO").strip()
        descricao = request.POST.get("descricao", "").strip()
        try:
            d_ini = date.fromisoformat(inicio_str)
            d_fim = date.fromisoformat(fim_str)
            if d_fim < d_ini or (d_fim - d_ini).days > 180:
                raise ValueError("Intervalo inválido (máx 180 dias).")
            cur = d_ini
            count = 0
            defaults = _calendario_defaults(tipo, descricao)
            with transaction.atomic():
                while cur <= d_fim:
                    CalendarioAcademico.objects.update_or_create(
                        data=cur,
                        defaults=defaults,
                    )
                    cur += timedelta(days=1)
                    count += 1
            messages.success(request, f"{count} dias atualizados no calendário acadêmico.")
        except ValueError as e:
            messages.error(request, f"Erro ao aplicar período: {e}")
        return redirect("core:admin_calendario")


class AnaliseAlunosListView(PermissaoAdminMixin, ListView):
    model = Estudante
    template_name = "administracao/analise_alunos.html"
    context_object_name = "estudantes"
    paginate_by = 30

    def get_queryset(self):
        qs = Estudante.objects.all().order_by("nome_completo")
        q = self.request.GET.get("q", "").strip()
        categoria = self.request.GET.get("categoria", "").strip()
        status = self.request.GET.get("status", "").strip()

        if q:
            qs = qs.filter(Q(matricula__icontains=q) | Q(nome_completo__icontains=q))
        if categoria:
            qs = qs.filter(categoria=categoria)
        if status:
            qs = qs.filter(status_elegibilidade=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["categoria_filtro"] = self.request.GET.get("categoria", "")
        context["status_filtro"] = self.request.GET.get("status", "")
        return context


class EstudanteAcaoLoteView(PermissaoAdminMixin, View):
    def post(self, request, *args, **kwargs):
        from core.services.student_batch_service import StudentBatchService

        ids_raw = request.POST.getlist("estudante_ids[]")
        novo_status = request.POST.get("novo_status", "").strip()
        motivo = request.POST.get("motivo", "").strip()
        try:
            estudante_ids = [int(i) for i in ids_raw if str(i).isdigit()]
            qtd = StudentBatchService.atualizar_elegibilidade_lote(
                estudante_ids=estudante_ids,
                novo_status=novo_status,
                motivo=motivo,
                operador=request.user,
            )
            messages.success(request, f"Elegibilidade atualizada em lote para {qtd} estudante(s).")
        except ValidationError as e:
            messages.error(request, str(e.message if hasattr(e, "message") else e))
        return redirect("core:admin_alunos")


class DossieAlunoDetailView(PermissaoAdminMixin, DetailView):
    model = Estudante
    template_name = "administracao/dossie_aluno.html"
    context_object_name = "estudante"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        dossie = AnalyticsService.obter_dossie_aluno(self.object.pk)
        context["metricas"] = dossie["metricas"]
        context["historico_logs"] = dossie["historico_logs"]
        return context


class SuperLogAuditoriaView(PermissaoAdminMixin, ListView):
    model = LogAcessoBandejao
    template_name = "administracao/super_log.html"
    context_object_name = "logs"
    paginate_by = 50

    def get_queryset(self):
        qs = LogAcessoBandejao.objects.select_related("estudante", "ponto_entrada").order_by("-data_hora")

        matricula = self.request.GET.get("matricula", "").strip()
        data_inicio = _parse_date_or_none(self.request.GET.get("data_inicio", "").strip())
        data_fim = _parse_date_or_none(self.request.GET.get("data_fim", "").strip())
        refeicao = self.request.GET.get("refeicao", "").strip()
        resultado = self.request.GET.get("resultado", "").strip()
        somente_trocas = self.request.GET.get("somente_trocas", "").strip()

        if matricula:
            qs = qs.filter(matricula_lida=matricula)
        if data_inicio:
            qs = qs.filter(data_referencia__gte=data_inicio)
        if data_fim:
            qs = qs.filter(data_referencia__lte=data_fim)
        if refeicao:
            qs = qs.filter(tipo_refeicao=refeicao)
        if resultado == "LIBERADO":
            qs = qs.filter(acesso_liberado=True)
        elif resultado == "BLOQUEADO":
            qs = qs.filter(acesso_liberado=False)
        if somente_trocas == "1":
            qs = qs.filter(foi_refeicao_troca=True)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filtros"] = self.request.GET
        return context


class ExportarSuperLogCSVView(PermissaoAdminMixin, View):
    def get(self, request, *args, **kwargs):
        qs = LogAcessoBandejao.objects.all().order_by("-data_hora")

        matricula = request.GET.get("matricula", "").strip()
        data_inicio = _parse_date_or_none(request.GET.get("data_inicio", "").strip())
        data_fim = _parse_date_or_none(request.GET.get("data_fim", "").strip())
        refeicao = request.GET.get("refeicao", "").strip()
        resultado = request.GET.get("resultado", "").strip()
        somente_trocas = request.GET.get("somente_trocas", "").strip()

        if matricula:
            qs = qs.filter(matricula_lida=matricula)
        if data_inicio:
            qs = qs.filter(data_referencia__gte=data_inicio)
        if data_fim:
            qs = qs.filter(data_referencia__lte=data_fim)
        if refeicao:
            qs = qs.filter(tipo_refeicao=refeicao)
        if resultado == "LIBERADO":
            qs = qs.filter(acesso_liberado=True)
        elif resultado == "BLOQUEADO":
            qs = qs.filter(acesso_liberado=False)
        if somente_trocas == "1":
            qs = qs.filter(foi_refeicao_troca=True)

        logger.info(
            "Auditoria CSV Super-Log exportado por usuario=%s (id=%s) matricula=%s inicio=%s fim=%s.",
            re.sub(r"[\r\n]+", " ", request.user.username),
            request.user.pk,
            re.sub(r"[\r\n]+", " ", matricula),
            data_inicio,
            data_fim,
        )

        response = StreamingHttpResponse(
            AnalyticsService.gerar_csv_super_log(qs),
            content_type="text/csv; charset=utf-8",
        )
        timestamp = timezone.localtime(timezone.now()).strftime("%Y%m%d_%H%M%S")
        response["Content-Disposition"] = f'attachment; filename="super_log_bandex_{timestamp}.csv"'
        return response


# ==============================================================================
# GESTÃO DE FUNCIONÁRIOS (ADMINISTRAÇÃO)
# ==============================================================================

class FuncionarioListView(PermissaoAdminMixin, ListView):
    model = PerfilFuncionario
    template_name = "administracao/funcionarios_list.html"
    context_object_name = "funcionarios"
    paginate_by = 25

    def get_queryset(self):
        qs = PerfilFuncionario.objects.select_related("user").order_by("nome_completo")
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(Q(nome_completo__icontains=q) | Q(user__username__icontains=q))
        return qs


class FuncionarioCreateView(PermissaoAdminMixin, CreateView):
    model = PerfilFuncionario
    form_class = FuncionarioCreateForm
    template_name = "administracao/funcionario_form.html"
    success_url = reverse_lazy("core:admin_funcionarios")

    def form_valid(self, form):
        funcionario = form.save()
        messages.success(self.request, f"Funcionário '{funcionario.nome_completo}' cadastrado com sucesso!")
        return redirect(self.success_url)


class FuncionarioUpdateView(PermissaoAdminMixin, UpdateView):
    model = PerfilFuncionario
    form_class = FuncionarioUpdateForm
    template_name = "administracao/funcionario_form.html"
    success_url = reverse_lazy("core:admin_funcionarios")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and self.permissao_func(request.user):
            obj = get_object_or_404(PerfilFuncionario.objects.select_related("user"), pk=kwargs.get("pk"))
            if obj.user.is_superuser and not request.user.is_superuser:
                return HttpResponseForbidden("Acesso negado: apenas superusuários podem editar outros superusuários.")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["request_user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        funcionario = form.save()
        messages.success(self.request, f"Cadastro de '{funcionario.nome_completo}' atualizado com sucesso!")
        return redirect(self.success_url)


# ==============================================================================
# GESTÃO DE PONTOS DE ENTRADA / CATRACAS (ADMINISTRAÇÃO)
# ==============================================================================

class PontoDeEntradaAdminListView(PermissaoAdminMixin, ListView):
    model = PontoDeEntrada
    template_name = "administracao/pontos_list.html"
    context_object_name = "pontos"

    def get_queryset(self):
        return PontoDeEntrada.objects.all().order_by("codigo")


class PontoDeEntradaCreateView(PermissaoAdminMixin, CreateView):
    model = PontoDeEntrada
    form_class = PontoDeEntradaForm
    template_name = "administracao/ponto_form.html"
    success_url = reverse_lazy("core:admin_pontos")

    def form_valid(self, form):
        ponto = form.save()
        messages.success(self.request, f"Ponto de entrada '{ponto.nome}' cadastrado com sucesso!")
        return redirect(self.success_url)


class PontoDeEntradaUpdateView(PermissaoAdminMixin, UpdateView):
    model = PontoDeEntrada
    form_class = PontoDeEntradaForm
    template_name = "administracao/ponto_form.html"
    success_url = reverse_lazy("core:admin_pontos")

    def form_valid(self, form):
        ponto = form.save()
        messages.success(self.request, f"Ponto de entrada '{ponto.nome}' atualizado com sucesso!")
        return redirect(self.success_url)


class PontoDeEntradaToggleStatusView(PermissaoAdminMixin, View):
    def post(self, request, pk, *args, **kwargs):
        ponto = get_object_or_404(PontoDeEntrada, pk=pk)
        ponto.ativo = not ponto.ativo
        ponto.save()
        status_txt = "ativada" if ponto.ativo else "desativada"
        messages.success(request, f"Catraca '{ponto.nome}' {status_txt}!")
        return redirect("core:admin_pontos")


# ==============================================================================
# FERRAMENTA DE GERAÇÃO DE ARTES PARA INSTAGRAM FEED (1080x1350)
# ==============================================================================

class InstagramCardapioGeneratorView(PermissaoCardapiosMixin, TemplateView):
    """
    Ferramenta interativa de geração e pré-visualização de artes para o Instagram Feed (1080x1350).
    Permite navegar pelos 7 dias da semana, visualizar a imagem gerada e baixar individualmente ou em lote (ZIP).
    """
    template_name = "administracao/instagram_generator.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        hoje = timezone.localtime(timezone.now()).date()

        data_str = self.request.GET.get("data", "").strip()
        semana_str = self.request.GET.get("semana", "").strip()

        if semana_str:
            try:
                base_date = datetime.strptime(semana_str, "%Y-%m-%d").date()
            except ValueError:
                base_date = hoje
        else:
            dias_ate_segunda = (7 - hoje.weekday()) % 7
            if dias_ate_segunda == 0:
                dias_ate_segunda = 7
            base_date = hoje + timedelta(days=dias_ate_segunda)

        segunda = base_date - timedelta(days=base_date.weekday())
        domingo = segunda + timedelta(days=6)

        if data_str:
            try:
                dia_ativo = datetime.strptime(data_str, "%Y-%m-%d").date()
            except ValueError:
                dia_ativo = segunda
        else:
            dia_ativo = segunda

        cardapios_semana = set(
            CardapioRefeicao.objects.filter(
                data_refeicao__range=(segunda, domingo),
                tipo_refeicao__in=[TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR],
            ).values_list("data_refeicao", "tipo_refeicao")
        )

        dias_semana = []
        for i in range(7):
            d = segunda + timedelta(days=i)
            tem_almoco = (d, TipoRefeicao.ALMOCO) in cardapios_semana
            tem_jantar = (d, TipoRefeicao.JANTAR) in cardapios_semana
            dias_semana.append({
                "data": d,
                "data_str": str(d),
                "data_formatada": d.strftime("%d/%m"),
                "dia_nome": DIAS_SEMANA_PT.get(d.weekday(), "Dia"),
                "dia_curto": DIAS_SEMANA_PT.get(d.weekday(), "Dia").split("-")[0],
                "ativo": (d == dia_ativo),
                "tem_cardapio": tem_almoco or tem_jantar,
                "tem_almoco": tem_almoco,
                "tem_jantar": tem_jantar,
            })

        cardapios_dia_ativo = {
            c.tipo_refeicao: c
            for c in CardapioRefeicao.objects.select_related(
                "proteina_principal",
                "proteina_secundaria",
                "opcao_vegana",
                "guarnicao",
                "bebida",
                "fruta",
            )
            .prefetch_related("acompanhamentos", "saladas", "bebidas", "sobremesas")
            .filter(
                data_refeicao=dia_ativo,
                tipo_refeicao__in=[TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR],
            )
        }
        almoco_ativo = cardapios_dia_ativo.get(TipoRefeicao.ALMOCO)
        jantar_ativo = cardapios_dia_ativo.get(TipoRefeicao.JANTAR)

        context.update({
            "segunda": segunda,
            "domingo": domingo,
            "semana_anterior": segunda - timedelta(days=7),
            "proxima_semana": segunda + timedelta(days=7),
            "dia_ativo": dia_ativo,
            "dias_semana": dias_semana,
            "almoco_ativo": almoco_ativo,
            "jantar_ativo": jantar_ativo,
        })
        return context


class InstagramCardapioImagemStreamView(PermissaoCardapiosMixin, View):
    """
    Endpoint que renderiza e transmite diretamente a imagem PNG de 1080x1350 para o navegador.
    Suporta ?download=1 para forçar o download com o nome do arquivo.
    """
    def get(self, request, *args, **kwargs):
        data_str = request.GET.get("data", "").strip()
        if not data_str:
            hoje = timezone.localtime(timezone.now()).date()
            data_alvo = hoje
        else:
            try:
                data_alvo = datetime.strptime(data_str, "%Y-%m-%d").date()
            except ValueError:
                data_alvo = timezone.localtime(timezone.now()).date()

        img_bytes = InstagramMenuService.gerar_bytes_imagem(data_alvo)
        dia_nome = DIAS_SEMANA_PT.get(data_alvo.weekday(), "cardapio").lower().replace("-", "_")
        nome_arquivo = f"cardapio_instagram_{dia_nome}_{data_alvo.strftime('%d_%m_%Y')}.png"

        disposition = "attachment" if request.GET.get("download") == "1" else "inline"
        response = HttpResponse(img_bytes, content_type="image/png")
        response["Content-Disposition"] = f'{disposition}; filename="{nome_arquivo}"'
        return response


class InstagramCardapioZipStreamView(PermissaoCardapiosMixin, View):
    """
    Gera e faz o download de um pacote .ZIP contendo todas as 7 imagens da semana para o feed.
    """
    def get(self, request, *args, **kwargs):
        semana_str = request.GET.get("data_inicio", "").strip()
        if not semana_str:
            hoje = timezone.localtime(timezone.now()).date()
            dias_ate_segunda = (7 - hoje.weekday()) % 7
            if dias_ate_segunda == 0:
                dias_ate_segunda = 7
            segunda = hoje + timedelta(days=dias_ate_segunda)
        else:
            try:
                base_date = datetime.strptime(semana_str, "%Y-%m-%d").date()
                segunda = base_date - timedelta(days=base_date.weekday())
            except ValueError:
                segunda = timezone.localtime(timezone.now()).date()

        zip_bytes = InstagramMenuService.gerar_zip_semana(segunda)
        nome_arquivo = f"cardapios_instagram_semana_{segunda.strftime('%d_%m_%Y')}.zip"

        response = HttpResponse(zip_bytes, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{nome_arquivo}"'
        return response


class InstagramCardapioSeedSemanaAPIView(PermissaoCardapiosMixin, View):
    """
    API para gerar automaticamente dados de cardápio realistas no banco para uma semana completa (restrita a dev/testes).
    """
    def post(self, request, *args, **kwargs):
        if not (settings.DEBUG or getattr(settings, "TESTING", False)):
            return JsonResponse(
                {"error": "Recurso de geração automática de cardápios fictícios desabilitado em produção."},
                status=403,
            )
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"error": "Payload JSON inválido."}, status=400)

        try:
            semana_str = str(data.get("semana", "")).strip()
            if semana_str:
                base_date = datetime.strptime(semana_str, "%Y-%m-%d").date()
                segunda = base_date - timedelta(days=base_date.weekday())
            else:
                hoje = timezone.localtime(timezone.now()).date()
                dias_ate_segunda = (7 - hoje.weekday()) % 7
                if dias_ate_segunda == 0:
                    dias_ate_segunda = 7
                segunda = hoje + timedelta(days=dias_ate_segunda)

            cardapios = InstagramMenuService.gerar_cardapios_semana_falsos(segunda)
            return JsonResponse({
                "sucesso": True,
                "mensagem": f"14 refeições foram geradas e salvas no banco de dados para a semana de {segunda.strftime('%d/%m/%Y')} a {(segunda + timedelta(days=6)).strftime('%d/%m/%Y')}!",
                "total_refeicoes": len(cardapios),
            })
        except ValueError:
            return JsonResponse({"error": "Data da semana inválida. Use o formato YYYY-MM-DD."}, status=400)
        except Exception:
            logger.exception("Erro ao gerar cardápios da semana.")
            return JsonResponse({"error": "Erro interno ao gerar cardápios da semana."}, status=500)


class MenuOptimizationView(PermissaoCardapiosMixin, TemplateView):
    """
    Tela administrativa para Sugestão e Otimização de Cardápio com IA (Fase 4 MILP).
    Permite ao nutricionista configurar o horizonte (7 ou 30 dias), restrições,
    gerar a grade ótima com HiGHS e revisar/editar/aprovar antes de persistir.
    """
    template_name = "administracao/otimizador_cardapio_ia.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        hoje = timezone.localtime(timezone.now()).date()

        dias_ate_segunda = (7 - hoje.weekday()) % 7
        if dias_ate_segunda == 0:
            dias_ate_segunda = 7
        proxima_segunda = hoje + timedelta(days=dias_ate_segunda)
        fim_semana = proxima_segunda + timedelta(days=6)
        fim_mes = proxima_segunda + timedelta(days=29)

        componentes = list(ComponenteCardapio.objects.filter(ativo=True).order_by("nome"))
        componentes_json = [
            {
                "id": c.pk,
                "nome": c.nome,
                "tipo": c.tipo,
                "tipo_display": c.get_tipo_display(),
                "categoria_proteica": c.categoria_proteica or "",
                "metodo_cocao": c.metodo_cocao or "",
                "kcal": float(c.valor_energetico_kcal),
                "ingredientes": c.ingredientes or "",
            }
            for c in componentes
        ]

        context.update({
            "hoje": hoje,
            "data_inicio_sugerida": proxima_segunda.isoformat(),
            "data_fim_7d_sugerida": fim_semana.isoformat(),
            "data_fim_30d_sugerida": fim_mes.isoformat(),
            "componentes_data": componentes_json,
            "tipos_refeicao": TipoRefeicao.choices,
        })
        return context


class MenuOptimizationGenerateAPIView(PermissaoCardapiosMixin, View):
    """
    API assíncrona para executar a otimização MILP do cardápio via SciPy HiGHS.
    """
    def post(self, request, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"sucesso": False, "mensagem": "Payload JSON inválido."}, status=400)

        try:
            data_inicio_str = data.get("data_inicio")
            data_fim_str = data.get("data_fim")
            dias = int(data.get("dias", 7))
            turnos = data.get("turnos") or [TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR]
            apenas_dias_uteis = _parse_bool(data.get("apenas_dias_uteis"), default=False)
            kcal_min = float(data.get("kcal_min", 750.0))
            kcal_max = float(data.get("kcal_max", 1200.0))
            custo_max = float(data.get("custo_max")) if data.get("custo_max") else 16.0
            cooldown_dias = int(data.get("cooldown_proteina_dias", 4))
            evitar_cocao = _parse_bool(data.get("evitar_cocao_consecutiva"), default=True)

            if data_inicio_str:
                data_inicio = date.fromisoformat(str(data_inicio_str))
            else:
                hoje = timezone.localtime(timezone.now()).date()
                data_inicio = hoje + timedelta(days=1)

            data_fim = date.fromisoformat(str(data_fim_str)) if data_fim_str else None

            solver = MenuOptimizationSolver(
                data_inicio=data_inicio,
                data_fim=data_fim,
                dias=dias,
                turnos=turnos,
                apenas_dias_uteis=apenas_dias_uteis,
                kcal_min=kcal_min,
                kcal_max=kcal_max,
                custo_max_per_capita=custo_max,
                cooldown_proteina_dias=cooldown_dias,
                evitar_cocao_consecutiva=evitar_cocao,
            )

            resultado = solver.otimizar()
            return JsonResponse(resultado)
        except (ValueError, TypeError):
            return JsonResponse({"sucesso": False, "mensagem": "Parâmetros inválidos para a otimização de cardápio."}, status=400)
        except Exception:
            logger.exception("Erro inesperado na otimização MILP de cardápio.")
            return JsonResponse({"sucesso": False, "mensagem": "Erro interno ao executar a otimização MILP."}, status=500)


class MenuOptimizationApproveAPIView(PermissaoCardapiosMixin, View):
    """
    API assíncrona para aprovação e gravação da grade no banco de dados (CardapioRefeicao).
    """
    def post(self, request, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"sucesso": False, "mensagem": "Payload JSON inválido."}, status=400)

        try:
            slots = data.get("slots", [])
            sobrescrever = _parse_bool(data.get("sobrescrever"), default=True)

            if not slots or not isinstance(slots, list):
                return JsonResponse({"sucesso": False, "mensagem": "Nenhuma refeição informada para gravação."}, status=400)

            resultado = MenuOptimizationSolver.salvar_grade_aprovada(
                slots_aprovados=slots,
                sobrescrever_existentes=sobrescrever,
            )
            return JsonResponse(resultado)
        except (ValueError, TypeError, KeyError):
            return JsonResponse({"sucesso": False, "mensagem": "Dados inválidos para gravação da grade aprovada."}, status=400)
        except Exception:
            logger.exception("Erro ao salvar grade oficial otimizada.")
            return JsonResponse({"sucesso": False, "mensagem": "Erro interno ao salvar grade oficial."}, status=500)


class ProcurementDashboardView(PermissaoEstoqueMixin, TemplateView):
    """
    Tela administrativa para Gestão de Suprimentos & Cálculo de Compras (Fase 5).
    Exibe a lista de insumos com explosão de FTP, conferência de estoque físico e exportações.
    """
    template_name = "administracao/compras_suprimentos.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        hoje = timezone.localtime(timezone.now()).date()

        dias_ate_segunda = (7 - hoje.weekday()) % 7
        if dias_ate_segunda == 0:
            dias_ate_segunda = 7
        proxima_segunda = hoje + timedelta(days=dias_ate_segunda)
        proximo_domingo = proxima_segunda + timedelta(days=6)

        # Cálculo inicial para a próxima semana
        dados_iniciais = ProcurementService.calcular_ordem_compras(
            data_inicio=proxima_segunda,
            data_fim=proximo_domingo,
        )

        context.update({
            "hoje": hoje,
            "data_inicio_sugerida": proxima_segunda.isoformat(),
            "data_fim_sugerida": proximo_domingo.isoformat(),
            "dados_compras_data": dados_iniciais,
            "categorias_insumo": CategoriaInsumo.choices,
        })
        return context


class ProcurementCalculateAPIView(PermissaoEstoqueMixin, View):
    """
    API assíncrona para recalcular a ordem de compras com filtros e conferência de estoque físico.
    """
    def post(self, request, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"sucesso": False, "mensagem": "Payload JSON inválido."}, status=400)

        try:
            data_inicio_str = data.get("data_inicio")
            data_fim_str = data.get("data_fim")
            margem = float(data.get("margem_seguranca", 0.04))
            split_animal = float(data.get("split_proteina_animal", 0.88))
            usar_p85 = _parse_bool(data.get("usar_p85"), default=True)
            conferencia_estoque = data.get("conferencia_estoque", {})
            if not isinstance(conferencia_estoque, dict):
                raise ValueError("conferencia_estoque deve ser um objeto.")

            # Converte chaves de estoque para inteiros
            estoque_formatado = {int(k): float(v) for k, v in conferencia_estoque.items() if str(v).strip() != ""}

            hoje = timezone.localtime(timezone.now()).date()
            data_inicio = date.fromisoformat(str(data_inicio_str)) if data_inicio_str else hoje
            data_fim = date.fromisoformat(str(data_fim_str)) if data_fim_str else (data_inicio + timedelta(days=6))

            resultado = ProcurementService.calcular_ordem_compras(
                data_inicio=data_inicio,
                data_fim=data_fim,
                margem_seguranca=margem,
                split_proteina_animal=split_animal,
                usar_p85=usar_p85,
                conferencia_estoque=estoque_formatado,
            )
            return JsonResponse({"sucesso": True, "dados": resultado})
        except (ValueError, TypeError):
            return JsonResponse({"sucesso": False, "mensagem": "Parâmetros inválidos para o cálculo de compras."}, status=400)
        except Exception:
            logger.exception("Erro inesperado no cálculo de ordem de compras.")
            return JsonResponse({"sucesso": False, "mensagem": "Erro interno no cálculo de compras."}, status=500)


class ProcurementUpdateStockAPIView(PermissaoEstoqueMixin, View):
    """
    API para atualizar imediatamente o estoque atual de um insumo no banco de dados.
    """
    def post(self, request, *args, **kwargs):
        try:
            data = _parse_request_data(request)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"sucesso": False, "mensagem": "Payload JSON inválido."}, status=400)

        try:
            insumo_id = int(data.get("insumo_id"))
            novo_estoque = float(data.get("novo_estoque", 0.0))

            insumo = ProcurementService.atualizar_estoque_fisico(
                insumo_id,
                novo_estoque,
                operador=request.user,
            )
            return JsonResponse({
                "sucesso": True,
                "mensagem": f"Estoque de {insumo.nome} atualizado para {insumo.estoque_atual} {insumo.unidade_base}!",
                "estoque_atual": float(insumo.estoque_atual),
            })
        except Insumo.DoesNotExist:
            return JsonResponse({"sucesso": False, "mensagem": "Insumo não encontrado."}, status=404)
        except (ValueError, TypeError):
            return JsonResponse({"sucesso": False, "mensagem": "Parâmetros inválidos para atualização de estoque."}, status=400)
        except Exception:
            logger.exception("Erro inesperado ao atualizar estoque físico.")
            return JsonResponse({"sucesso": False, "mensagem": "Erro interno ao atualizar estoque."}, status=500)


class ProcurementExportExcelView(PermissaoEstoqueMixin, View):
    """
    Endpoint para download da planilha Excel formatada (.xlsx).
    """
    def get(self, request, *args, **kwargs):
        try:
            hoje = timezone.localtime(timezone.now()).date()
            data_inicio_str = request.GET.get("data_inicio")
            data_fim_str = request.GET.get("data_fim")
            margem = float(request.GET.get("margem", 0.04))
            split_animal = float(request.GET.get("split_animal", 0.88))
            usar_p85 = request.GET.get("usar_p85", "true").lower() == "true"

            data_inicio = date.fromisoformat(data_inicio_str) if data_inicio_str else hoje
            data_fim = date.fromisoformat(data_fim_str) if data_fim_str else (data_inicio + timedelta(days=6))

            dados_compras = ProcurementService.calcular_ordem_compras(
                data_inicio=data_inicio,
                data_fim=data_fim,
                margem_seguranca=margem,
                split_proteina_animal=split_animal,
                usar_p85=usar_p85,
            )

            excel_buffer = ProcurementService.gerar_planilha_excel(dados_compras)
            nome_arquivo = f"ordem_compras_bandex_{data_inicio.strftime('%d_%m_%Y')}_a_{data_fim.strftime('%d_%m_%Y')}.xlsx"

            response = HttpResponse(
                excel_buffer.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            response["Content-Disposition"] = f'attachment; filename="{nome_arquivo}"'
            return response
        except ValueError:
            return HttpResponse("Parâmetros de exportação inválidos.", status=400)
        except Exception:
            logger.exception("Erro ao exportar planilha Excel de compras.")
            return HttpResponse("Erro interno ao exportar planilha Excel.", status=500)


class ProcurementExportPDFView(PermissaoEstoqueMixin, View):
    """
    Endpoint para download do relatório executivo em PDF (.pdf).
    """
    def get(self, request, *args, **kwargs):
        try:
            hoje = timezone.localtime(timezone.now()).date()
            data_inicio_str = request.GET.get("data_inicio")
            data_fim_str = request.GET.get("data_fim")
            margem = float(request.GET.get("margem", 0.04))
            split_animal = float(request.GET.get("split_animal", 0.88))
            usar_p85 = request.GET.get("usar_p85", "true").lower() == "true"

            data_inicio = date.fromisoformat(data_inicio_str) if data_inicio_str else hoje
            data_fim = date.fromisoformat(data_fim_str) if data_fim_str else (data_inicio + timedelta(days=6))

            dados_compras = ProcurementService.calcular_ordem_compras(
                data_inicio=data_inicio,
                data_fim=data_fim,
                margem_seguranca=margem,
                split_proteina_animal=split_animal,
                usar_p85=usar_p85,
            )

            pdf_buffer = ProcurementService.gerar_documento_pdf(dados_compras)
            nome_arquivo = f"ordem_compras_bandex_{data_inicio.strftime('%d_%m_%Y')}_a_{data_fim.strftime('%d_%m_%Y')}.pdf"

            response = HttpResponse(pdf_buffer.getvalue(), content_type="application/pdf")
            response["Content-Disposition"] = f'attachment; filename="{nome_arquivo}"'
            return response
        except ValueError:
            return HttpResponse("Parâmetros de exportação inválidos.", status=400)
        except Exception:
            logger.exception("Erro ao exportar relatório PDF de compras.")
            return HttpResponse("Erro interno ao exportar relatório PDF.", status=500)



class IASaudeDashboardView(PermissaoAdminMixin, View):
    template_name = "administracao/ia_saude.html"

    def get(self, request):
        from core.models import MetricaConsumoRefeicao
        from core.services.demand_forecasting_service import DemandForecastingService

        status_modelo = DemandForecastingService.obter_status_modelo()
        turnos_recentes = MetricaConsumoRefeicao.objects.order_by("-data_refeicao", "tipo_refeicao")[:14]
        return render(request, self.template_name, {
            "active_menu": "ia_saude",
            "status_modelo": status_modelo,
            "turnos_recentes": turnos_recentes,
        })

    def post(self, request):
        from django.core.cache import cache
        from core.models import MetricaConsumoRefeicao

        acao = request.POST.get("acao", "").strip()
        if acao == "desperdicio":
            metrica_id = request.POST.get("metrica_id")
            kg_str = request.POST.get("desperdicio_total_kg", "0").strip()
            try:
                m = get_object_or_404(MetricaConsumoRefeicao, pk=metrica_id)
                m.desperdicio_total_kg = Decimal(kg_str)
                m.save(update_fields=["desperdicio_total_kg"])
                messages.success(request, f"Desperdício atualizado para {m.data_refeicao:%d/%m/%Y} ({m.get_tipo_refeicao_display()}).")
            except (InvalidOperation, ValueError):
                messages.error(request, "Valor de desperdício inválido.")
        elif acao == "retreinar":
            if not cache.add("bandex:ml:training_lock", 1, timeout=300):
                messages.warning(request, "Treinamento em cooldown ou já em execução (aguarde 5 minutos).")
            else:
                messages.success(request, "Lock de treinamento registrado. Execute o comando treinar_modelo_demanda para atualizar o modelo.")
        return redirect("core:admin_ia_saude")


class DossieAlunoPDFView(PermissaoAdminMixin, View):
    def get(self, request, pk):
        from core.services.analytics_service import AnalyticsService
        from core.services.report_pdf_service import ReportPDFService

        dossie = AnalyticsService.obter_dossie_aluno(pk)
        pdf_bytes = ReportPDFService.gerar_dossie_aluno_pdf(dossie)
        matricula = dossie["estudante"].matricula
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="dossie_{matricula}.pdf"'
        return resp
