from datetime import date, timedelta
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone

from core.constants import (
    CategoriaEstudante,
    StatusElegibilidade,
    TipoRefeicao,
    TipoComponenteCardapio,
    MotivoDecisaoAcesso,
    TipoTrocaRefeicao,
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


class GateServiceRulesTestCase(TestCase):
    def setUp(self):
        self.ponto = PontoDeEntrada.objects.create(codigo="catraca-01", nome="Catraca Principal")
        self.config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)

        # Estudantes de teste
        self.aluno_geral_saldo = Estudante.objects.create(
            matricula="100",
            nome_completo="Aluno Geral Com Saldo",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("20.00"),
            permite_dois_almocos_por_janta=True,
            permite_duas_jantas_por_almoco=True,
        )
        self.aluno_geral_sem_troca = Estudante.objects.create(
            matricula="101",
            nome_completo="Aluno Sem Troca",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("10.00"),
            permite_dois_almocos_por_janta=False,
            permite_duas_jantas_por_almoco=False,
        )
        self.aluno_sem_saldo = Estudante.objects.create(
            matricula="102",
            nome_completo="Aluno Pobre",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("0.50"),
        )
        self.aluno_bolsista = Estudante.objects.create(
            matricula="00000000001",
            nome_completo="Aluno Bolsista",
            categoria=CategoriaEstudante.BOLSISTA,
            saldo=Decimal("0.00"),
        )
        self.aluno_trancado = Estudante.objects.create(
            matricula="104",
            nome_completo="Aluno Trancado",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("50.00"),
            status_elegibilidade=StatusElegibilidade.TRANCADO,
            motivo_inelegibilidade="Trancamento de matrícula",
        )

    def test_acesso_bloqueado_quando_refeicao_fechada(self):
        self.config.cafe_aberto = False
        self.config.almoco_aberto = False
        self.config.jantar_aberto = False
        self.config.save()

        res = GateAccessService.processar_leitura_catraca("100", self.ponto.codigo)
        self.assertFalse(res["acesso_liberado"])
        self.assertEqual(res["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_REFEICAO_FECHADA)

        # Verifica que log foi gravado sem cardápio nem calorias
        log = LogAcessoBandejao.objects.latest("id")
        self.assertFalse(log.acesso_liberado)
        self.assertEqual(log.calorias_consumidas, Decimal("0.00"))
        self.assertIsNone(log.cardapio)

    def test_acesso_bloqueado_quando_bloqueio_emergencia_ativo(self):
        self.config.almoco_aberto = True
        self.config.bloqueio_emergencia = True
        self.config.save()

        res = GateAccessService.processar_leitura_catraca("100", self.ponto.codigo)
        self.assertFalse(res["acesso_liberado"])
        self.assertEqual(res["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_REFEICAO_FECHADA)

    def test_matricula_inexistente(self):
        self.config.almoco_aberto = True
        self.config.save()

        res = GateAccessService.processar_leitura_catraca("999999", self.ponto.codigo)
        self.assertFalse(res["acesso_liberado"])
        self.assertEqual(res["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_MATRICULA_NAO_ENCONTRADA)

    def test_estudante_inelegivel(self):
        self.config.almoco_aberto = True
        self.config.save()

        res = GateAccessService.processar_leitura_catraca(self.aluno_trancado.matricula, self.ponto.codigo)
        self.assertFalse(res["acesso_liberado"])
        self.assertEqual(res["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_INELEGIVEL)
        self.aluno_trancado.refresh_from_db()
        self.assertEqual(self.aluno_trancado.saldo, Decimal("50.00"))

    def test_saldo_insuficiente_geral(self):
        self.config.almoco_aberto = True
        self.config.save()

        res = GateAccessService.processar_leitura_catraca(self.aluno_sem_saldo.matricula, self.ponto.codigo)
        self.assertFalse(res["acesso_liberado"])
        self.assertEqual(res["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE)

    def test_tarifacao_cafe_e_almoco(self):
        # 1. Café da Manhã (R$ 0,70)
        self.config.cafe_aberto = True
        self.config.almoco_aberto = False
        self.config.save()

        res = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertTrue(res["acesso_liberado"])
        self.aluno_geral_saldo.refresh_from_db()
        self.assertEqual(self.aluno_geral_saldo.saldo, Decimal("19.30"))

        # Tentativa de 2º café da manhã -> Bloqueado
        res_segundo_cafe = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertFalse(res_segundo_cafe["acesso_liberado"])
        self.assertEqual(res_segundo_cafe["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_LIMITE_CAFE_ATINGIDO)

    def test_bolsista_isento_mesmo_sem_saldo(self):
        self.config.almoco_aberto = True
        self.config.cafe_aberto = False
        self.config.save()

        res = GateAccessService.processar_leitura_catraca(self.aluno_bolsista.matricula, self.ponto.codigo)
        self.assertTrue(res["acesso_liberado"])
        self.assertEqual(Decimal(res["financeiro"]["valor_debitado"]), Decimal("0.00"))
        self.aluno_bolsista.refresh_from_db()
        self.assertEqual(self.aluno_bolsista.saldo, Decimal("0.00"))

    def test_dois_almocos_bloqueia_jantar_do_mesmo_dia(self):
        hoje = timezone.localtime(timezone.now())

        # Turno Almoço aberto
        self.config.almoco_aberto = True
        self.config.save()

        # 1ª entrada no almoço -> Liberado
        r1 = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertTrue(r1["acesso_liberado"])
        self.assertEqual(r1["numero_entrada_no_turno"], 1)
        self.assertFalse(r1["foi_refeicao_troca"])

        # 2ª leitura no almoço sem autorização manual do operador (evita leitura duplicada) -> Pendente
        r2_pendente = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertFalse(r2_pendente["acesso_liberado"])
        self.assertTrue(r2_pendente["requer_confirmacao_operador"])
        self.assertEqual(r2_pendente["codigo_decisao"], MotivoDecisaoAcesso.PENDENTE_CONFIRMACAO_OPERADOR)

        # 2ª entrada autorizada expressamente pelo operador -> Liberado
        r2 = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula, self.ponto.codigo, autorizado_operador=True
        )
        self.assertTrue(r2["acesso_liberado"])
        self.assertEqual(r2["numero_entrada_no_turno"], 2)
        self.assertTrue(r2["foi_refeicao_troca"])
        self.assertEqual(r2["tipo_troca"], TipoTrocaRefeicao.DOIS_ALMOCOS_SEM_JANTA_HOJE)

        # 3ª entrada no almoço -> Bloqueado (limite máximo)
        r3 = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertFalse(r3["acesso_liberado"])
        self.assertEqual(r3["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_MAXIMO_ATINGIDO)

        # À noite abre o jantar
        self.config.almoco_aberto = False
        self.config.jantar_aberto = True
        self.config.save()

        # Tenta jantar no mesmo dia -> Bloqueado pois retirou 2 almoços
        rj = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertFalse(rj["acesso_liberado"])
        self.assertEqual(rj["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE)

    def test_duas_jantas_bloqueia_almoco_do_dia_seguinte(self):
        agora = timezone.localtime(timezone.now())
        ontem = agora - timedelta(days=1)

        # Simula 2 jantares no dia de ontem
        self.config.jantar_aberto = True
        self.config.save()

        r1 = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula, self.ponto.codigo, data_hora_customizada=ontem
        )
        self.assertTrue(r1["acesso_liberado"])

        # 2ª leitura no jantar sem autorização do operador -> Pendente
        r2_pendente = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula, self.ponto.codigo, data_hora_customizada=ontem
        )
        self.assertFalse(r2_pendente["acesso_liberado"])
        self.assertTrue(r2_pendente["requer_confirmacao_operador"])
        self.assertEqual(r2_pendente["codigo_decisao"], MotivoDecisaoAcesso.PENDENTE_CONFIRMACAO_OPERADOR)

        # 2ª leitura no jantar autorizada pelo operador -> Liberado
        r2 = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula, self.ponto.codigo, data_hora_customizada=ontem, autorizado_operador=True
        )
        self.assertTrue(r2["acesso_liberado"])
        self.assertTrue(r2["foi_refeicao_troca"])

        # Hoje abre o almoço
        self.config.jantar_aberto = False
        self.config.almoco_aberto = True
        self.config.save()

        # Tenta almoçar hoje -> Bloqueado pela dupla janta de ontem
        ra = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula, self.ponto.codigo, data_hora_customizada=agora
        )
        self.assertFalse(ra["acesso_liberado"])
        self.assertEqual(ra["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM)

        # Hoje à noite abre o jantar
        self.config.almoco_aberto = False
        self.config.jantar_aberto = True
        self.config.save()

        # Jantar de hoje deve ser liberado normalmente
        rj = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula, self.ponto.codigo, data_hora_customizada=agora
        )
        self.assertTrue(rj["acesso_liberado"])

    def test_estudante_sem_permissao_de_troca_bloqueado_na_segunda_entrada(self):
        self.config.almoco_aberto = True
        self.config.save()

        # 1º almoço liberado
        r1 = GateAccessService.processar_leitura_catraca(self.aluno_geral_sem_troca.matricula, self.ponto.codigo)
        self.assertTrue(r1["acesso_liberado"])

        # 2º almoço sem permissão de troca -> Bloqueado
        r2 = GateAccessService.processar_leitura_catraca(self.aluno_geral_sem_troca.matricula, self.ponto.codigo)
        self.assertFalse(r2["acesso_liberado"])
        self.assertEqual(r2["codigo_decisao"], MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_SEM_PERMISSAO_TROCA)

    def test_sem_cardapio_libera_acesso_com_zero_calorias(self):
        self.config.almoco_aberto = True
        self.config.save()

        res = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertTrue(res["acesso_liberado"])
        self.assertEqual(res["nutricional"]["calorias_contabilizadas"], "0.00")
        self.assertFalse(res["nutricional"]["cardapio_presente"])

    def test_prevencao_leitura_duplicada_e_liberacao_manual_operador(self):
        """
        Garante que leituras consecutivas rápidas acidentais não debitam o aluno
        e que a 2ª refeição só é concedida após confirmação manual do operador.
        """
        self.config.almoco_aberto = True
        self.config.save()

        saldo_inicial = self.aluno_geral_saldo.saldo

        # 1ª Leitura (Entrada Regular): instantânea e liberada
        r1 = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertTrue(r1["acesso_liberado"])
        self.aluno_geral_saldo.refresh_from_db()
        self.assertEqual(self.aluno_geral_saldo.saldo, saldo_inicial - Decimal("1.45"))

        saldo_apos_r1 = self.aluno_geral_saldo.saldo

        # Leitura Duplicada Acidental (segundo bip no leitor sem autorização): bloqueado de debitar
        r_duplicada = GateAccessService.processar_leitura_catraca(self.aluno_geral_saldo.matricula, self.ponto.codigo)
        self.assertFalse(r_duplicada["acesso_liberado"])
        self.assertTrue(r_duplicada["requer_confirmacao_operador"])
        self.assertEqual(r_duplicada["codigo_decisao"], MotivoDecisaoAcesso.PENDENTE_CONFIRMACAO_OPERADOR)

        # Saldo deve permanecer intocado após o bip duplicado
        self.aluno_geral_saldo.refresh_from_db()
        self.assertEqual(self.aluno_geral_saldo.saldo, saldo_apos_r1)

        # Operador verifica o aluno e clica em LIBERAR 2ª REFEIÇÃO (autorizado_operador=True)
        r_autorizada = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula, self.ponto.codigo, autorizado_operador=True
        )
        self.assertTrue(r_autorizada["acesso_liberado"])
        self.assertEqual(r_autorizada["numero_entrada_no_turno"], 2)
        self.assertTrue(r_autorizada["foi_refeicao_troca"])

        # Saldo agora foi devidamente debitado
        self.aluno_geral_saldo.refresh_from_db()
        self.assertEqual(self.aluno_geral_saldo.saldo, saldo_apos_r1 - Decimal("1.45"))

    def test_debounce_leitura_duplicada_3_segundos(self):
        self.config.almoco_aberto = True
        self.config.save()
        agora = timezone.localtime(timezone.now())
        saldo_inicial = self.aluno_geral_saldo.saldo

        r1 = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula,
            self.ponto.codigo,
            data_hora_customizada=agora,
            respeitar_debounce=True,
        )
        self.assertTrue(r1["acesso_liberado"], r1)

        # Segunda leitura 1s depois deve ser ignorada pelo debounce sem gerar bloqueio/débito
        r2 = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula,
            self.ponto.codigo,
            data_hora_customizada=agora + timedelta(seconds=1),
            respeitar_debounce=True,
        )
        self.assertTrue(r2["acesso_liberado"])
        self.assertTrue(r2.get("duplicidade_leitor"))
        self.assertEqual(r2["codigo"], "DUPLICIDADE_LEITOR")

        self.aluno_geral_saldo.refresh_from_db()
        self.assertEqual(self.aluno_geral_saldo.saldo, saldo_inicial - Decimal("1.45"))

    def test_estorno_acesso_devolve_saldo_e_libera_cota_sem_violar_ledger(self):
        self.config.almoco_aberto = True
        self.config.save()
        from django.contrib.auth import get_user_model
        from core.models import EstornoAcesso, LogAcessoBandejao, PerfilFuncionario

        User = get_user_model()
        op = User.objects.create_user(username="op_estorno_gate", password="OpPassword!2026")
        PerfilFuncionario.objects.create(user=op, nome_completo="Op Gate", pode_acessar_catraca=True, ativo=True)

        saldo_inicial = self.aluno_geral_saldo.saldo
        r1 = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula,
            self.ponto.codigo,
            operador=op,
        )
        self.assertTrue(r1["acesso_liberado"], r1)
        log = LogAcessoBandejao.objects.filter(estudante=self.aluno_geral_saldo).latest("id")

        estorno = GateAccessService.estornar_acesso(log.pk, op, "Leitura acidental")
        self.assertIsInstance(estorno, EstornoAcesso)
        self.aluno_geral_saldo.refresh_from_db()
        self.assertEqual(self.aluno_geral_saldo.saldo, saldo_inicial)

        # Log original permanece intacto; aluno volta a entrar na 1ª entrada regular
        r_novo = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula,
            self.ponto.codigo,
            operador=op,
        )
        self.assertTrue(r_novo["acesso_liberado"])
        self.assertEqual(r_novo["numero_entrada_no_turno"], 1)

    def test_estorno_acesso_bloqueia_operador_apos_janela_5_minutos_mas_permite_admin(self):
        self.config.almoco_aberto = True
        self.config.save()
        from django.contrib.auth import get_user_model
        from django.core.exceptions import ValidationError
        from core.models import LogAcessoBandejao, PerfilFuncionario

        User = get_user_model()
        op = User.objects.create_user(username="op_janela", password="OpPassword!2026")
        PerfilFuncionario.objects.create(user=op, nome_completo="Op Janela", pode_acessar_catraca=True, ativo=True)
        adm = User.objects.create_user(username="adm_janela", password="AdmPassword!2026")
        PerfilFuncionario.objects.create(user=adm, nome_completo="Adm Janela", pode_acessar_admin=True, ativo=True)

        antigo = timezone.localtime(timezone.now()) - timedelta(minutes=10)
        r1 = GateAccessService.processar_leitura_catraca(
            self.aluno_geral_saldo.matricula,
            self.ponto.codigo,
            data_hora_customizada=antigo,
        )
        log = LogAcessoBandejao.objects.filter(estudante=self.aluno_geral_saldo).latest("id")

        with self.assertRaises(ValidationError):
            GateAccessService.estornar_acesso(log.pk, op, "Tentativa tardia", janela_minutos=5)

        estorno = GateAccessService.estornar_acesso(log.pk, adm, "Autorizado admin", janela_minutos=5)
        self.assertEqual(estorno.log_acesso_id, log.pk)

    def test_estado_ponto_nao_vaza_historico_para_anonimo(self):
        from django.test import Client
        client = Client()
        resp = client.get(f"/api/v1/portaria/estado/{self.ponto.codigo}/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertNotIn("contadores_hoje", data)

