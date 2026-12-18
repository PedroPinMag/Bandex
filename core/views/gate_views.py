import hashlib
import json
import logging
from datetime import timedelta
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView, ListView

from core.models import PontoDeEntrada, ConfiguracaoOperacional, CardapioRefeicao, LogAcessoBandejao
from core.permissions import PermissaoCatracaMixin, funcionario_pode_catraca
from core.services.gate_service import GateAccessService

logger = logging.getLogger(__name__)


def _parse_bool(value, default=False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "sim", "on")
    return bool(value)


def _sanitizar_payload_visor(payload, ultimo_evento_em=None):
    """Retorna apenas os campos mínimos necessários ao visor público do estudante, respeitando TTL."""
    if not isinstance(payload, dict):
        return None
    if ultimo_evento_em is not None:
        if (timezone.now() - ultimo_evento_em) > timedelta(seconds=20):
            return None
    estudante = payload.get("estudante")
    financeiro = payload.get("financeiro")
    return {
        "acesso_liberado": bool(payload.get("acesso_liberado")),
        "requer_confirmacao_operador": bool(payload.get("requer_confirmacao_operador")),
        "foi_refeicao_troca": bool(payload.get("foi_refeicao_troca")),
        "mensagem": payload.get("mensagem_visor") or payload.get("mensagem", ""),
        "estudante": (
            {
                "nome_completo": estudante.get("nome_completo"),
                "foto_url": estudante.get("foto_url"),
            }
            if isinstance(estudante, dict)
            else None
        ),
        "financeiro": (
            {
                "isento": bool(financeiro.get("isento")),
                "saldo_atual": financeiro.get("saldo_atual"),
            }
            if isinstance(financeiro, dict)
            else None
        ),
    }


def _obter_contadores_ponto(ponto: PontoDeEntrada) -> dict:
    hoje = timezone.localtime(timezone.now()).date()
    agg = LogAcessoBandejao.objects.filter(ponto_entrada=ponto, data_referencia=hoje).aggregate(
        liberadas=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True)),
        bloqueadas=Count("id", filter=Q(acesso_liberado=False)),
        trocas=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True, foi_refeicao_troca=True)),
    )
    return {
        "liberadas": agg["liberadas"] or 0,
        "bloqueadas": agg["bloqueadas"] or 0,
        "trocas": agg["trocas"] or 0,
    }


def _obter_historico_ponto(ponto: PontoDeEntrada, limite: int = 15) -> list[dict]:
    hoje = timezone.localtime(timezone.now()).date()
    logs = (
        LogAcessoBandejao.objects.filter(ponto_entrada=ponto, data_referencia=hoje)
        .select_related("estorno")
        .order_by("-data_hora")[:limite]
    )
    return [
        {
            "id": log.pk,
            "hora": timezone.localtime(log.data_hora).strftime("%H:%M:%S"),
            "matricula": log.matricula_lida,
            "nome": log.nome_estudante_snapshot or f"Matrícula {log.matricula_lida}",
            "liberado": log.acesso_liberado,
            "codigo": log.codigo_decisao,
            "mensagem": log.mensagem_decisao,
            "estornado": hasattr(log, "estorno") and log.estorno is not None,
        }
        for log in logs
    ]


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
        context["contadores_hoje"] = _obter_contadores_ponto(ponto)
        context["historico_inicial"] = _obter_historico_ponto(ponto)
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


class ValidarEntradaAPIView(PermissaoCatracaMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            if request.content_type and "application/json" in request.content_type:
                data = json.loads(request.body.decode("utf-8"))
                if not isinstance(data, dict):
                    return JsonResponse({"error": "Corpo da requisição JSON deve ser um objeto."}, status=400)
            else:
                data = request.POST
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({"error": "Corpo da requisição JSON inválido."}, status=400)

        matricula = str(data.get("matricula", "")).strip()
        ponto_codigo = data.get("ponto_codigo") or data.get("ponto_id")
        autorizado_operador = _parse_bool(data.get("autorizado_operador"), False)

        if not ponto_codigo:
            return JsonResponse({"error": "Ponto de entrada não especificado."}, status=400)

        try:
            resultado = GateAccessService.processar_leitura_catraca(
                matricula_raw=matricula,
                ponto_identificador=ponto_codigo,
                operador=request.user,
                autorizado_operador=autorizado_operador,
                respeitar_debounce=True,
            )
            return JsonResponse(resultado, status=200)
        except PontoDeEntrada.DoesNotExist:
            return JsonResponse({"error": "Ponto de entrada não encontrado ou inativo."}, status=404)
        except Exception:
            logger.exception("Erro interno ao validar entrada na catraca.")
            return JsonResponse({"error": "Erro interno ao validar acesso."}, status=500)


class EstadoPontoAPIView(View):
    def get(self, request, codigo_ponto, *args, **kwargs):
        ponto = get_object_or_404(PontoDeEntrada, codigo=codigo_ponto, ativo=True)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        turno_ativo = config.get_refeicao_ativa()
        is_operador = funcionario_pode_catraca(request.user)

        etag_src = f"{ponto.ultimo_evento_id}:{turno_ativo}:{int(config.bloqueio_emergencia)}:{int(is_operador)}"
        etag = f'"{hashlib.sha256(etag_src.encode()).hexdigest()[:16]}"'
        if request.headers.get("If-None-Match") == etag:
            resp_304 = HttpResponse(status=304)
            resp_304["ETag"] = etag
            return resp_304

        if is_operador:
            payload = ponto.ultimo_evento_payload
        else:
            payload = _sanitizar_payload_visor(ponto.ultimo_evento_payload, ponto.ultimo_evento_em)

        body = {
            "ponto": {
                "codigo": ponto.codigo,
                "nome": ponto.nome,
                "ativo": ponto.ativo,
                "ultimo_evento_id": ponto.ultimo_evento_id,
                "ultimo_evento_payload": payload,
                "ultimo_evento_em": ponto.ultimo_evento_em.isoformat() if ponto.ultimo_evento_em else None,
            },
            "turno_ativo": turno_ativo,
            "bloqueio_emergencia": config.bloqueio_emergencia,
        }
        if is_operador:
            body["contadores_hoje"] = _obter_contadores_ponto(ponto)

        resp = JsonResponse(body)
        resp["ETag"] = etag
        return resp


class HistoricoPontoAPIView(PermissaoCatracaMixin, View):
    def get(self, request, codigo_ponto, *args, **kwargs):
        ponto = get_object_or_404(PontoDeEntrada, codigo=codigo_ponto, ativo=True)
        return JsonResponse({
            "contadores_hoje": _obter_contadores_ponto(ponto),
            "historico": _obter_historico_ponto(ponto),
        })


class EstornarAcessoAPIView(PermissaoCatracaMixin, View):
    def post(self, request, log_id, *args, **kwargs):
        try:
            data = json.loads(request.body.decode("utf-8")) if request.body else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = {}
        motivo = str(data.get("motivo") or "Estorno operacional na portaria").strip()
        try:
            estorno = GateAccessService.estornar_acesso(
                log_id=log_id,
                operador=request.user,
                motivo=motivo,
            )
            return JsonResponse({
                "sucesso": True,
                "estorno_id": estorno.pk,
                "log_id": estorno.log_acesso_id,
                "mensagem": "Acesso estornado com sucesso.",
            })
        except ValidationError as e:
            return JsonResponse({"error": str(e.message if hasattr(e, "message") else e)}, status=400)
        except Exception:
            logger.exception("Erro interno ao estornar acesso na portaria.")
            return JsonResponse({"error": "Erro interno ao estornar acesso."}, status=500)
