from datetime import date
from django.test import TestCase

from core.constants import TipoRefeicao
from core.models import ComponenteCardapio, CardapioRefeicao, TipoComponenteCardapio
from core.services.demand_forecasting_service import DemandForecastingService


class Fase3DemandForecastingTests(TestCase):
    def setUp(self):
        self.prot_bovina = ComponenteCardapio.objects.create(
            nome="Strogonoff Especial ML",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Bovina",
            metodo_cocao="Cozido",
            valor_energetico_kcal=230,
        )
        self.veg = ComponenteCardapio.objects.create(
            nome="Strogonoff Soja ML",
            tipo=TipoComponenteCardapio.VEGANO,
            categoria_proteica="Proteína Vegetal",
            valor_energetico_kcal=160,
        )
        self.guarn = ComponenteCardapio.objects.create(
            nome="Batata Palha ML",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=140,
        )
        self.cardapio = CardapioRefeicao.objects.create(
            data_refeicao=date(2026, 11, 10),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.prot_bovina,
            opcao_vegana=self.veg,
            guarnicao=self.guarn,
        )

    def test_previsao_demanda_machine_learning(self):
        # Terça-feira letiva em novembro de 2026
        pred = DemandForecastingService.prever_demanda(
            data_refeicao=date(2026, 11, 10),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            categoria_proteina="Bovina",
            cardapio=self.cardapio,
        )

        self.assertIn("presenca_prevista_p50", pred)
        self.assertIn("presenca_prevista_p85", pred)
        self.assertGreater(pred["presenca_prevista_p50"], 500)
        # Regra de segurança estatística: P85 deve ser maior ou igual a P50
        self.assertGreaterEqual(pred["presenca_prevista_p85"], pred["presenca_prevista_p50"])
        self.assertEqual(pred["metodo_utilizado"], "MACHINE_LEARNING")

    def test_previsao_jantar_menor_que_almoco(self):
        pred_almoco = DemandForecastingService.prever_demanda(
            data_refeicao=date(2026, 11, 10),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            categoria_proteina="Bovina",
        )
        pred_jantar = DemandForecastingService.prever_demanda(
            data_refeicao=date(2026, 11, 10),
            tipo_refeicao=TipoRefeicao.JANTAR,
            categoria_proteina="Bovina",
        )
        # Historicamente, almoço no RU tem demanda superior ao jantar
        self.assertGreater(pred_almoco["presenca_prevista_p50"], pred_jantar["presenca_prevista_p50"])

    def test_extrair_features_retorna_todas_chaves(self):
        feats = DemandForecastingService.extrair_features_turno(
            data_refeicao=date(2026, 11, 10),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            categoria_proteina="Aves (Frango)",
        )
        chaves_esperadas = [
            "dia_semana", "mes", "dia_do_mes", "tipo_refeicao_idx",
            "categoria_proteina_idx", "semana_semestre", "is_letivo",
            "is_semana_provas", "is_recesso", "is_feriado", "is_emenda_feriado",
            "media_mesmo_dia_semana_4sem", "media_historica_prato"
        ]
        for k in chaves_esperadas:
            self.assertIn(k, feats)
