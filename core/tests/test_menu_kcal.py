from datetime import date
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone

from core.constants import (
    CategoriaEstudante,
    TipoComponenteCardapio,
    TipoRefeicao,
)
from core.models import (
    Estudante,
    PontoDeEntrada,
    ConfiguracaoOperacional,
    ComponenteCardapio,
    CardapioRefeicao,
    LogAcessoBandejao,
)
from core.services.menu_service import MenuService
from core.services.gate_service import GateAccessService


class MenuKcalTestCase(TestCase):
    def setUp(self):
        self.ponto = PontoDeEntrada.objects.create(codigo="catraca-01", nome="Catraca Principal")
        self.config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        self.config.almoco_aberto = True
        self.config.save()

        # Componentes com valores definidos
        self.proteina = ComponenteCardapio.objects.create(
            nome="Frango Grelhado", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=Decimal("300.00")
        )
        self.vegano = ComponenteCardapio.objects.create(
            nome="Quibe de Soja", tipo=TipoComponenteCardapio.VEGANO, valor_energetico_kcal=Decimal("200.00")
        )
        self.guarnicao = ComponenteCardapio.objects.create(
            nome="Farofa de Legumes", tipo=TipoComponenteCardapio.GUARNICAO, valor_energetico_kcal=Decimal("100.00")
        )
        self.acomp1 = ComponenteCardapio.objects.create(
            nome="Arroz Branco", tipo=TipoComponenteCardapio.ACOMPANHAMENTO, valor_energetico_kcal=Decimal("150.00")
        )
        self.acomp2 = ComponenteCardapio.objects.create(
            nome="Feijão Preto", tipo=TipoComponenteCardapio.ACOMPANHAMENTO, valor_energetico_kcal=Decimal("120.00")
        )
        self.salada1 = ComponenteCardapio.objects.create(
            nome="Alface", tipo=TipoComponenteCardapio.SALADA, valor_energetico_kcal=Decimal("20.00")
        )
        self.salada2 = ComponenteCardapio.objects.create(
            nome="Beterraba", tipo=TipoComponenteCardapio.SALADA, valor_energetico_kcal=Decimal("30.00")
        )
        self.bebida = ComponenteCardapio.objects.create(
            nome="Suco de Uva", tipo=TipoComponenteCardapio.BEBIDA, valor_energetico_kcal=Decimal("80.00")
        )
        self.fruta = ComponenteCardapio.objects.create(
            nome="Maçã", tipo=TipoComponenteCardapio.FRUTA, valor_energetico_kcal=Decimal("50.00")
        )

    def test_calculo_calorico_media_proteica_e_demais_itens(self):
        """
        Fórmula:
        (300 + 200)/2 = 250
        250 + 100 (guarnicao) + (150 + 120) (acomps) + (20 + 30) (saladas) + 80 (bebida) + 50 (fruta)
        = 250 + 100 + 270 + 50 + 80 + 50 = 800.00 kcal
        """
        hoje = timezone.localtime(timezone.now()).date()
        cardapio = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.proteina,
            opcao_vegana=self.vegano,
            guarnicao=self.guarnicao,
            bebida=self.bebida,
            fruta=self.fruta,
            acompanhamentos=[self.acomp1, self.acomp2],
            saladas=[self.salada1, self.salada2],
        )

        self.assertEqual(cardapio.calorias_totais, Decimal("800.00"))

        # Verifica se o contador vezes_utilizado foi incrementado
        self.proteina.refresh_from_db()
        self.assertEqual(self.proteina.vezes_utilizado, 1)
        self.assertEqual(self.proteina.ultima_utilizacao, hoje)

    def test_associacao_cardapio_em_acesso_liberado_vs_bloqueado(self):
        hoje = timezone.localtime(timezone.now()).date()
        cardapio = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.proteina,
            opcao_vegana=self.vegano,
            guarnicao=self.guarnicao,
            bebida=self.bebida,
            fruta=self.fruta,
            acompanhamentos=[self.acomp1, self.acomp2],
            saladas=[self.salada1, self.salada2],
        )

        aluno_com_saldo = Estudante.objects.create(
            matricula="777",
            nome_completo="Aluno Com Saldo",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("10.00"),
        )
        aluno_sem_saldo = Estudante.objects.create(
            matricula="778",
            nome_completo="Aluno Sem Saldo",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("0.50"),
        )

        # Entrada liberada -> vincula cardápio e salva calorias
        res_ok = GateAccessService.processar_leitura_catraca("777", self.ponto.codigo)
        self.assertTrue(res_ok["acesso_liberado"])
        self.assertEqual(Decimal(res_ok["nutricional"]["calorias_contabilizadas"]), Decimal("800.00"))

        log_ok = LogAcessoBandejao.objects.filter(matricula_lida="777").latest("id")
        self.assertEqual(log_ok.cardapio, cardapio)
        self.assertEqual(log_ok.calorias_consumidas, Decimal("800.00"))
        self.assertIsNotNone(log_ok.cardapio_snapshot)
        self.assertEqual(log_ok.cardapio_snapshot["calorias_totais"], "800.00")

        # Entrada bloqueada -> não vincula cardápio nem salva calorias
        res_bloq = GateAccessService.processar_leitura_catraca("778", self.ponto.codigo)
        self.assertFalse(res_bloq["acesso_liberado"])

        log_bloq = LogAcessoBandejao.objects.filter(matricula_lida="778").latest("id")
        self.assertIsNone(log_bloq.cardapio)
        self.assertEqual(log_bloq.calorias_consumidas, Decimal("0.00"))
        self.assertIsNone(log_bloq.cardapio_snapshot)
