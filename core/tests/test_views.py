import json
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse

from core.constants import CategoriaEstudante, TipoRefeicao
from core.models import Estudante, PontoDeEntrada, ConfiguracaoOperacional, LogAcessoBandejao


class ViewsIntegrationTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.ponto = PontoDeEntrada.objects.create(codigo="catraca-teste", nome="Catraca Teste")
        self.config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        self.config.almoco_aberto = True
        self.config.save()

        self.estudante = Estudante.objects.create(
            matricula="00000000001",
            nome_completo="Aluno View Teste",
            categoria=CategoriaEstudante.BOLSISTA,
            saldo=Decimal("0.00"),
        )

    def test_portal_view(self):
        resp = self.client.get(reverse("core:portal"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Bandex")

    def test_portaria_views(self):
        # Seletor de pontos
        resp_seletor = self.client.get(reverse("core:portaria_seletor"))
        self.assertEqual(resp_seletor.status_code, 200)
        self.assertContains(resp_seletor, "catraca-teste")

        # Tela 1: Operador
        resp_op = self.client.get(reverse("core:portaria_operador", kwargs={"codigo_ponto": "catraca-teste"}))
        self.assertEqual(resp_op.status_code, 200)

        # Tela 2: Monitor do Estudante
        resp_visor = self.client.get(reverse("core:portaria_visor", kwargs={"codigo_ponto": "catraca-teste"}))
        self.assertEqual(resp_visor.status_code, 200)

    def test_api_validar_entrada_post(self):
        payload = {
            "matricula": "00000000001",
            "ponto_codigo": "catraca-teste",
        }
        resp = self.client.post(
            reverse("core:api_validar_entrada"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["acesso_liberado"])
        self.assertEqual(data["estudante"]["matricula"], "00000000001")

    def test_central_hub_e_recarga_api(self):
        # Hub
        resp_hub = self.client.get(reverse("core:central_hub"))
        self.assertEqual(resp_hub.status_code, 200)
        self.assertContains(resp_hub, "00000000001")

        # Recarga API
        payload = {
            "matricula": "00000000001",
            "valor": "25.00",
            "codigo_documento": "COMPROVANTE-GRU-999",
        }
        resp_recarga = self.client.post(
            reverse("core:api_recarga_saldo"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp_recarga.status_code, 200)
        data = resp_recarga.json()
        self.assertTrue(data["sucesso"])
        self.assertEqual(data["saldo_atual"], "25.00")

    def test_admin_dashboard_e_live_metrics(self):
        resp_dash = self.client.get(reverse("core:admin_dashboard"))
        self.assertEqual(resp_dash.status_code, 200)

        resp_metrics = self.client.get(reverse("core:api_live_metrics"))
        self.assertEqual(resp_metrics.status_code, 200)
        data = resp_metrics.json()
        self.assertIn("totais", data)
        self.assertIn("por_turno", data)

    def test_super_log_e_exportacao_csv(self):
        # Gera 1 log
        self.client.post(
            reverse("core:api_validar_entrada"),
            data=json.dumps({"matricula": "00000000001", "ponto_codigo": "catraca-teste"}),
            content_type="application/json",
        )

        resp_log = self.client.get(reverse("core:admin_super_log"))
        self.assertEqual(resp_log.status_code, 200)

        resp_csv = self.client.get(reverse("core:exportar_super_log_csv"))
        self.assertEqual(resp_csv.status_code, 200)
        self.assertEqual(resp_csv["Content-Type"], "text/csv; charset=utf-8")
        content = b"".join(resp_csv.streaming_content).decode("utf-8")
        self.assertIn("ID_LOG", content)
        self.assertIn("00000000001", content)
