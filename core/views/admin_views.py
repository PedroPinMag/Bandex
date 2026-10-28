import json
from datetime import datetime
from django.contrib import messages
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import TemplateView, ListView, DetailView, CreateView, UpdateView
from django.utils import timezone

from core.forms import (
    CardapioRefeicaoForm,
    ComponenteCardapioForm,
    FuncionarioCreateForm,
    FuncionarioUpdateForm,
    PontoDeEntradaForm,
)
from core.models import (
    ConfiguracaoOperacional,
    CardapioRefeicao,
    ComponenteCardapio,
    Estudante,
    LogAcessoBandejao,
    PerfilFuncionario,
    PontoDeEntrada,
)
from core.permissions import PermissaoAdminMixin
from core.services.analytics_service import AnalyticsService
from core.services.menu_service import MenuService


class AdminDashboardLiveView(PermissaoAdminMixin, TemplateView):
    template_name = "administracao/dashboard_live.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        metricas = AnalyticsService.obter_metricas_tempo_real()
        context["metricas"] = metricas
        context["config"], _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        return context


@method_decorator(csrf_exempt, name="dispatch")
class AlterarStatusTurnoAPIView(PermissaoAdminMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            if request.content_type == "application/json":
                data = json.loads(request.body.decode("utf-8"))
            else:
                data = request.POST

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
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)


class LiveMetricsAPIView(PermissaoAdminMixin, View):
    def get(self, request, *args, **kwargs):
        metricas = AnalyticsService.obter_metricas_tempo_real()
        return JsonResponse(metricas)


class CardapioListCreateView(PermissaoAdminMixin, View):
    template_name = "administracao/cardapios_list.html"

    def get(self, request, *args, **kwargs):
        hoje = timezone.localtime(timezone.now()).date()
        cardapios = CardapioRefeicao.objects.all().order_by("-data_refeicao", "tipo_refeicao")[:30]
        componentes = ComponenteCardapio.objects.filter(ativo=True).order_by("tipo", "nome")
        form_cardapio = CardapioRefeicaoForm(initial={"data_refeicao": hoje})
        form_componente = ComponenteCardapioForm()

        return render(request, self.template_name, {
            "cardapios": cardapios,
            "componentes": componentes,
            "form_cardapio": form_cardapio,
            "form_componente": form_componente,
        })

    def post(self, request, *args, **kwargs):
        form = CardapioRefeicaoForm(request.POST)
        if form.is_valid():
            cardapio = form.save(commit=False)
            cardapio.save()
            form.save_m2m()
            cardapio.calorias_totais = cardapio.calcular_calorias_totais()
            cardapio.save(update_fields=["calorias_totais"])
            messages.success(request, f"Cardápio para {cardapio.get_tipo_refeicao_display()} salvo com sucesso!")
            return redirect("core:admin_cardapios")
        else:
            messages.error(request, "Erro ao salvar cardápio. Verifique os campos preenchidos.")
            return self.get(request, *args, **kwargs)


@method_decorator(csrf_exempt, name="dispatch")
class ComponenteCreateView(PermissaoAdminMixin, CreateView):
    model = ComponenteCardapio
    form_class = ComponenteCardapioForm

    def form_valid(self, form):
        comp = form.save()
        if self.request.headers.get("x-requested-with") == "XMLHttpRequest" or self.request.content_type == "application/json":
            return JsonResponse({
                "sucesso": True,
                "id": comp.pk,
                "nome": comp.nome,
                "tipo": comp.tipo,
                "kcal": str(comp.valor_energetico_kcal),
            })
        messages.success(self.request, f"Componente '{comp.nome}' adicionado ao histórico com sucesso!")
        return redirect("core:admin_cardapios")

    def form_invalid(self, form):
        if self.request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"sucesso": False, "erros": form.errors}, status=400)
        messages.error(self.request, "Erro ao adicionar componente.")
        return redirect("core:admin_cardapios")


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
            qs = qs.filter(matricula__icontains=q) | qs.filter(nome_completo__icontains=q)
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
        data_inicio = self.request.GET.get("data_inicio", "").strip()
        data_fim = self.request.GET.get("data_fim", "").strip()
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
        data_inicio = request.GET.get("data_inicio", "").strip()
        data_fim = request.GET.get("data_fim", "").strip()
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

        response = StreamingHttpResponse(
            AnalyticsService.gerar_csv_super_log(qs),
            content_type="text/csv; charset=utf-8",
        )
        timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")
        response["Content-Disposition"] = f'attachment; filename="super_log_bandex_{timestamp}.csv"'
        return response


# ==============================================================================
# GESTÃO DE FUNCIONÁRIOS (ADMINISTRAÇÃO)
# ==============================================================================

class FuncionarioListView(PermissaoAdminMixin, ListView):
    model = PerfilFuncionario
    template_name = "administracao/funcionarios_list.html"
    context_object_name = "funcionarios"

    def get_queryset(self):
        return PerfilFuncionario.objects.select_related("user").order_by("nome_completo")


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
