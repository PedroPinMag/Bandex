import csv
import io
import json
import logging
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db.models import Case, Count, IntegerField, Q, Sum, Value, When
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import ListView, CreateView, UpdateView, DetailView

from core.constants import TipoTransacao
from core.forms import EstudanteForm
from core.models import Estudante, TransacaoFinanceira
from core.permissions import PermissaoAdminMixin, PermissaoCentralMixin, funcionario_pode_admin
from core.services.credit_service import CreditService

logger = logging.getLogger(__name__)


class CentralCreditosHubView(PermissaoCentralMixin, ListView):
    model = Estudante
    template_name = "central/index.html"
    context_object_name = "estudantes"
    paginate_by = 25

    def get_queryset(self):
        query = self.request.GET.get("q", "").strip()
        qs = Estudante.objects.all()
        if query:
            qs = qs.filter(Q(matricula__icontains=query) | Q(nome_completo__icontains=query))
        return qs.order_by("-atualizado_em")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["estudantes_iniciais_data"] = [
            _serializar_estudante(est) for est in context.get("estudantes", [])
        ]
        context["ultimas_recargas"] = TransacaoFinanceira.objects.filter(
            tipo="RECARGA"
        ).select_related("estudante").order_by("-criado_em")[:10]
        return context


class _EstudanteFotoMixin:
    def _salvar_estudante_com_foto(self, form):
        estudante = form.save(commit=False)
        foto_b64 = form.cleaned_data.get("foto_base64")
        if foto_b64:
            arquivo_foto = CreditService.processar_foto_base64(foto_b64, estudante.matricula)
            if arquivo_foto:
                estudante.foto = arquivo_foto
        estudante.save()
        return estudante


class EstudanteCreateView(PermissaoCentralMixin, _EstudanteFotoMixin, CreateView):
    model = Estudante
    form_class = EstudanteForm
    template_name = "central/form_estudante.html"
    success_url = reverse_lazy("core:central_hub")

    def form_valid(self, form):
        estudante = self._salvar_estudante_com_foto(form)
        messages.success(self.request, f"Estudante {estudante.nome_completo} ({estudante.matricula}) cadastrado com sucesso!")
        return redirect("core:cartao_qr", pk=estudante.pk)


class EstudanteUpdateView(PermissaoCentralMixin, _EstudanteFotoMixin, UpdateView):
    model = Estudante
    form_class = EstudanteForm
    template_name = "central/form_estudante.html"
    success_url = reverse_lazy("core:central_hub")

    def form_valid(self, form):
        estudante = self._salvar_estudante_com_foto(form)
        messages.success(self.request, f"Cadastro de {estudante.nome_completo} atualizado com sucesso!")
        return redirect("core:central_hub")


class CartaoQRCodeView(PermissaoCentralMixin, DetailView):
    model = Estudante
    template_name = "central/cartao_qr.html"
    context_object_name = "estudante"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        estudante = self.object
        context["qr_base64"] = CreditService.gerar_qrcode_cartao_base64(estudante.matricula)
        context["data_emissao"] = timezone.localtime(timezone.now()).strftime("%d/%m/%Y às %H:%M")
        return context


class AdicionarSaldoAPIView(PermissaoCentralMixin, View):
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
        valor = data.get("valor")
        codigo_documento = str(data.get("codigo_documento", "")).strip()

        if not matricula:
            return JsonResponse({"error": "A matrícula é obrigatória."}, status=400)
        if valor is None or str(valor).strip() == "":
            return JsonResponse({"error": "O valor da recarga é obrigatório."}, status=400)
        if not codigo_documento:
            return JsonResponse({"error": "O código do documento comprobatório é estritamente obrigatório."}, status=400)

        try:
            valor_dec = Decimal(str(valor).replace(",", "."))
        except InvalidOperation:
            return JsonResponse({"error": "Valor da recarga inválido."}, status=400)

        if not valor_dec.is_finite():
            return JsonResponse({"error": "Valor da recarga inválido."}, status=400)

        try:
            estudante, transacao = CreditService.adicionar_saldo(
                matricula=matricula,
                valor=valor_dec,
                codigo_documento=codigo_documento,
                operador=request.user,
            )

            return JsonResponse({
                "sucesso": True,
                "mensagem": f"Recarga de R$ {transacao.valor:.2f} confirmada com sucesso!",
                "matricula": estudante.matricula,
                "nome_completo": estudante.nome_completo,
                "saldo_anterior": str(transacao.saldo_anterior),
                "saldo_atual": str(transacao.saldo_posterior),
                "codigo_documento": transacao.codigo_documento,
                "transacao_id": transacao.pk,
                "horario": timezone.localtime(transacao.criado_em).strftime("%d/%m/%Y %H:%M:%S"),
            })

        except ValidationError as e:
            return JsonResponse({"error": str(e.message if hasattr(e, "message") else e)}, status=400)
        except Exception:
            logger.exception("Erro interno ao processar recarga de saldo.")
            return JsonResponse({"error": "Erro interno ao processar recarga."}, status=500)


def _serializar_estudante(estudante: Estudante) -> dict:
    return {
        "id": estudante.pk,
        "matricula": estudante.matricula,
        "nome_completo": estudante.nome_completo,
        "pronome": estudante.pronome,
        "categoria": estudante.categoria,
        "categoria_display": estudante.get_categoria_display(),
        "status_elegibilidade": estudante.status_elegibilidade,
        "status_elegibilidade_display": estudante.get_status_elegibilidade_display(),
        "motivo_inelegibilidade": estudante.motivo_inelegibilidade,
        "saldo": str(estudante.saldo),
        "is_isento": estudante.is_isento,
        "is_elegivel": estudante.is_elegivel,
        "permite_dois_almocos_por_janta": estudante.permite_dois_almocos_por_janta,
        "permite_duas_jantas_por_almoco": estudante.permite_duas_jantas_por_almoco,
        "foto_url": estudante.foto.url if estudante.foto else None,
        "criado_em": timezone.localtime(estudante.criado_em).strftime("%d/%m/%Y %H:%M"),
        "atualizado_em": timezone.localtime(estudante.atualizado_em).strftime("%d/%m/%Y %H:%M"),
        "cartao_qr_url": reverse("core:cartao_qr", kwargs={"pk": estudante.pk}),
        "editar_url": reverse("core:estudante_update", kwargs={"pk": estudante.pk}),
    }


class ConsultarEstudanteAPIView(PermissaoCentralMixin, View):
    def get(self, request, matricula, *args, **kwargs):
        estudante = Estudante.objects.filter(matricula=str(matricula).strip()).first()
        if not estudante:
            return JsonResponse({"encontrado": False, "mensagem": f"Matrícula '{matricula}' não encontrada."}, status=404)

        return JsonResponse({"encontrado": True, **_serializar_estudante(estudante)})


class BuscarEstudantesAPIView(PermissaoCentralMixin, View):
    def get(self, request, *args, **kwargs):
        query = request.GET.get("q", "").strip()
        qs = Estudante.objects.all()

        if query:
            qs = qs.filter(Q(matricula__icontains=query) | Q(nome_completo__icontains=query)).annotate(
                relevancia=Case(
                    When(matricula=query, then=Value(0)),
                    When(matricula__startswith=query, then=Value(1)),
                    When(nome_completo__istartswith=query, then=Value(2)),
                    default=Value(3),
                    output_field=IntegerField(),
                )
            ).order_by("relevancia", "matricula", "nome_completo")
        else:
            qs = qs.order_by("-atualizado_em")

        total = qs.count()
        estudantes = [_serializar_estudante(est) for est in qs[:25]]

        return JsonResponse({
            "query": query,
            "total": total,
            "unico": total == 1,
            "estudantes": estudantes,
        })


class ExtratoEstudanteAPIView(PermissaoCentralMixin, View):
    def get(self, request, pk, *args, **kwargs):
        estudante = get_object_or_404(Estudante, pk=pk)
        qs = TransacaoFinanceira.objects.filter(estudante=estudante).select_related("operador").prefetch_related("estornos")
        agg = qs.aggregate(
            total_recarregado=Sum("valor", filter=Q(tipo=TipoTransacao.RECARGA)),
            total_debitado=Sum("valor", filter=Q(tipo=TipoTransacao.DEBITO_REFEICAO)),
            total_estornado=Sum("valor", filter=Q(tipo=TipoTransacao.AJUSTE_ESTORNO)),
        )
        pode_estornar = funcionario_pode_admin(request.user)
        transacoes = []
        for t in qs.order_by("-criado_em")[:30]:
            transacoes.append({
                "id": t.pk,
                "tipo": t.tipo,
                "tipo_display": t.get_tipo_display(),
                "valor": f"{t.valor:.2f}",
                "saldo_anterior": f"{t.saldo_anterior:.2f}",
                "saldo_posterior": f"{t.saldo_posterior:.2f}",
                "direcao": "CREDITO" if t.saldo_posterior >= t.saldo_anterior else "DEBITO",
                "codigo_documento": t.codigo_documento,
                "motivo": t.motivo,
                "operador": t.operador.username if t.operador else "Sistema",
                "criado_em": timezone.localtime(t.criado_em).strftime("%d/%m/%Y %H:%M"),
                "ja_estornado": t.estornos.exists(),
                "pode_estornar": pode_estornar and t.tipo != TipoTransacao.AJUSTE_ESTORNO and not t.estornos.exists(),
            })

        return JsonResponse({
            "estudante": _serializar_estudante(estudante),
            "totais": {
                "total_recarregado": f"{(agg['total_recarregado'] or Decimal('0.00')):.2f}",
                "total_debitado": f"{(agg['total_debitado'] or Decimal('0.00')):.2f}",
                "total_estornado": f"{(agg['total_estornado'] or Decimal('0.00')):.2f}",
            },
            "transacoes": transacoes,
        })


class EstornarTransacaoAPIView(PermissaoAdminMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            data = json.loads(request.body.decode("utf-8")) if request.body else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({"error": "Payload JSON inválido."}, status=400)

        transacao_id = data.get("transacao_id")
        motivo = str(data.get("motivo", "")).strip()
        if not transacao_id:
            return JsonResponse({"error": "ID da transação é obrigatório."}, status=400)

        try:
            estudante, estorno = CreditService.estornar_transacao(
                transacao_id=int(transacao_id),
                operador=request.user,
                motivo=motivo,
            )
            return JsonResponse({
                "sucesso": True,
                "mensagem": f"Estorno de R$ {estorno.valor:.2f} registrado com sucesso!",
                "saldo_atual": f"{estudante.saldo:.2f}",
                "estorno_id": estorno.pk,
            })
        except ValidationError as e:
            return JsonResponse({"error": str(e.message if hasattr(e, "message") else e)}, status=400)
        except (ValueError, TypeError):
            return JsonResponse({"error": "Parâmetros inválidos para estorno."}, status=400)
        except Exception:
            logger.exception("Erro interno ao estornar transação financeira.")
            return JsonResponse({"error": "Erro interno ao processar estorno."}, status=500)


def _obter_dados_fechamento(data_str: str):
    hoje = timezone.localtime(timezone.now()).date()
    try:
        data_alvo = datetime.strptime(data_str.strip(), "%Y-%m-%d").date() if data_str else hoje
    except ValueError:
        data_alvo = hoje

    tz_atual = timezone.get_current_timezone()
    inicio_dia = timezone.make_aware(datetime.combine(data_alvo, time.min), tz_atual)
    fim_dia = inicio_dia + timedelta(days=1)

    qs = (
        TransacaoFinanceira.objects.filter(
            criado_em__gte=inicio_dia,
            criado_em__lt=fim_dia,
            tipo__in=[TipoTransacao.RECARGA, TipoTransacao.AJUSTE_ESTORNO],
        )
        .select_related("estudante", "operador")
        .order_by("-criado_em")
    )
    por_operador = list(
        qs.values("operador__username")
        .annotate(
            qtd_recargas=Count("id", filter=Q(tipo=TipoTransacao.RECARGA)),
            total_recargas=Sum("valor", filter=Q(tipo=TipoTransacao.RECARGA)),
            qtd_estornos=Count("id", filter=Q(tipo=TipoTransacao.AJUSTE_ESTORNO)),
            total_estornos=Sum("valor", filter=Q(tipo=TipoTransacao.AJUSTE_ESTORNO)),
        )
        .order_by("operador__username")
    )
    return data_alvo, qs, por_operador


class FechamentoCaixaView(PermissaoCentralMixin, View):
    def get(self, request, *args, **kwargs):
        data_alvo, qs, por_operador = _obter_dados_fechamento(request.GET.get("data", ""))
        total_recargas = sum((r["total_recargas"] or Decimal("0.00") for r in por_operador), Decimal("0.00"))
        total_estornos = sum((r["total_estornos"] or Decimal("0.00") for r in por_operador), Decimal("0.00"))
        return render(request, "central/fechamento_caixa.html", {
            "data_alvo": data_alvo,
            "data_str": data_alvo.isoformat(),
            "por_operador": por_operador,
            "transacoes": qs[:100],
            "total_recargas": total_recargas,
            "total_estornos": total_estornos,
        })


class FechamentoCaixaCSVView(PermissaoCentralMixin, View):
    def get(self, request, *args, **kwargs):
        data_alvo, qs, _ = _obter_dados_fechamento(request.GET.get("data", ""))

        def _safe_csv(val) -> str:
            text = "" if val is None else str(val)
            stripped = text.lstrip(" \t\r\n")
            if (stripped and stripped[0] in ("=", "+", "-", "@", "|")) or (text and text[0] in ("\t", "\r", "\n")):
                return f"'{text}"
            return text

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["ID", "DATA_HORA", "OPERADOR", "TIPO", "MATRICULA", "ESTUDANTE", "VALOR_RS", "DOCUMENTO", "MOTIVO"])
        for t in qs:
            writer.writerow([
                t.pk,
                timezone.localtime(t.criado_em).strftime("%Y-%m-%d %H:%M:%S"),
                _safe_csv(t.operador.username if t.operador else "Sistema"),
                _safe_csv(t.tipo),
                f"'{t.estudante.matricula}'",
                _safe_csv(t.estudante.nome_completo),
                f"{t.valor:.2f}",
                _safe_csv(t.codigo_documento),
                _safe_csv(t.motivo),
            ])

        resp = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="fechamento_caixa_{data_alvo.isoformat()}.csv"'
        return resp


class EstudanteImportarView(PermissaoCentralMixin, View):
    template_name = "central/importar_estudantes.html"

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, {"preview": None})

    def post(self, request, *args, **kwargs):
        from core.services.student_batch_service import StudentBatchService

        token = request.POST.get("confirmar_token", "").strip()
        if token:
            chave = f"bandex:import:{request.user.pk}:{token}"
            linhas = cache.get(chave)
            if not linhas:
                messages.error(request, "Sessão de importação expirada. Envie a planilha novamente.")
                return redirect("core:central_estudantes_importar")
            try:
                res = StudentBatchService.aplicar_importacao(linhas, operador=request.user)
                cache.delete(chave)
                messages.success(
                    request,
                    f"Importação concluída: {res['criados']} novos estudantes e {res['atualizacoes']} atualizados.",
                )
                return redirect("core:central_hub")
            except ValidationError as e:
                messages.error(request, str(e.message if hasattr(e, "message") else e))
                return redirect("core:central_estudantes_importar")

        arquivo = request.FILES.get("arquivo")
        try:
            preview = StudentBatchService.validar_planilha(arquivo)
            token_novo = uuid.uuid4().hex
            if preview["linhas_validas"] and not preview["erros_por_linha"]:
                cache.set(f"bandex:import:{request.user.pk}:{token_novo}", preview["linhas_validas"], 900)
            return render(request, self.template_name, {"preview": preview, "token": token_novo})
        except ValidationError as e:
            messages.error(request, str(e.message if hasattr(e, "message") else e))
            return redirect("core:central_estudantes_importar")


class EstudanteModeloCSVView(PermissaoCentralMixin, View):
    def get(self, request, *args, **kwargs):
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(["matricula", "nome_completo", "categoria", "status_elegibilidade", "pronome", "motivo_inelegibilidade"])
        writer.writerow(["00000000123", "Maria Silva", "GERAL", "ATIVO", "Ela/Dela", ""])
        writer.writerow(["2026000456", "João Santos", "BOLSISTA", "ATIVO", "Ele/Dele", ""])
        resp = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="modelo_importacao_estudantes.csv"'
        return resp


class EstudanteExportarCSVView(PermissaoCentralMixin, View):
    def get(self, request, *args, **kwargs):
        query = request.GET.get("q", "").strip()
        qs = Estudante.objects.all().order_by("nome_completo")
        if query:
            qs = qs.filter(Q(matricula__icontains=query) | Q(nome_completo__icontains=query))

        def _safe_csv(val) -> str:
            text = "" if val is None else str(val)
            stripped = text.lstrip(" \t\r\n")
            if (stripped and stripped[0] in ("=", "+", "-", "@", "|")) or (text and text[0] in ("\t", "\r", "\n")):
                return f"'{text}"
            return text

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["MATRICULA", "NOME_COMPLETO", "CATEGORIA", "STATUS_ELEGIBILIDADE", "SALDO_RS"])
        for est in qs.iterator(chunk_size=1000):
            writer.writerow([
                f"'{est.matricula}'",
                _safe_csv(est.nome_completo),
                _safe_csv(est.categoria),
                _safe_csv(est.status_elegibilidade),
                f"{est.saldo:.2f}",
            ])
        resp = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="estudantes_bandex.csv"'
        return resp
