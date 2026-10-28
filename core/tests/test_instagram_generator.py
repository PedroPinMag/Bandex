import io
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from PIL import Image

from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from core.constants import TipoRefeicao, TipoComponenteCardapio
from core.models import (
    CardapioRefeicao,
    ComponenteCardapio,
    PerfilFuncionario,
)
from core.services.instagram_menu_service import InstagramMenuService


class InstagramGeneratorTestCase(TestCase):
    def setUp(self):
        self.client = Client()

        # Admin user
        self.admin = User.objects.create_superuser(username="admin_insta", password="123")
        PerfilFuncionario.objects.create(
            user=self.admin,
            nome_completo="Gerente de Marketing RU",
            pode_acessar_admin=True,
            ativo=True,
        )

        # Basic components
        self.proteina = ComponenteCardapio.objects.create(
            nome="Picadinho de Carne",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=Decimal("290.00"),
        )
        self.vegano = ComponenteCardapio.objects.create(
            nome="Feijão Branco com Legumes",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=Decimal("210.00"),
        )
        self.guarnicao = ComponenteCardapio.objects.create(
            nome="Farofa de Milho",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("160.00"),
        )

    def test_gerar_cardapios_semana_falsos(self):
        """
        Verifica se a geração de dados falsos cria 14 refeições para a semana (Almoço e Jantar para 7 dias).
        """
        segunda = date(2026, 11, 2)
        cardapios = InstagramMenuService.gerar_cardapios_semana_falsos(segunda)
        self.assertEqual(len(cardapios), 14)
        self.assertEqual(CardapioRefeicao.objects.filter(data_refeicao__gte=segunda).count(), 14)

        # Checa se segunda-feira tem Almoço e Jantar
        almoco = CardapioRefeicao.objects.filter(data_refeicao=segunda, tipo_refeicao=TipoRefeicao.ALMOCO).first()
        jantar = CardapioRefeicao.objects.filter(data_refeicao=segunda, tipo_refeicao=TipoRefeicao.JANTAR).first()
        self.assertIsNotNone(almoco)
        self.assertIsNotNone(jantar)
        self.assertTrue(almoco.calorias_totais > 0)
        self.assertTrue(jantar.calorias_totais > 0)

    def test_gerar_imagem_cardapio_dia(self):
        """
        Verifica se a imagem gerada possui exatamente as dimensões 1080x1350 (4:5 Portrait Feed).
        """
        segunda = date(2026, 11, 2)
        InstagramMenuService.gerar_cardapios_semana_falsos(segunda)

        img = InstagramMenuService.gerar_imagem_cardapio_dia(segunda)
        self.assertIsInstance(img, Image.Image)
        self.assertEqual(img.size, (1080, 1350))
        self.assertEqual(img.mode, "RGB")

    def test_gerar_zip_semana(self):
        """
        Verifica se o ZIP gerado contém 7 imagens PNG com os dias da semana.
        """
        segunda = date(2026, 11, 2)
        InstagramMenuService.gerar_cardapios_semana_falsos(segunda)

        zip_bytes = InstagramMenuService.gerar_zip_semana(segunda)
        self.assertTrue(len(zip_bytes) > 0)

        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as z:
            nomes = z.namelist()
            self.assertEqual(len(nomes), 7)
            self.assertTrue(any("segunda" in n for n in nomes))
            self.assertTrue(any("domingo" in n for n in nomes))

    def test_views_instagram_endpoints(self):
        """
        Testa as views HTTP: visualizador web, stream de imagem PNG e download de ZIP.
        """
        self.client.force_login(self.admin)
        segunda = date(2026, 11, 2)
        InstagramMenuService.gerar_cardapios_semana_falsos(segunda)

        # 1. Página web do gerador
        resp_web = self.client.get(reverse("core:admin_instagram_generator") + f"?semana={segunda}&data={segunda}")
        self.assertEqual(resp_web.status_code, 200)
        self.assertContains(resp_web, "Gerador Automático de Artes para o Instagram")

        # 2. Imagem direta PNG
        resp_img = self.client.get(reverse("core:admin_instagram_imagem") + f"?data={segunda}")
        self.assertEqual(resp_img.status_code, 200)
        self.assertEqual(resp_img["Content-Type"], "image/png")
        self.assertTrue(len(resp_img.content) > 1000)

        # 3. Download do ZIP
        resp_zip = self.client.get(reverse("core:admin_instagram_zip") + f"?data_inicio={segunda}")
        self.assertEqual(resp_zip.status_code, 200)
        self.assertEqual(resp_zip["Content-Type"], "application/zip")
        self.assertTrue(len(resp_zip.content) > 5000)

    def test_api_seed_semana(self):
        """
        Testa o endpoint de geração sob demanda via POST JSON.
        """
        self.client.force_login(self.admin)
        segunda = date(2026, 11, 16)
        resp = self.client.post(
            reverse("core:api_instagram_seed_semana"),
            data='{"semana": "2026-11-16"}',
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["sucesso"])
        self.assertEqual(data["total_refeicoes"], 14)
