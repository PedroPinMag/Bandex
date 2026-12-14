from decimal import Decimal
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse

from core.constants import CategoriaEstudante, TipoTransacao
from core.models import Estudante, TransacaoFinanceira, PerfilFuncionario
from core.services.credit_service import CreditService


class CreditServiceTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.estudante = Estudante.objects.create(
            matricula="500",
            nome_completo="Aluno Recarga",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("5.00"),
        )

    def test_recarga_sucesso_com_codigo_documento(self):
        estudante, transacao = CreditService.adicionar_saldo(
            matricula="500",
            valor=Decimal("14.50"),
            codigo_documento="DOC-GRU-12345",
        )
        self.assertEqual(estudante.saldo, Decimal("19.50"))
        self.assertEqual(transacao.tipo, TipoTransacao.RECARGA)
        self.assertEqual(transacao.valor, Decimal("14.50"))
        self.assertEqual(transacao.saldo_anterior, Decimal("5.00"))
        self.assertEqual(transacao.saldo_posterior, Decimal("19.50"))
        self.assertEqual(transacao.codigo_documento, "DOC-GRU-12345")

    def test_recarga_falha_sem_codigo_documento(self):
        with self.assertRaises(ValidationError):
            CreditService.adicionar_saldo(
                matricula="500",
                valor=Decimal("10.00"),
                codigo_documento="",
            )
        with self.assertRaises(ValidationError):
            CreditService.adicionar_saldo(
                matricula="500",
                valor=Decimal("10.00"),
                codigo_documento="   ",
            )

    def test_recarga_falha_valor_invalido(self):
        for valor_invalido in [Decimal("0.00"), Decimal("-5.00"), Decimal("NaN"), Decimal("Infinity")]:
            with self.assertRaises(ValidationError):
                CreditService.adicionar_saldo(
                    matricula="500",
                    valor=valor_invalido,
                    codigo_documento="DOC-123",
                )

    def test_recarga_impede_duplicidade_codigo_documento(self):
        CreditService.adicionar_saldo(
            matricula="500",
            valor=Decimal("10.00"),
            codigo_documento="DOC-UNICO-777",
        )
        with self.assertRaises(ValidationError):
            CreditService.adicionar_saldo(
                matricula="500",
                valor=Decimal("10.00"),
                codigo_documento="DOC-UNICO-777",
            )

    def test_foto_base64_rejeita_conteudo_nao_imagem(self):
        import base64
        payload_falso = "data:image/jpeg;base64," + base64.b64encode(b"nao-e-uma-imagem").decode("ascii")
        with self.assertRaises(ValidationError):
            CreditService.processar_foto_base64(payload_falso, "500")

    def test_geracao_qrcode_cartao_base64(self):
        qr_b64 = CreditService.gerar_qrcode_cartao_base64("00000000001")
        self.assertTrue(qr_b64.startswith("data:image/png;base64,"))
        with self.assertRaises(ValidationError):
            CreditService.gerar_qrcode_cartao_base64("00000000001\n")

    def test_carteirinha_termica_80mm_view(self):
        user = User.objects.create_user(username="caixa_termica", password="123")
        PerfilFuncionario.objects.create(
            user=user,
            nome_completo="Operador Caixa",
            pode_acessar_central=True,
            ativo=True,
        )
        self.client.force_login(user)
        url = reverse("core:cartao_qr", kwargs={"pk": self.estudante.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "80mm")
        self.assertContains(resp, "BANDEX")
        self.assertContains(resp, "RESTAURANTE UNIVERSITÁRIO")
        self.assertContains(resp, "CARTEIRINHA DO ESTUDANTE")
        self.assertContains(resp, "MATRÍCULA EXATA")
        self.assertContains(resp, "500")
        self.assertContains(resp, "CORTE AQUI")
        self.assertIn("qr_base64", resp.context)
        self.assertIn("data_emissao", resp.context)
