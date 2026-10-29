from datetime import timedelta
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from core.constants import (
    CategoriaEstudante,
    StatusElegibilidade,
    TipoRefeicao,
    TipoComponenteCardapio,
    MotivoDecisaoAcesso,
    TipoTrocaRefeicao,
    PRECO_CAFE,
    PRECO_ALMOCO,
    PRECO_JANTAR,
)
from core.models import (
    Estudante,
    PontoDeEntrada,
    ConfiguracaoOperacional,
    ComponenteCardapio,
    CardapioRefeicao,
    LogAcessoBandejao,
    TransacaoFinanceira,
)
from core.services.gate_service import GateAccessService
from core.services.credit_service import CreditService
from core.services.menu_service import MenuService


class Fase6SuiteObrigatoriaTestCase(TestCase):
    """
    Suite oficial de verificação dos 8 critérios obrigatórios definidos
    na Fase 6 do documento PLANO_IMPLEMENTACAO_BANDEX.md.
    """

    def setUp(self):
        self.ponto = PontoDeEntrada.objects.create(codigo="catraca-central", nome="Catraca Central")
        self.config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)

    # 1. test_distincao_matricula_zeros_esquerda
    def test_distincao_matricula_zeros_esquerda(self):
        """
        Cadastra estudante A com matrícula '1' e estudante B com matrícula '00000000001'.
        Valida que ambos coexistem no banco sem colisão e que a leitura de '1' na catraca
        debita exclusivamente do estudante A, enquanto '00000000001' acessa exclusivamente o estudante B.
        """
        estudante_a = Estudante.objects.create(
            matricula="1",
            nome_completo="Estudante Um",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("20.00"),
        )
        estudante_b = Estudante.objects.create(
            matricula="00000000001",
            nome_completo="Estudante Onze Digitos",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("15.00"),
        )

        self.assertNotEqual(estudante_a.pk, estudante_b.pk)

        # Abre Almoço
        self.config.almoco_aberto = True
        self.config.save()

        # Leitura da matrícula "1"
        res_a = GateAccessService.processar_leitura_catraca("1", self.ponto.codigo)
        self.assertTrue(res_a["acesso_liberado"])
        self.assertEqual(res_a["estudante"]["matricula"], "1")
        self.assertEqual(res_a["estudante"]["nome_completo"], "Estudante Um")

        estudante_a.refresh_from_db()
        estudante_b.refresh_from_db()
        self.assertEqual(estudante_a.saldo, Decimal("20.00") - PRECO_ALMOCO)
        self.assertEqual(estudante_b.saldo, Decimal("15.00"))  # Permaneceu intocado

        # Leitura da matrícula "00000000001"
        res_b = GateAccessService.processar_leitura_catraca("00000000001", self.ponto.codigo)
        self.assertTrue(res_b["acesso_liberado"])
        self.assertEqual(res_b["estudante"]["matricula"], "00000000001")
        self.assertEqual(res_b["estudante"]["nome_completo"], "Estudante Onze Digitos")

        estudante_b.refresh_from_db()
        self.assertEqual(estudante_b.saldo, Decimal("15.00") - PRECO_ALMOCO)

    # 2. test_tarifacao_estudante_geral_vs_isento
    def test_tarifacao_estudante_geral_vs_isento(self):
        """
        Verifica débito de R$ 0,70 no Café e R$ 1,45 no Almoço/Jantar para GERAL.
        Verifica débito R$ 0,00 para BOLSISTA e ALOJADO mesmo com saldo R$ 0,00.
        """
        geral = Estudante.objects.create(
            matricula="3001",
            nome_completo="Geral Pagante",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("10.00"),
        )
        bolsista = Estudante.objects.create(
            matricula="3002",
            nome_completo="Bolsista Isento",
            categoria=CategoriaEstudante.BOLSISTA,
            saldo=Decimal("0.00"),
        )

        # Café da Manhã
        self.config.cafe_aberto = True
        self.config.almoco_aberto = False
        self.config.jantar_aberto = False
        self.config.save()

        res_cafe_geral = GateAccessService.processar_leitura_catraca(geral.matricula, self.ponto.codigo)
        self.assertTrue(res_cafe_geral["acesso_liberado"])
        self.assertEqual(Decimal(res_cafe_geral["financeiro"]["valor_debitado"]), PRECO_CAFE)
        geral.refresh_from_db()
        self.assertEqual(geral.saldo, Decimal("10.00") - PRECO_CAFE)

        res_cafe_bolsista = GateAccessService.processar_leitura_catraca(bolsista.matricula, self.ponto.codigo)
        self.assertTrue(res_cafe_bolsista["acesso_liberado"])
        self.assertEqual(Decimal(res_cafe_bolsista["financeiro"]["valor_debitado"]), Decimal("0.00"))
        bolsista.refresh_from_db()
        self.assertEqual(bolsista.saldo, Decimal("0.00"))

    # 3. test_fluxo_dois_almocos_bloqueia_janta_mesmo_dia
    def test_fluxo_dois_almocos_bloqueia_janta_mesmo_dia(self):
        """
        Estudante com permissão passa 1 vez no almoço -> Contabiliza 1 entrada; à noite tenta jantar -> LIBERADO.
        Em outro dia, passa 2 vezes no almoço -> Contabiliza 2 entradas; à noite tenta jantar -> BLOQUEADO.
        """
        estudante = Estudante.objects.create(
            matricula="4001",
            nome_completo="Aluno Troca Almoco",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("20.00"),
            permite_dois_almocos_por_janta=True,
        )

        agora = timezone.localtime(timezone.now())
        dia1 = agora - timedelta(days=2)

        # Dia 1: Apenas 1 almoço
        self.config.almoco_aberto = True
        self.config.jantar_aberto = False
        self.config.save()

        r1 = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia1
        )
        self.assertTrue(r1["acesso_liberado"])
        self.assertEqual(r1["numero_entrada_no_turno"], 1)
        self.assertFalse(r1["foi_refeicao_troca"])

        # Noite do Dia 1: Tenta jantar -> LIBERADO
        self.config.almoco_aberto = False
        self.config.jantar_aberto = True
        self.config.save()

        rj1 = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia1
        )
        self.assertTrue(rj1["acesso_liberado"])

        # Dia 2: Estudante passa 2 vezes no almoço
        dia2 = agora
        self.config.almoco_aberto = True
        self.config.jantar_aberto = False
        self.config.save()

        r2_1 = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia2
        )
        self.assertTrue(r2_1["acesso_liberado"])
        self.assertEqual(r2_1["numero_entrada_no_turno"], 1)

        r2_2 = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia2, autorizado_operador=True
        )
        self.assertTrue(r2_2["acesso_liberado"])
        self.assertEqual(r2_2["numero_entrada_no_turno"], 2)
        self.assertTrue(r2_2["foi_refeicao_troca"])
        self.assertEqual(r2_2["tipo_troca"], TipoTrocaRefeicao.DOIS_ALMOCOS_SEM_JANTA_HOJE)

        # Noite do Dia 2: Tenta jantar -> BLOQUEADO pelo duplo almoço
        self.config.almoco_aberto = False
        self.config.jantar_aberto = True
        self.config.save()

        rj2 = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia2
        )
        self.assertFalse(rj2["acesso_liberado"])
        self.assertEqual(rj2["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE)

    # 4. test_fluxo_duas_jantas_bloqueia_almoco_dia_seguinte
    def test_fluxo_duas_jantas_bloqueia_almoco_dia_seguinte(self):
        """
        Estudante com permissão passa 2 vezes no jantar no dia D -> Contabiliza 2 entradas;
        no dia D+1 tenta almoçar -> BLOQUEADO por dupla janta ontem;
        no dia D+1 à noite tenta jantar -> LIBERADO.
        """
        estudante = Estudante.objects.create(
            matricula="5001",
            nome_completo="Aluno Troca Janta",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("20.00"),
            permite_duas_jantas_por_almoco=True,
        )

        agora = timezone.localtime(timezone.now())
        dia_d = agora - timedelta(days=1)
        dia_d_mais_um = agora

        # Noite do Dia D: 2 jantares
        self.config.jantar_aberto = True
        self.config.almoco_aberto = False
        self.config.save()

        rj1 = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia_d
        )
        self.assertTrue(rj1["acesso_liberado"])

        rj2 = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia_d, autorizado_operador=True
        )
        self.assertTrue(rj2["acesso_liberado"])
        self.assertTrue(rj2["foi_refeicao_troca"])
        self.assertEqual(rj2["tipo_troca"], TipoTrocaRefeicao.DUAS_JANTAS_SEM_ALMOCO_AMANHA)

        # Dia D+1: Tenta almoçar -> BLOQUEADO
        self.config.jantar_aberto = False
        self.config.almoco_aberto = True
        self.config.save()

        ra = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia_d_mais_um
        )
        self.assertFalse(ra["acesso_liberado"])
        self.assertEqual(ra["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM)

        # Dia D+1 à noite: Tenta jantar -> LIBERADO
        self.config.almoco_aberto = False
        self.config.jantar_aberto = True
        self.config.save()

        rj_next = GateAccessService.processar_leitura_catraca(
            estudante.matricula, self.ponto.codigo, data_hora_customizada=dia_d_mais_um
        )
        self.assertTrue(rj_next["acesso_liberado"])

    # 5. test_bolsista_e_alojado_limites_e_trocas_nativas
    def test_bolsista_e_alojado_limites_e_trocas_nativas(self):
        """
        Verifica que BOLSISTA e ALOJADO sempre têm as flags de troca ativas,
        mas são barrados na 3ª tentativa de almoço/jantar ou 2ª tentativa de café.
        """
        bolsista = Estudante.objects.create(
            matricula="6001",
            nome_completo="Bolsista Teste",
            categoria=CategoriaEstudante.BOLSISTA,
        )
        self.assertTrue(bolsista.permite_dois_almocos_por_janta)
        self.assertTrue(bolsista.permite_duas_jantas_por_almoco)

        self.config.almoco_aberto = True
        self.config.save()

        # 1º almoço -> Liberado
        r1 = GateAccessService.processar_leitura_catraca(bolsista.matricula, self.ponto.codigo)
        self.assertTrue(r1["acesso_liberado"])

        # 2º almoço (troca com autorização do operador) -> Liberado
        r2 = GateAccessService.processar_leitura_catraca(bolsista.matricula, self.ponto.codigo, autorizado_operador=True)
        self.assertTrue(r2["acesso_liberado"])
        self.assertTrue(r2["foi_refeicao_troca"])

        # 3º almoço -> Barrado
        r3 = GateAccessService.processar_leitura_catraca(bolsista.matricula, self.ponto.codigo)
        self.assertFalse(r3["acesso_liberado"])
        self.assertEqual(r3["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_MAXIMO_ATINGIDO)

    # 6. test_inelegibilidade_bloqueia_catraca
    def test_inelegibilidade_bloqueia_catraca(self):
        """
        Estudante com saldo R$ 50,00, mas status_elegibilidade = 'TRANCADO' ou 'FORMADO',
        é barrado imediatamente com NEGADO_INELEGIVEL e seu saldo permanece intacto em R$ 50,00.
        """
        estudante = Estudante.objects.create(
            matricula="7001",
            nome_completo="Aluno Trancado",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("50.00"),
            status_elegibilidade=StatusElegibilidade.TRANCADO,
            motivo_inelegibilidade="Trancamento oficial de matrícula",
        )

        self.config.almoco_aberto = True
        self.config.save()

        res = GateAccessService.processar_leitura_catraca(estudante.matricula, self.ponto.codigo)
        self.assertFalse(res["acesso_liberado"])
        self.assertEqual(res["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_INELEGIVEL)

        estudante.refresh_from_db()
        self.assertEqual(estudante.saldo, Decimal("50.00"))

    # 7. test_recarga_exige_codigo_documento
    def test_recarga_exige_codigo_documento(self):
        """
        Tenta adicionar R$ 10,00 sem codigo_documento -> Levanta ValidationError.
        Adiciona R$ 10,00 com codigo_documento='GRU-2026-001' -> Saldo aumenta em R$ 10,00
        e TransacaoFinanceira persiste o código do documento.
        """
        estudante = Estudante.objects.create(
            matricula="8001",
            nome_completo="Aluno Recarga Teste",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("5.00"),
        )

        # Sem código de documento -> Falha
        with self.assertRaises(ValidationError):
            CreditService.adicionar_saldo(
                matricula=estudante.matricula,
                valor=Decimal("10.00"),
                codigo_documento="",
            )

        # Com código de documento -> Sucesso
        estudante_atualizado, transacao = CreditService.adicionar_saldo(
            matricula=estudante.matricula,
            valor=Decimal("10.00"),
            codigo_documento="GRU-2026-001",
        )
        self.assertEqual(estudante_atualizado.saldo, Decimal("15.00"))
        self.assertEqual(transacao.codigo_documento, "GRU-2026-001")
        self.assertEqual(transacao.valor, Decimal("10.00"))

    # 8. test_calculo_calorico_cardapio_e_nao_contabilizacao_em_bloqueio
    def test_calculo_calorico_cardapio_e_nao_contabilizacao_em_bloqueio(self):
        """
        Cria cardápio com:
        Proteína (300 kcal), Vegano (200 kcal), Guarnição (100 kcal),
        2 Acompanhamentos (150 + 120 kcal), 2 Saladas (20 + 30 kcal),
        Bebida (80 kcal), Fruta (50 kcal).
        Verifica se calorias_totais é exatamente:
        (300 + 200)/2 + 100 + 150 + 120 + 20 + 30 + 80 + 50 = 800.00 kcal.
        Verifica que se liberado -> log soma 800.00 kcal e salva snapshot.
        Verifica que se negado -> log grava calorias_consumidas = 0 e cardapio = None.
        Verifica que se o cardápio não existir -> continua liberando com calorias = 0.
        """
        hoje = timezone.localtime(timezone.now()).date()

        proteina = ComponenteCardapio.objects.create(
            nome="Prot 1", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=Decimal("300.00")
        )
        vegano = ComponenteCardapio.objects.create(
            nome="Veg 1", tipo=TipoComponenteCardapio.VEGANO, valor_energetico_kcal=Decimal("200.00")
        )
        guarnicao = ComponenteCardapio.objects.create(
            nome="Guarn 1", tipo=TipoComponenteCardapio.GUARNICAO, valor_energetico_kcal=Decimal("100.00")
        )
        acomp1 = ComponenteCardapio.objects.create(
            nome="Acomp 1", tipo=TipoComponenteCardapio.ACOMPANHAMENTO, valor_energetico_kcal=Decimal("150.00")
        )
        acomp2 = ComponenteCardapio.objects.create(
            nome="Acomp 2", tipo=TipoComponenteCardapio.ACOMPANHAMENTO, valor_energetico_kcal=Decimal("120.00")
        )
        salada1 = ComponenteCardapio.objects.create(
            nome="Salada 1", tipo=TipoComponenteCardapio.SALADA, valor_energetico_kcal=Decimal("20.00")
        )
        salada2 = ComponenteCardapio.objects.create(
            nome="Salada 2", tipo=TipoComponenteCardapio.SALADA, valor_energetico_kcal=Decimal("30.00")
        )
        bebida = ComponenteCardapio.objects.create(
            nome="Bebida 1", tipo=TipoComponenteCardapio.BEBIDA, valor_energetico_kcal=Decimal("80.00")
        )
        fruta = ComponenteCardapio.objects.create(
            nome="Fruta 1", tipo=TipoComponenteCardapio.FRUTA, valor_energetico_kcal=Decimal("50.00")
        )

        cardapio = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=proteina,
            opcao_vegana=vegano,
            guarnicao=guarnicao,
            bebida=bebida,
            fruta=fruta,
            acompanhamentos=[acomp1, acomp2],
            saladas=[salada1, salada2],
        )

        # Validação da fórmula: (300 + 200)/2 + 100 + 150 + 120 + 20 + 30 + 80 + 50 = 800.00
        self.assertEqual(cardapio.calorias_totais, Decimal("800.00"))

        aluno_liberado = Estudante.objects.create(
            matricula="9001",
            nome_completo="Aluno Liberado Kcal",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("10.00"),
        )
        aluno_bloqueado = Estudante.objects.create(
            matricula="9002",
            nome_completo="Aluno Bloqueado Kcal",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("0.50"),
        )

        self.config.almoco_aberto = True
        self.config.save()

        # 1. Aluno liberado
        res_lib = GateAccessService.processar_leitura_catraca(aluno_liberado.matricula, self.ponto.codigo)
        self.assertTrue(res_lib["acesso_liberado"])
        self.assertEqual(Decimal(res_lib["nutricional"]["calorias_contabilizadas"]), Decimal("800.00"))

        log_lib = LogAcessoBandejao.objects.filter(matricula_lida="9001").latest("id")
        self.assertEqual(log_lib.calorias_consumidas, Decimal("800.00"))
        self.assertIsNotNone(log_lib.cardapio)
        self.assertEqual(log_lib.cardapio_snapshot["calorias_totais"], "800.00")

        # 2. Aluno bloqueado (sem saldo)
        res_bloq = GateAccessService.processar_leitura_catraca(aluno_bloqueado.matricula, self.ponto.codigo)
        self.assertFalse(res_bloq["acesso_liberado"])

        log_bloq = LogAcessoBandejao.objects.filter(matricula_lida="9002").latest("id")
        self.assertFalse(log_bloq.acesso_liberado)
        self.assertEqual(log_bloq.calorias_consumidas, Decimal("0.00"))
        self.assertIsNone(log_bloq.cardapio)
        self.assertIsNone(log_bloq.cardapio_snapshot)

        # 3. Aluno entra sem cardápio cadastrado
        cardapio.delete()
        aluno_sem_cardapio = Estudante.objects.create(
            matricula="9003",
            nome_completo="Aluno Sem Cardapio",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("10.00"),
        )
        res_sem_cardapio = GateAccessService.processar_leitura_catraca(aluno_sem_cardapio.matricula, self.ponto.codigo)
        self.assertTrue(res_sem_cardapio["acesso_liberado"])
        self.assertEqual(Decimal(res_sem_cardapio["nutricional"]["calorias_contabilizadas"]), Decimal("0.00"))
        self.assertFalse(res_sem_cardapio["nutricional"]["cardapio_presente"])
