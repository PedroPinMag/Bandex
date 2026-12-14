from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from django.utils import timezone

from core.models import ConfiguracaoOperacional
from core.constants import TipoRefeicao
from core.services.consumo_analytics_service import ConsumoAnalyticsService

_CAMPOS_TURNO = (
    ("cafe_aberto", TipoRefeicao.CAFE),
    ("almoco_aberto", TipoRefeicao.ALMOCO),
    ("jantar_aberto", TipoRefeicao.JANTAR),
)


@receiver(pre_save, sender=ConfiguracaoOperacional)
def capturar_estado_anterior_turnos(sender, instance, **kwargs):
    if kwargs.get("raw") or not instance.pk:
        instance._estado_turnos_anterior = None
        return
    anterior = (
        ConfiguracaoOperacional.objects.filter(pk=instance.pk)
        .values("cafe_aberto", "almoco_aberto", "jantar_aberto")
        .first()
    )
    instance._estado_turnos_anterior = anterior


@receiver(post_save, sender=ConfiguracaoOperacional)
def consolidar_turnos_ao_fechar_operacao(sender, instance, **kwargs):
    """
    Sinal automático que consolida as métricas do turno no Data Mart
    quando a configuração operacional fecha um turno.
    """
    if kwargs.get("raw"):
        return

    hoje = timezone.localtime(timezone.now()).date()
    anterior = getattr(instance, "_estado_turnos_anterior", None)

    if anterior is not None:
        turnos_fechados_agora = [
            turno
            for campo, turno in _CAMPOS_TURNO
            if anterior.get(campo) is True and getattr(instance, campo) is False
        ]
        turnos_abertos_agora = [
            turno
            for campo, turno in _CAMPOS_TURNO
            if anterior.get(campo) is False and getattr(instance, campo) is True
        ]

        # Se algum turno fechou explicitamente, consolida apenas os que fecharam
        if turnos_fechados_agora:
            for turno in turnos_fechados_agora:
                ConsumoAnalyticsService.consolidar_turno(hoje, turno)
            return

        # Se algum turno acabou de abrir (sem nenhum fechar), não sobrescreve turnos futuros
        if turnos_abertos_agora:
            return

    # Fallback para salvamentos diretos sem transição de abertura (ex: fechamento explícito/rotinas)
    for campo, turno in _CAMPOS_TURNO:
        if not getattr(instance, campo):
            ConsumoAnalyticsService.consolidar_turno(hoje, turno)
