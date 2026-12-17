import json
import logging
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import ListView, CreateView, UpdateView, DetailView

from core.forms import EstudanteForm
from core.models import Estudante, TransacaoFinanceira
from core.permissions import PermissaoCentralMixin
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
