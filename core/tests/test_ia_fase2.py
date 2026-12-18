from datetime import date
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone

from core.constants import TipoRefeicao, CategoriaEstudante, TipoComponenteCardapio
from core.models import (
    Estudante,
    PontoDeEntrada,
    CardapioRefeicao,
    ComponenteCardapio,
    LogAcessoBandejao,
    MetricaConsumoRefeicao,
    ConfiguracaoOperacional,
)
from core.services.consumo_analytics_service import ConsumoAnalyticsService


class Fase2DataMartTests(TestCase):
    def setUp(self):
        self.hoje = date(2026, 10, 20)
        self.ponto = PontoDeEntrada.objects.create(codigo="catraca-teste-fase2", nome="Catraca Teste")

        self.est1 = Estudante.objects.create(
            matricula="00000000010",
            nome_completo="Aluno Geral Pagante",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("20.00"),
        )
        self.est2 = Estudante.objects.create(
            matricula="00000000020",
            nome_completo="Aluno Bolsista Isento",
            categoria=CategoriaEstudante.BOLSISTA,
            saldo=Decimal("0.00"),
        )

        self.prot = ComponenteCardapio.objects.create(
            nome="Bife Acebolado DataMart",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Bovina",
            metodo_cocao="Grelhado",
            valor_energetico_kcal=Decimal("220.00"),
        )
        self.veg = ComponenteCardapio.objects.create(
            nome="Tofu Xadrez DataMart",
            tipo=TipoComponenteCardapio.VEGANO,
            categoria_proteica="Proteína Vegetal",
            valor_energetico_kcal=Decimal("150.00"),
        )
        self.guarn = ComponenteCardapio.objects.create(
            nome="Mandioca na Manteiga DataMart",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("140.00"),
        )

        self.cardapio = CardapioRefeicao.objects.create(
            data_refeicao=self.hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.prot,
            opcao_vegana=self.veg,
            guarnicao=self.guarn,
        )

    def test_gerar_hash_cardapio(self):
        hash1 = ConsumoAnalyticsService.gerar_hash_cardapio(self.cardapio)
        self.assertTrue(len(hash1) == 64)
        hash2 = ConsumoAnalyticsService.gerar_hash_cardapio(self.cardapio)
        self.assertEqual(hash1, hash2)

    def test_consolidacao_manual_turno(self):
        # 1 acesso liberado pagante
        LogAcessoBandejao.objects.create(
            data_referencia=self.hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            matricula_lida=self.est1.matricula,
            estudante=self.est1,
            categoria_estudante_snapshot=self.est1.categoria,
            acesso_liberado=True,
            codigo_decisao="LIBERADO_REGULAR",
            ponto_entrada=self.ponto,
            cardapio=self.cardapio,
        )
        # 1 acesso liberado bolsista
        LogAcessoBandejao.objects.create(
            data_referencia=self.hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            matricula_lida=self.est2.matricula,
            estudante=self.est2,
            categoria_estudante_snapshot=self.est2.categoria,
            acesso_liberado=True,
            codigo_decisao="LIBERADO_REGULAR",
            ponto_entrada=self.ponto,
            cardapio=self.cardapio,
        )
        # 1 acesso negado (não deve contar nos check-ins)
        LogAcessoBandejao.objects.create(
            data_referencia=self.hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            matricula_lida="99999999999",
            acesso_liberado=False,
            codigo_decisao="NEGADO_MATRICULA_NAO_ENCONTRADA",
            ponto_entrada=self.ponto,
        )

        metrica = ConsumoAnalyticsService.consolidar_turno(self.hoje, TipoRefeicao.ALMOCO)
        self.assertEqual(metrica.total_checkins, 2)
        self.assertEqual(metrica.total_bolsistas, 1)
        self.assertEqual(metrica.total_pagantes, 1)
        self.assertEqual(metrica.categoria_proteina_principal, "Bovina")
        self.assertTrue(metrica.desperdicio_total_kg > 0)
        self.assertEqual(metrica.hash_cardapio, ConsumoAnalyticsService.gerar_hash_cardapio(self.cardapio))

    def test_sinal_automatico_ao_alterar_config(self):
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        config.almoco_aberto = True
        config.save()
        config.almoco_aberto = False
        config.save()

        # O sinal executa ConsumoAnalyticsService.consolidar_turno(hoje, TipoRefeicao.ALMOCO)
        hoje_real = timezone.localtime(timezone.now()).date()
        metrica_hoje = MetricaConsumoRefeicao.objects.filter(data_refeicao=hoje_real, tipo_refeicao=TipoRefeicao.ALMOCO).first()
        self.assertIsNotNone(metrica_hoje)
