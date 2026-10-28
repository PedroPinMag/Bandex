import json
from decimal import Decimal
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import ListView, CreateView, UpdateView, DetailView

from core.forms import EstudanteForm
from core.models import Estudante, TransacaoFinanceira
from core.permissions import PermissaoCentralMixin, funcionario_pode_central
from core.services.credit_service import CreditService


class CentralCreditosHubView(PermissaoCentralMixin, ListView):
    model = Estudante
    template_name = "central/index.html"
    context_object_name = "estudantes"
    paginate_by = 25

    def get_queryset(self):
        query = self.request.GET.get("q", "").strip()
        if query:
            return Estudante.objects.filter(matricula=query) | Estudante.objects.filter(nome_completo__icontains=query)
        return Estudante.objects.all().order_by("-atualizado_em")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["ultimas_recargas"] = TransacaoFinanceira.objects.filter(
            tipo="RECARGA"
        ).select_related("estudante").order_by("-criado_em")[:10]
        return context


class EstudanteCreateView(PermissaoCentralMixin, CreateView):
    model = Estudante
    form_class = EstudanteForm
    template_name = "central/form_estudante.html"
    success_url = reverse_lazy("core:central_hub")

    def form_valid(self, form):
        estudante = form.save(commit=False)
        foto_b64 = form.cleaned_data.get("foto_base64")
        if foto_b64:
            arquivo_foto = CreditService.processar_foto_base64(foto_b64, estudante.matricula)
            if arquivo_foto:
                estudante.foto = arquivo_foto
        estudante.save()
        messages.success(self.request, f"Estudante {estudante.nome_completo} ({estudante.matricula}) cadastrado com sucesso!")
        return redirect("core:cartao_qr", pk=estudante.pk)


class EstudanteUpdateView(PermissaoCentralMixin, UpdateView):
    model = Estudante
    form_class = EstudanteForm
    template_name = "central/form_estudante.html"
    success_url = reverse_lazy("core:central_hub")

    def form_valid(self, form):
        estudante = form.save(commit=False)
        foto_b64 = form.cleaned_data.get("foto_base64")
        if foto_b64:
            arquivo_foto = CreditService.processar_foto_base64(foto_b64, estudante.matricula)
            if arquivo_foto:
                estudante.foto = arquivo_foto
        estudante.save()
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


@method_decorator(csrf_exempt, name="dispatch")
class AdicionarSaldoAPIView(View):
    def post(self, request, *args, **kwargs):
        if not funcionario_pode_central(request.user):
            return JsonResponse({"error": "Acesso não autorizado para operadores sem permissão da Central."}, status=403)

        try:
            if request.content_type == "application/json":
                data = json.loads(request.body.decode("utf-8"))
            else:
                data = request.POST

            matricula = str(data.get("matricula", "")).strip()
            valor = data.get("valor")
            codigo_documento = str(data.get("codigo_documento", "")).strip()

            if not matricula:
                return JsonResponse({"error": "A matrícula é obrigatória."}, status=400)
            if not valor:
                return JsonResponse({"error": "O valor da recarga é obrigatório."}, status=400)
            if not codigo_documento:
                return JsonResponse({"error": "O código do documento comprobatório é estritamente obrigatório."}, status=400)

            operador = request.user if request.user.is_authenticated else None
            estudante, transacao = CreditService.adicionar_saldo(
                matricula=matricula,
                valor=Decimal(str(valor)),
                codigo_documento=codigo_documento,
                operador=operador,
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
                "horario": transacao.criado_em.strftime("%d/%m/%Y %H:%M:%S"),
            })

        except ValidationError as e:
            return JsonResponse({"error": str(e.message if hasattr(e, 'message') else e)}, status=400)
        except Exception as e:
            return JsonResponse({"error": f"Erro interno ao processar recarga: {str(e)}"}, status=500)


class ConsultarEstudanteAPIView(View):
    def get(self, request, matricula, *args, **kwargs):
        if not (funcionario_pode_central(request.user) or request.user.is_authenticated):
            return JsonResponse({"error": "Acesso restrito."}, status=403)

        estudante = Estudante.objects.filter(matricula=str(matricula).strip()).first()
        if not estudante:
            return JsonResponse({"encontrado": False, "mensagem": f"Matrícula '{matricula}' não encontrada."}, status=404)

        return JsonResponse({
            "encontrado": True,
            "id": estudante.pk,
            "matricula": estudante.matricula,
            "nome_completo": estudante.nome_completo,
            "pronome": estudante.pronome,
            "categoria": estudante.categoria,
            "categoria_display": estudante.get_categoria_display(),
            "status_elegibilidade": estudante.status_elegibilidade,
            "status_elegibilidade_display": estudante.get_status_elegibilidade_display(),
            "saldo": str(estudante.saldo),
            "is_isento": estudante.is_isento,
            "is_elegivel": estudante.is_elegivel,
            "permite_dois_almocos_por_janta": estudante.permite_dois_almocos_por_janta,
            "permite_duas_jantas_por_almoco": estudante.permite_duas_jantas_por_almoco,
            "foto_url": estudante.foto.url if estudante.foto else None,
        })
