from datetime import timedelta

from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone

from core.constants import TipoComponenteCardapio, TipoRefeicao
from core.models import ComponenteCardapio, Estudante
from core.services.menu_service import MenuService


class PublicMenuTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.hoje = timezone.localdate()
        self.prot = ComponenteCardapio.objects.create(
            nome="Frango Assado Público",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=260,
            ingredientes="120g de frango",
        )
        self.veg = ComponenteCardapio.objects.create(
            nome="Lentilha Vegana Pública",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=210,
            ingredientes="80g de lentilha",
        )
        self.guarn = ComponenteCardapio.objects.create(
            nome="Purê de Batata Público",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=150,
            ingredientes="100g de batata",
        )
        MenuService.salvar_ou_atualizar_cardapio(
            self.hoje, TipoRefeicao.ALMOCO, self.prot, self.veg, self.guarn, [], []
        )

    def test_cardapio_publico_acessivel_sem_login_html_e_json(self):
        resp_html = self.client.get("/cardapio/")
        self.assertEqual(resp_html.status_code, 200)
        self.assertContains(resp_html, "Frango Assado Público")
        self.assertContains(resp_html, "Lentilha Vegana Pública")

        resp_json = self.client.get("/api/v1/publico/cardapio-semana/")
        self.assertEqual(resp_json.status_code, 200)
        payload = resp_json.json()
        self.assertEqual(len(payload["dias"]), 7)

    def test_clamp_datas_extremas_impede_scraping(self):
        resp_antigo = self.client.get("/cardapio/?semana=1990-01-01")
        self.assertEqual(resp_antigo.status_code, 200)
        self.assertContains(resp_antigo, "±30 dias")

        resp_futuro = self.client.get("/cardapio/?semana=2099-01-01")
        self.assertEqual(resp_futuro.status_code, 200)
        self.assertContains(resp_futuro, "±30 dias")

        resp_invalido = self.client.get("/cardapio/?semana=invalido")
        self.assertEqual(resp_invalido.status_code, 200)

    def test_resposta_publica_nao_expoe_pii(self):
        Estudante.objects.create(matricula="999888777", nome_completo="Aluno Secreto PII")
        resp_html = self.client.get("/cardapio/")
        self.assertNotContains(resp_html, "999888777")
        self.assertNotContains(resp_html, "Aluno Secreto PII")

        resp_json = self.client.get("/api/v1/publico/cardapio-semana/")
        self.assertNotIn("999888777", resp_json.content.decode("utf-8"))
        self.assertNotIn("Aluno Secreto PII", resp_json.content.decode("utf-8"))

    def test_invalidacao_cache_ao_salvar_cardapio(self):
        resp1 = self.client.get("/api/v1/publico/cardapio-semana/")
        self.assertEqual(resp1.status_code, 200)
        self.assertNotIn("Bife Novo Cache", resp1.content.decode("utf-8"))

        nova_prot = ComponenteCardapio.objects.create(
            nome="Bife Novo Cache",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=290,
        )
        MenuService.salvar_ou_atualizar_cardapio(
            self.hoje, TipoRefeicao.JANTAR, nova_prot, self.veg, self.guarn, [], []
        )

        resp2 = self.client.get("/api/v1/publico/cardapio-semana/")
        self.assertEqual(resp2.status_code, 200)
        self.assertIn("Bife Novo Cache", resp2.content.decode("utf-8"))
