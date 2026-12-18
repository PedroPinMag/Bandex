from datetime import date, datetime, timedelta

from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from core.constants import PRECO_ALMOCO, PRECO_CAFE, PRECO_JANTAR, TipoRefeicao
from core.models import CardapioRefeicao, ConfiguracaoOperacional

DIAS_SEMANA_PT = (
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
)


def _obter_semana_referencia(semana_str: str, hoje: date) -> tuple[date, bool]:
    """
    Resolve a segunda-feira da semana solicitada, aplicando clamp estrito em ±30 dias
    de hoje para evitar scraping/enumeração arbitrária.
    """
    data_alvo = hoje
    ajustada = False

    if semana_str:
        try:
            data_alvo = datetime.strptime(semana_str.strip(), "%Y-%m-%d").date()
        except ValueError:
            data_alvo = hoje
            ajustada = True

    limite_inf = hoje - timedelta(days=30)
    limite_sup = hoje + timedelta(days=30)
    if data_alvo < limite_inf or data_alvo > limite_sup:
        data_alvo = hoje
        ajustada = True

    segunda = data_alvo - timedelta(days=data_alvo.weekday())
    return segunda, ajustada


def _serializar_cardapio_publico(cardapio: CardapioRefeicao) -> dict:
    bebidas = [b.nome for b in cardapio.bebidas.all()]
    if not bebidas and cardapio.bebida:
        bebidas = [cardapio.bebida.nome]

    sobremesas = [s.nome for s in cardapio.sobremesas.all()]
    if not sobremesas and cardapio.fruta:
        sobremesas = [cardapio.fruta.nome]

    componentes_detalhe = []
    for comp in (
        cardapio.proteina_principal,
        cardapio.proteina_secundaria,
        cardapio.opcao_vegana,
        cardapio.guarnicao,
        *cardapio.acompanhamentos.all(),
        *cardapio.saladas.all(),
        *cardapio.bebidas.all(),
        *cardapio.sobremesas.all(),
    ):
        if comp and comp.ingredientes:
            componentes_detalhe.append({
                "nome": comp.nome,
                "ingredientes": comp.ingredientes,
            })

    return {
        "tipo_refeicao": cardapio.tipo_refeicao,
        "tipo_refeicao_display": cardapio.get_tipo_refeicao_display(),
        "proteina_principal": cardapio.proteina_principal.nome if cardapio.proteina_principal else "",
        "proteina_secundaria": cardapio.proteina_secundaria.nome if cardapio.proteina_secundaria else "",
        "opcao_vegana": cardapio.opcao_vegana.nome if cardapio.opcao_vegana else "",
        "guarnicao": cardapio.guarnicao.nome if cardapio.guarnicao else "",
        "acompanhamentos": [a.nome for a in cardapio.acompanhamentos.all()],
        "saladas": [s.nome for s in cardapio.saladas.all()],
        "bebidas": bebidas,
        "sobremesas": sobremesas,
        "calorias_totais": float(cardapio.calorias_totais),
        "ingredientes_detalhe": componentes_detalhe,
    }


def _obter_payload_semana_cacheado(segunda: date) -> list[dict]:
    chave = f"bandex:publico:cardapio:{segunda.isoformat()}"
    cached = cache.get(chave)
    if cached is not None:
        return cached

    domingo = segunda + timedelta(days=6)
    cardapios = (
        CardapioRefeicao.objects.filter(data_refeicao__range=(segunda, domingo))
        .select_related(
            "proteina_principal",
            "proteina_secundaria",
            "opcao_vegana",
            "guarnicao",
            "bebida",
            "fruta",
        )
        .prefetch_related("acompanhamentos", "saladas", "bebidas", "sobremesas")
    )

    por_dia_turno = {(c.data_refeicao, c.tipo_refeicao): _serializar_cardapio_publico(c) for c in cardapios}

    dias = []
    for offset in range(7):
        dia = segunda + timedelta(days=offset)
        refeicoes = {}
        for turno in (TipoRefeicao.CAFE, TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR):
            refeicoes[turno] = por_dia_turno.get((dia, turno))
        dias.append({
            "data": dia.isoformat(),
            "data_formatada": dia.strftime("%d/%m"),
            "dia_semana": DIAS_SEMANA_PT[offset],
            "refeicoes": refeicoes,
        })

    cache.set(chave, dias, 300)
    return dias


def _obter_status_ru() -> dict:
    config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
    turno_ativo = config.get_refeicao_ativa()
    return {
        "aberto": bool(turno_ativo),
        "bloqueio_temporario": bool(config.bloqueio_emergencia),
        "turno_ativo": turno_ativo,
        "turno_ativo_display": TipoRefeicao(turno_ativo).label if turno_ativo else "Fechado",
        "tarifas": {
            "CAFE": f"{PRECO_CAFE:.2f}",
            "ALMOCO": f"{PRECO_ALMOCO:.2f}",
            "JANTAR": f"{PRECO_JANTAR:.2f}",
        },
    }


class CardapioPublicoSemanaView(TemplateView):
    template_name = "publico/cardapio_semana.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        hoje = timezone.localtime(timezone.now()).date()
        segunda, ajustada = _obter_semana_referencia(self.request.GET.get("semana", ""), hoje)
        domingo = segunda + timedelta(days=6)

        semana_anterior = segunda - timedelta(days=7)
        semana_proxima = segunda + timedelta(days=7)
        limite_inf = hoje - timedelta(days=30)
        limite_sup = hoje + timedelta(days=30)

        context.update({
            "dias_semana": _obter_payload_semana_cacheado(segunda),
            "status_ru": _obter_status_ru(),
            "hoje_iso": hoje.isoformat(),
            "segunda_iso": segunda.isoformat(),
            "periodo_label": f"{segunda:%d/%m/%Y} a {domingo:%d/%m/%Y}",
            "semana_anterior_iso": semana_anterior.isoformat() if semana_anterior >= (limite_inf - timedelta(days=6)) else None,
            "semana_proxima_iso": semana_proxima.isoformat() if semana_proxima <= limite_sup else None,
            "data_ajustada": ajustada,
        })
        return context


class CardapioPublicoAPIView(View):
    def get(self, request, *args, **kwargs):
        hoje = timezone.localtime(timezone.now()).date()
        segunda, _ = _obter_semana_referencia(request.GET.get("semana", ""), hoje)
        return JsonResponse({
            "semana_inicio": segunda.isoformat(),
            "status_ru": _obter_status_ru(),
            "dias": _obter_payload_semana_cacheado(segunda),
        })
