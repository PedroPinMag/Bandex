import json
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import TemplateView, ListView

from core.models import PontoDeEntrada, ConfiguracaoOperacional, CardapioRefeicao
from core.permissions import PermissaoCatracaMixin
from core.services.gate_service import GateAccessService
from django.utils import timezone


class SelecionarPontoEntradaView(PermissaoCatracaMixin, ListView):
    model = PontoDeEntrada
    template_name = "portaria/seletor_ponto.html"
    context_object_name = "pontos"

    def get_queryset(self):
        return PontoDeEntrada.objects.filter(ativo=True)


class OperadorCatracaView(PermissaoCatracaMixin, TemplateView):
    template_name = "portaria/operador.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        codigo_ponto = kwargs.get("codigo_ponto")
        ponto = get_object_or_404(PontoDeEntrada, codigo=codigo_ponto, ativo=True)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)

        context["ponto"] = ponto
        context["turno_ativo"] = config.get_refeicao_ativa()
        context["config"] = config
        return context


class MonitorEstudanteView(TemplateView):
    template_name = "portaria/monitor_estudante.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        codigo_ponto = kwargs.get("codigo_ponto")
        ponto = get_object_or_404(PontoDeEntrada, codigo=codigo_ponto, ativo=True)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        hoje = timezone.localtime(timezone.now()).date()

        refeicao_ativa = config.get_refeicao_ativa()
        cardapio = None
        if refeicao_ativa:
            cardapio = CardapioRefeicao.objects.filter(data_refeicao=hoje, tipo_refeicao=refeicao_ativa).first()

        context["ponto"] = ponto
        context["turno_ativo"] = refeicao_ativa
        context["cardapio"] = cardapio
        context["config"] = config
        return context


@method_decorator(csrf_exempt, name="dispatch")
class ValidarEntradaAPIView(View):
    def post(self, request, *args, **kwargs):
        try:
            if request.content_type == "application/json":
                data = json.loads(request.body.decode("utf-8"))
            else:
                data = request.POST

            matricula = str(data.get("matricula", "")).strip()
            ponto_codigo = data.get("ponto_codigo") or data.get("ponto_id")
            autorizado_operador = bool(data.get("autorizado_operador", False))

            if not ponto_codigo:
                return JsonResponse({"error": "Ponto de entrada não especificado."}, status=400)

            operador = request.user if request.user.is_authenticated else None
            resultado = GateAccessService.processar_leitura_catraca(
                matricula_raw=matricula,
                ponto_identificador=ponto_codigo,
                operador=operador,
                autorizado_operador=autorizado_operador,
            )
            return JsonResponse(resultado, status=200)

        except Exception as e:
            return JsonResponse({"error": f"Erro interno ao validar acesso: {str(e)}"}, status=500)


class EstadoPontoAPIView(View):
    def get(self, request, codigo_ponto, *args, **kwargs):
        ponto = get_object_or_404(PontoDeEntrada, codigo=codigo_ponto)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)

        return JsonResponse({
            "ponto": {
                "codigo": ponto.codigo,
                "nome": ponto.nome,
                "ativo": ponto.ativo,
                "ultimo_evento_id": ponto.ultimo_evento_id,
                "ultimo_evento_payload": ponto.ultimo_evento_payload,
                "ultimo_evento_em": ponto.ultimo_evento_em.isoformat() if ponto.ultimo_evento_em else None,
            },
            "turno_ativo": config.get_refeicao_ativa(),
            "bloqueio_emergencia": config.bloqueio_emergencia,
        })
