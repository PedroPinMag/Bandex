from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from core.models import ConfiguracaoOperacional
from core.constants import TipoRefeicao
from core.services.consumo_analytics_service import ConsumoAnalyticsService


@receiver(post_save, sender=ConfiguracaoOperacional)
def consolidar_turnos_ao_fechar_operacao(sender, instance, **kwargs):
    """
    Sinal automático que consolida as métricas do turno no Data Mart
    quando a configuração operacional é atualizada (ex: fechamento de turno).
    """
    hoje = timezone.localtime(timezone.now()).date()

    if not instance.cafe_aberto:
        ConsumoAnalyticsService.consolidar_turno(hoje, TipoRefeicao.CAFE)
    if not instance.almoco_aberto:
        ConsumoAnalyticsService.consolidar_turno(hoje, TipoRefeicao.ALMOCO)
    if not instance.jantar_aberto:
        ConsumoAnalyticsService.consolidar_turno(hoje, TipoRefeicao.JANTAR)
