from decimal import Decimal
from datetime import date
from django.test import TestCase
from django.db import IntegrityError

from core.constants import CategoriaInsumo, UnidadeBaseInsumo, TipoComponenteCardapio, TipoRefeicao
from core.models import ComponenteCardapio, Insumo, ComponenteIngrediente, CalendarioAcademico, MetricaConsumoRefeicao


class Fase1ModelTests(TestCase):
    def setUp(self):
        self.insumo_batata = Insumo.objects.create(
            codigo_sku="TEST-BATATA",
            nome="Batata Inglesa de Teste",
            categoria=CategoriaInsumo.HORTIFRUTI,
            unidade_base=UnidadeBaseInsumo.KG,
            fator_correcao=Decimal("1.200"),
            fator_coccao=Decimal("0.900"),
            custo_unitario=Decimal("4.5000"),
            estoque_atual=Decimal("100.000"),
            estoque_minimo=Decimal("30.000"),
        )
        self.insumo_frango = Insumo.objects.create(
            codigo_sku="TEST-FRANGO",
            nome="Peito de Frango Teste",
            categoria=CategoriaInsumo.CARNES_AVES,
            unidade_base=UnidadeBaseInsumo.KG,
            fator_correcao=Decimal("1.080"),
            fator_coccao=Decimal("0.780"),
            custo_unitario=Decimal("18.0000"),
            estoque_atual=Decimal("80.000"),
            estoque_minimo=Decimal("25.000"),
        )
        self.componente_frango = ComponenteCardapio.objects.create(
            nome="Frango Grelhado Teste",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Aves (Frango)",
            metodo_cocao="Grelhado",
            valor_energetico_kcal=Decimal("210.00"),
            ingredientes="130g de peito de frango sem pele",
        )

    def test_criacao_insumo_e_calculo_fator_correcao(self):
        self.assertEqual(self.insumo_batata.fator_correcao, Decimal("1.200"))
        self.assertEqual(self.insumo_batata.categoria, CategoriaInsumo.HORTIFRUTI)
        self.assertEqual(self.insumo_batata.unidade_base, UnidadeBaseInsumo.KG)

    def test_calculo_automatico_quantidade_bruta_ftp(self):
        # 120g líquidos de frango -> quantidade bruta = 0.1200 * 1.080 = 0.1296 kg
        item_ftp = ComponenteIngrediente.objects.create(
            componente=self.componente_frango,
            insumo=self.insumo_frango,
            quantidade_liquida_porcao=Decimal("0.1200"),
        )
        self.assertEqual(item_ftp.quantidade_bruta_porcao, Decimal("0.1296"))

    def test_unicidade_insumo_por_componente(self):
        ComponenteIngrediente.objects.create(
            componente=self.componente_frango,
            insumo=self.insumo_frango,
            quantidade_liquida_porcao=Decimal("0.1200"),
        )
        with self.assertRaises(IntegrityError):
            ComponenteIngrediente.objects.create(
                componente=self.componente_frango,
                insumo=self.insumo_frango,
                quantidade_liquida_porcao=Decimal("0.0500"),
            )

    def test_calendario_academico(self):
        dia_letivo = CalendarioAcademico.objects.create(
            data=date(2026, 4, 15),
            is_letivo=True,
            semana_semestre=8,
            is_semana_provas=False,
            is_recesso=False,
            is_feriado=False,
            descricao_evento="Dia de Aulas Normais",
        )
        self.assertTrue(dia_letivo.is_letivo)
        self.assertEqual(dia_letivo.semana_semestre, 8)

    def test_metrica_consumo_unicidade(self):
        m1 = MetricaConsumoRefeicao.objects.create(
            data_refeicao=date(2026, 5, 10),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            categoria_proteina_principal="Bovina",
            total_checkins=2150,
            total_bolsistas=620,
            total_pagantes=1530,
            desperdicio_total_kg=Decimal("12.50"),
        )
        self.assertEqual(m1.total_checkins, 2150)
        with self.assertRaises(IntegrityError):
            MetricaConsumoRefeicao.objects.create(
                data_refeicao=date(2026, 5, 10),
                tipo_refeicao=TipoRefeicao.ALMOCO,
                total_checkins=1000,
            )
