from django.views.generic import TemplateView
from core.models import ConfiguracaoOperacional, PontoDeEntrada


class HomePortalView(TemplateView):
    template_name = "portal.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        context["turno_ativo"] = config.get_refeicao_ativa()
        context["config"] = config
        context["pontos_entrada"] = PontoDeEntrada.objects.filter(ativo=True)
        return context
