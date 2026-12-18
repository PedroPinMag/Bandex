from datetime import timedelta
from django.core.cache import cache
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from core.models import CardapioRefeicao, ConfiguracaoOperacional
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
        .values("cafe_aberto", "almoco_aberto", "jantar_aberto", "bloqueio_emergencia")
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

    if anterior is None:
        return

    turnos_fechados_agora = [
        turno
        for campo, turno in _CAMPOS_TURNO
        if anterior.get(campo) is True and getattr(instance, campo) is False
    ]
    if anterior.get("bloqueio_emergencia") is False and getattr(instance, "bloqueio_emergencia") is True:
        for campo, turno in _CAMPOS_TURNO:
            if anterior.get(campo) is True and turno not in turnos_fechados_agora:
                turnos_fechados_agora.append(turno)

    for turno in turnos_fechados_agora:
        ConsumoAnalyticsService.consolidar_turno(hoje, turno)


@receiver(post_save, sender=CardapioRefeicao)
@receiver(post_delete, sender=CardapioRefeicao)
def invalidar_cache_cardapio_publico(sender, instance, **kwargs):
    if instance and instance.data_refeicao:
        segunda = instance.data_refeicao - timedelta(days=instance.data_refeicao.weekday())
        cache.delete(f"bandex:publico:cardapio:{segunda.isoformat()}")
