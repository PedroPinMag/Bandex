from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase

from core.constants import CategoriaEstudante, TipoTransacao
from core.models import Estudante, TransacaoFinanceira
from core.services.credit_service import CreditService


class CreditServiceTestCase(TestCase):
    def setUp(self):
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
        with self.assertRaises(ValidationError):
            CreditService.adicionar_saldo(
                matricula="500",
                valor=Decimal("0.00"),
                codigo_documento="DOC-123",
            )
        with self.assertRaises(ValidationError):
            CreditService.adicionar_saldo(
                matricula="500",
                valor=Decimal("-5.00"),
                codigo_documento="DOC-123",
            )

    def test_geracao_qrcode_cartao_base64(self):
        qr_b64 = CreditService.gerar_qrcode_cartao_base64("00000000001")
        self.assertTrue(qr_b64.startswith("data:image/png;base64,"))
