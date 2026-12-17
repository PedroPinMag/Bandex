import json
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse

from core.constants import CategoriaEstudante, TipoRefeicao
from core.models import (
    Estudante,
    PontoDeEntrada,
    ConfiguracaoOperacional,
    LogAcessoBandejao,
    PerfilFuncionario,
)


class ViewsIntegrationTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.ponto = PontoDeEntrada.objects.create(codigo="catraca-teste", nome="Catraca Teste", ativo=True)
        self.config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        self.config.almoco_aberto = True
        self.config.save()

        self.estudante = Estudante.objects.create(
            matricula="00000000001",
            nome_completo="Aluno View Teste",
            categoria=CategoriaEstudante.BOLSISTA,
            saldo=Decimal("0.00"),
        )

        # Usuário Admin
        self.admin_user = User.objects.create_superuser(username="admin_test", password="123")
        self.admin_perfil = PerfilFuncionario.objects.create(
            user=self.admin_user,
            nome_completo="Admin Master",
            pode_acessar_catraca=True,
            pode_acessar_central=True,
            pode_acessar_admin=True,
            ativo=True,
        )

        # Usuário Operador de Catraca
        self.op_user = User.objects.create_user(username="op_test", password="123")
        self.op_perfil = PerfilFuncionario.objects.create(
            user=self.op_user,
            nome_completo="Operador Portaria",
            pode_acessar_catraca=True,
            pode_acessar_central=False,
            pode_acessar_admin=False,
            ativo=True,
        )

        # Usuário Caixa da Central
        self.caixa_user = User.objects.create_user(username="caixa_test", password="123")
        self.caixa_perfil = PerfilFuncionario.objects.create(
            user=self.caixa_user,
            nome_completo="Caixa Guichê",
            pode_acessar_catraca=False,
            pode_acessar_central=True,
            pode_acessar_admin=False,
            ativo=True,
        )

    def test_unauthenticated_redirects_to_login(self):
        # Acesso deslogado ao portal redireciona para login
        resp = self.client.get(reverse("core:portal"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("core:login"), resp.url)

        # Acesso deslogado ao operador redireciona para login
        resp_op = self.client.get(reverse("core:portaria_operador", kwargs={"codigo_ponto": "catraca-teste"}))
        self.assertEqual(resp_op.status_code, 302)

        # Visor do estudante é público (segunda tela de quiosque na catraca)
        resp_visor = self.client.get(reverse("core:portaria_visor", kwargs={"codigo_ponto": "catraca-teste"}))
        self.assertEqual(resp_visor.status_code, 200)

    def test_portal_view_rbac_filtering(self):
        # Operador de catraca: vê apenas Catraca no portal
        self.client.force_login(self.op_user)
        resp = self.client.get(reverse("core:portal"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Entrada no Bandejão")
        self.assertNotContains(resp, "Central de Créditos")
        self.assertNotContains(resp, "PAINEL ADMIN")

        # Caixa da central: vê apenas Central de Créditos no portal
        self.client.force_login(self.caixa_user)
        resp = self.client.get(reverse("core:portal"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "Entrada no Bandejão")
        self.assertContains(resp, "Central de Créditos")
        self.assertNotContains(resp, "PAINEL ADMIN")

        # Admin: vê todos os módulos
        self.client.force_login(self.admin_user)
        resp = self.client.get(reverse("core:portal"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Entrada no Bandejão")
        self.assertContains(resp, "Central de Créditos")
        self.assertContains(resp, "PAINEL ADMIN")

    def test_portaria_views_permission(self):
        self.client.force_login(self.op_user)

        # Seletor de pontos
        resp_seletor = self.client.get(reverse("core:portaria_seletor"))
        self.assertEqual(resp_seletor.status_code, 200)
        self.assertContains(resp_seletor, "catraca-teste")

        # Tela 1: Operador
        resp_op = self.client.get(reverse("core:portaria_operador", kwargs={"codigo_ponto": "catraca-teste"}))
        self.assertEqual(resp_op.status_code, 200)

        # Caixa tentando acessar operador deve ser bloqueado (302/403)
        self.client.force_login(self.caixa_user)
        resp_op_caixa = self.client.get(reverse("core:portaria_operador", kwargs={"codigo_ponto": "catraca-teste"}))
        self.assertIn(resp_op_caixa.status_code, [302, 403])

    def test_api_validar_entrada_post(self):
        payload = {
            "matricula": "00000000001",
            "ponto_codigo": "catraca-teste",
        }
        # Sem autenticação deve retornar 401 JSON
        resp_anon = self.client.post(
            reverse("core:api_validar_entrada"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp_anon.status_code, 401)

        # Usuário sem permissão de catraca deve retornar 403 JSON
        self.client.force_login(self.caixa_user)
        resp_forbidden = self.client.post(
            reverse("core:api_validar_entrada"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp_forbidden.status_code, 403)

        # Operador autorizado consegue validar
        self.client.force_login(self.op_user)
        resp = self.client.post(
            reverse("core:api_validar_entrada"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["acesso_liberado"])
        self.assertEqual(data["estudante"]["matricula"], "00000000001")

        # Visor público (sem login) não expõe matrícula nem saldo anterior
        self.client.logout()
        resp_estado = self.client.get(reverse("core:api_estado_ponto", kwargs={"codigo_ponto": "catraca-teste"}))
        self.assertEqual(resp_estado.status_code, 200)
        payload_publico = resp_estado.json()["ponto"]["ultimo_evento_payload"]
        self.assertNotIn("matricula", payload_publico["estudante"])
        self.assertNotIn("saldo_anterior", payload_publico["financeiro"])

    def test_api_consultar_estudante_rbac_e_csrf(self):
        # Operador de catraca (sem permissão da Central) não pode consultar estudante na API da Central
        self.client.force_login(self.op_user)
        resp_forbidden = self.client.get(
            reverse("core:api_consultar_estudante", kwargs={"matricula": "00000000001"})
        )
        self.assertEqual(resp_forbidden.status_code, 403)

        # Caixa da central pode consultar
        self.client.force_login(self.caixa_user)
        resp_ok = self.client.get(
            reverse("core:api_consultar_estudante", kwargs={"matricula": "00000000001"})
        )
        self.assertEqual(resp_ok.status_code, 200)

        # CSRF ativo nas APIs de mutação (sem token deve retornar 403)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.op_user)
        resp_no_csrf = csrf_client.post(
            reverse("core:api_validar_entrada"),
            data=json.dumps({"matricula": "00000000001", "ponto_codigo": "catraca-teste"}),
            content_type="application/json",
        )
        self.assertEqual(resp_no_csrf.status_code, 403)

    def test_central_hub_e_recarga_api(self):
        self.client.force_login(self.caixa_user)

        # Hub da Central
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

    def test_admin_dashboard_e_gestao(self):
        self.client.force_login(self.admin_user)

        # Dashboard Live
        resp_dash = self.client.get(reverse("core:admin_dashboard"))
        self.assertEqual(resp_dash.status_code, 200)

        # Live metrics
        resp_metrics = self.client.get(reverse("core:api_live_metrics"))
        self.assertEqual(resp_metrics.status_code, 200)
        data = resp_metrics.json()
        self.assertIn("totais", data)
        self.assertIn("por_turno", data)

        # Gestão de Funcionários
        resp_func = self.client.get(reverse("core:admin_funcionarios"))
        self.assertEqual(resp_func.status_code, 200)
        self.assertContains(resp_func, "Operador Portaria")

        # Gestão de Pontos de Entrada / Catracas
        resp_pontos = self.client.get(reverse("core:admin_pontos"))
        self.assertEqual(resp_pontos.status_code, 200)
        self.assertContains(resp_pontos, "Catraca Teste")

    def test_super_log_e_exportacao_csv(self):
        self.client.force_login(self.admin_user)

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

    def test_api_buscar_estudantes_incremental(self):
        Estudante.objects.create(
            matricula="00000000002",
            nome_completo="Segundo Aluno Busca",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("15.50"),
        )
        url = reverse("core:api_buscar_estudantes")

        # Sem permissão da Central -> 403 JSON
        self.client.force_login(self.op_user)
        resp_forbidden = self.client.get(url, {"q": "00000"})
        self.assertEqual(resp_forbidden.status_code, 403)

        # Caixa da Central -> busca parcial retorna ambos (unico=False)
        self.client.force_login(self.caixa_user)
        resp_multi = self.client.get(url, {"q": "0000000000"})
        self.assertEqual(resp_multi.status_code, 200)
        data_multi = resp_multi.json()
        self.assertEqual(data_multi["total"], 2)
        self.assertFalse(data_multi["unico"])

        # Busca afunilada para 1 matrícula -> unico=True com todos os dados
        resp_unico = self.client.get(url, {"q": "00000000002"})
        self.assertEqual(resp_unico.status_code, 200)
        data_unico = resp_unico.json()
        self.assertEqual(data_unico["total"], 1)
        self.assertTrue(data_unico["unico"])
        est = data_unico["estudantes"][0]
        self.assertEqual(est["matricula"], "00000000002")
        self.assertEqual(est["nome_completo"], "Segundo Aluno Busca")
        self.assertEqual(est["saldo"], "15.50")
        self.assertIn("cartao_qr_url", est)
        self.assertIn("editar_url", est)
