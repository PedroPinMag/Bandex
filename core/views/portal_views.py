from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView
from core.models import ConfiguracaoOperacional, PontoDeEntrada
from core.permissions import (
    funcionario_pode_catraca,
    funcionario_pode_central,
    funcionario_pode_admin,
)


class HomePortalView(LoginRequiredMixin, TemplateView):
    template_name = "portal.html"
    login_url = "core:login"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        user = self.request.user

        context["turno_ativo"] = config.get_refeicao_ativa()
        context["config"] = config
        context["pontos_entrada"] = PontoDeEntrada.objects.filter(ativo=True)

        # Permissões do funcionário
        context["pode_catraca"] = funcionario_pode_catraca(user)
        context["pode_central"] = funcionario_pode_central(user)
        context["pode_admin"] = funcionario_pode_admin(user)

        return context
