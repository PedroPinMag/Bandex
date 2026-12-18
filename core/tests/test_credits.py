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

    def _criar_operador(self, username="op_estorno_fin"):
        from django.contrib.auth import get_user_model
        from core.models import PerfilFuncionario
        User = get_user_model()
        user, _ = User.objects.get_or_create(username=username)
        if not user.has_usable_password():
            user.set_password("OpPassword!2026")
            user.save()
        PerfilFuncionario.objects.get_or_create(
            user=user,
            defaults={"nome_completo": "Op Central", "pode_acessar_central": True, "ativo": True},
        )
        return user

    def test_estorno_recarga_sucesso_atualiza_saldo_e_cria_ajuste_positivo(self):
        from core.constants import TipoTransacao
        from core.models import Estudante

        op = self._criar_operador()
        aluno = Estudante.objects.create(matricula="777111", nome_completo="Aluno Estorno", saldo=Decimal("0.00"))
        _, recarga = CreditService.adicionar_saldo("777111", Decimal("20.00"), "GRU-EST-1", operador=op)
        aluno_atualizado, estorno = CreditService.estornar_transacao(recarga.pk, op, "Valor digitado errado")

        self.assertEqual(aluno_atualizado.saldo, Decimal("0.00"))
        self.assertEqual(estorno.tipo, TipoTransacao.AJUSTE_ESTORNO)
        self.assertEqual(estorno.valor, Decimal("20.00"))
        self.assertEqual(estorno.saldo_anterior, Decimal("20.00"))
        self.assertEqual(estorno.saldo_posterior, Decimal("0.00"))
        self.assertEqual(estorno.transacao_origem_id, recarga.pk)

    def test_estorno_recarga_bloqueado_quando_saldo_insuficiente_e_duplo_estorno(self):
        from django.core.exceptions import ValidationError
        from core.models import Estudante

        op = self._criar_operador("op_estorno_insuf")
        aluno = Estudante.objects.create(matricula="777222", nome_completo="Aluno Saldo Insuf", saldo=Decimal("0.00"))
        _, recarga = CreditService.adicionar_saldo("777222", Decimal("20.00"), "GRU-EST-2", operador=op)
        Estudante.objects.filter(pk=aluno.pk).update(saldo=Decimal("5.00"))

        with self.assertRaises(ValidationError):
            CreditService.estornar_transacao(recarga.pk, op, "Saldo já gasto")

        Estudante.objects.filter(pk=aluno.pk).update(saldo=Decimal("20.00"))
        CreditService.estornar_transacao(recarga.pk, op, "Primeiro estorno")
        with self.assertRaises(ValidationError):
            CreditService.estornar_transacao(recarga.pk, op, "Segundo estorno")

    def test_endpoint_estorno_bloqueia_operador_central_com_403_e_permite_admin(self):
        import json
        from django.contrib.auth import get_user_model
        from django.test import Client
        from core.models import Estudante, PerfilFuncionario

        User = get_user_model()
        op = self._criar_operador("op_estorno_403")
        Estudante.objects.create(matricula="777333", nome_completo="Aluno RBAC Estorno")
        _, recarga = CreditService.adicionar_saldo("777333", Decimal("15.00"), "GRU-EST-3", operador=op)

        c = Client()
        c.force_login(op)
        resp_403 = c.post(
            "/api/v1/central/estorno/",
            data=json.dumps({"transacao_id": recarga.pk, "motivo": "Tentativa operador"}),
            content_type="application/json",
        )
        self.assertEqual(resp_403.status_code, 403)

        adm = User.objects.create_user(username="adm_est_fin", password="AdmPassword!2026")
        PerfilFuncionario.objects.create(user=adm, nome_completo="Adm Fin", pode_acessar_admin=True, ativo=True)
        c.force_login(adm)
        resp_200 = c.post(
            "/api/v1/central/estorno/",
            data=json.dumps({"transacao_id": recarga.pk, "motivo": "Estorno autorizado"}),
            content_type="application/json",
        )
        self.assertEqual(resp_200.status_code, 200)
        self.assertTrue(resp_200.json()["sucesso"])

    def test_extrato_estudante_e_fechamento_caixa_csv_sanitizado(self):
        from django.test import Client
        from core.models import Estudante

        op = self._criar_operador("op_estorno_csv")
        aluno = Estudante.objects.create(matricula="000777444", nome_completo="=CMD() Estudante")
        CreditService.adicionar_saldo("000777444", Decimal("10.00"), "=SUM(A1)", operador=op)

        c = Client()
        c.force_login(op)
        resp_ext = c.get(f"/api/v1/central/estudante/{aluno.pk}/extrato/")
        self.assertEqual(resp_ext.status_code, 200)
        self.assertEqual(len(resp_ext.json()["transacoes"]), 1)

        resp_csv = c.get("/central/fechamento/exportar-csv/")
        self.assertEqual(resp_csv.status_code, 200)
        csv_text = resp_csv.content.decode("utf-8")
        self.assertIn("'000777444'", csv_text)
        self.assertIn("'=CMD() Estudante", csv_text)
