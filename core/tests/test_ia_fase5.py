import io
import json
from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse

from core.constants import CategoriaInsumo, TipoComponenteCardapio, TipoRefeicao, UnidadeBaseInsumo
from core.models import (
    CardapioRefeicao,
    ComponenteCardapio,
    ComponenteIngrediente,
    Insumo,
    PerfilFuncionario,
)
from core.services.procurement_service import ProcurementService


class Fase5ProcurementTests(TestCase):
    def setUp(self):
        # Usuário Admin/Nutricionista
        self.user = User.objects.create_user(
            username="nutricionista_compras",
            password="password123",
            is_staff=True,
        )
        PerfilFuncionario.objects.create(
            user=self.user,
            nome_completo="Nutricionista de Compras",
            pode_acessar_admin=True,
        )
        self.client = Client()
        self.client.login(username="nutricionista_compras", password="password123")

        # Insumos de Almoxarifado
        self.insumo_frango = Insumo.objects.create(
            codigo_sku="TEST-INS-FRANGO",
            nome="Peito de Frango Teste",
            categoria=CategoriaInsumo.CARNES_AVES,
            unidade_base=UnidadeBaseInsumo.KG,
            fator_correcao=Decimal("1.080"),
            custo_unitario=Decimal("22.0000"),
            estoque_atual=Decimal("50.000"),
            estoque_minimo=Decimal("30.000"),
        )
        self.insumo_arroz = Insumo.objects.create(
            codigo_sku="TEST-INS-ARROZ",
            nome="Arroz Agulhinha Teste",
            categoria=CategoriaInsumo.GRAOS_CEREAIS,
            unidade_base=UnidadeBaseInsumo.KG,
            fator_correcao=Decimal("1.000"),
            custo_unitario=Decimal("5.5000"),
            estoque_atual=Decimal("200.000"),
            estoque_minimo=Decimal("100.000"),
        )
        self.insumo_soja = Insumo.objects.create(
            codigo_sku="TEST-INS-SOJA",
            nome="Proteína de Soja Teste",
            categoria=CategoriaInsumo.VEGETAL_PROTEINA,
            unidade_base=UnidadeBaseInsumo.KG,
            fator_correcao=Decimal("1.000"),
            custo_unitario=Decimal("14.0000"),
            estoque_atual=Decimal("20.000"),
            estoque_minimo=Decimal("10.000"),
        )

        # Componentes Culinários com FTP
        self.prato_frango = ComponenteCardapio.objects.create(
            nome="Frango Grelhado Teste",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Aves (Frango)",
            valor_energetico_kcal=Decimal("220.00"),
        )
        ComponenteIngrediente.objects.create(
            componente=self.prato_frango,
            insumo=self.insumo_frango,
            quantidade_liquida_porcao=Decimal("0.1200"),  # 120g
        )

        self.prato_vegano = ComponenteCardapio.objects.create(
            nome="Soja ao Molho Teste",
            tipo=TipoComponenteCardapio.VEGANO,
            categoria_proteica="Proteína Vegetal",
            valor_energetico_kcal=Decimal("160.00"),
        )
        ComponenteIngrediente.objects.create(
            componente=self.prato_vegano,
            insumo=self.insumo_soja,
            quantidade_liquida_porcao=Decimal("0.0800"),  # 80g
        )

        self.prato_arroz = ComponenteCardapio.objects.create(
            nome="Arroz Branco Teste",
            tipo=TipoComponenteCardapio.ACOMPANHAMENTO,
            valor_energetico_kcal=Decimal("150.00"),
        )
        ComponenteIngrediente.objects.create(
            componente=self.prato_arroz,
            insumo=self.insumo_arroz,
            quantidade_liquida_porcao=Decimal("0.0600"),  # 60g
        )

        self.prato_guarn = ComponenteCardapio.objects.create(
            nome="Purê Teste",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("140.00"),
        )

        # Cardápio oficial cadastrado
        self.data_cardapio = date(2026, 12, 5)
        self.cardapio = CardapioRefeicao.objects.create(
            data_refeicao=self.data_cardapio,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.prato_frango,
            opcao_vegana=self.prato_vegano,
            guarnicao=self.prato_guarn,
        )
        self.cardapio.acompanhamentos.add(self.prato_arroz)

    def test_calculo_ordem_compras_formulas_alimentos(self):
        resultado = ProcurementService.calcular_ordem_compras(
            data_inicio=self.data_cardapio,
            data_fim=self.data_cardapio,
            margem_seguranca=0.04,
            split_proteina_animal=0.88,
            usar_p85=True,
        )

        self.assertIn("totais", resultado)
        self.assertEqual(resultado["totais"]["total_refeicoes_planejadas"], 1)
        self.assertGreater(resultado["totais"]["total_comensais_previstos"], 0)

        # Localiza o item do frango no resultado
        item_frango = next((i for i in resultado["itens"] if i["codigo_sku"] == "TEST-INS-FRANGO"), None)
        self.assertIsNotNone(item_frango)

        # Validações das fórmulas:
        # Demanda com margem = Demanda Bruta * 1.04
        self.assertAlmostEqual(
            item_frango["demanda_com_margem"],
            round(item_frango["demanda_bruta"] * 1.04, 3),
            places=2,
        )
        # Necessidade líquida esperada = DemandaComMargem + EstMin - EstAtual
        necessidade_esperada = max(0.0, round(item_frango["demanda_com_margem"] + 30.0 - 50.0, 3))
        self.assertAlmostEqual(item_frango["qtd_a_comprar"], necessidade_esperada, places=2)

        # Custo total = Qtd * Custo unitário
        self.assertAlmostEqual(
            item_frango["custo_total"],
            round(item_frango["qtd_a_comprar"] * 22.0, 2),
            places=2,
        )

    def test_split_animal_vs_vegano(self):
        resultado = ProcurementService.calcular_ordem_compras(
            data_inicio=self.data_cardapio,
            data_fim=self.data_cardapio,
            split_proteina_animal=0.88,
        )
        totais_comensais = resultado["totais"]["total_comensais_previstos"]
        esperado_animal = int(round(totais_comensais * 0.88))
        esperado_vegano = totais_comensais - esperado_animal

        item_frango = next(i for i in resultado["itens"] if i["codigo_sku"] == "TEST-INS-FRANGO")
        item_soja = next(i for i in resultado["itens"] if i["codigo_sku"] == "TEST-INS-SOJA")

        # Demanda bruta frango = esperado_animal * (0.120 * 1.080)
        pbp_frango = 0.120 * 1.080
        self.assertAlmostEqual(item_frango["demanda_bruta"], round(esperado_animal * pbp_frango, 3), delta=0.5)

        # Demanda bruta soja = esperado_vegano * (0.080 * 1.000)
        pbp_soja = 0.080 * 1.000
        self.assertAlmostEqual(item_soja["demanda_bruta"], round(esperado_vegano * pbp_soja, 3), delta=0.5)

    def test_atualizar_estoque_fisico(self):
        insumo = ProcurementService.atualizar_estoque_fisico(self.insumo_frango.pk, 85.5)
        self.assertEqual(float(insumo.estoque_atual), 85.5)
        self.insumo_frango.refresh_from_db()
        self.assertEqual(float(self.insumo_frango.estoque_atual), 85.5)

    def test_gerar_planilha_excel_openpyxl(self):
        resultado = ProcurementService.calcular_ordem_compras(
            data_inicio=self.data_cardapio,
            data_fim=self.data_cardapio,
        )
        excel_buf = ProcurementService.gerar_planilha_excel(resultado)
        self.assertIsInstance(excel_buf, io.BytesIO)
        self.assertGreater(len(excel_buf.getvalue()), 4000)

    def test_gerar_documento_pdf_reportlab(self):
        resultado = ProcurementService.calcular_ordem_compras(
            data_inicio=self.data_cardapio,
            data_fim=self.data_cardapio,
        )
        pdf_buf = ProcurementService.gerar_documento_pdf(resultado)
        self.assertIsInstance(pdf_buf, io.BytesIO)
        pdf_bytes = pdf_buf.getvalue()
        self.assertGreater(len(pdf_bytes), 1000)
        # Assinatura de arquivo PDF
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    def test_view_procurement_dashboard_get(self):
        url = reverse("core:admin_compras")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Gestão de Compras & Suprimentos")
        self.assertContains(response, "Fase 5 Oficial")

    def test_api_compras_calcular_post(self):
        url = reverse("core:api_compras_calcular")
        payload = {
            "data_inicio": "2026-12-05",
            "data_fim": "2026-12-05",
            "margem_seguranca": 0.05,
            "split_proteina_animal": 0.90,
            "usar_p85": True,
        }
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["sucesso"])
        self.assertIn("dados", data)

    def test_api_atualizar_estoque_post(self):
        url = reverse("core:api_compras_atualizar_estoque")
        payload = {
            "insumo_id": self.insumo_arroz.pk,
            "novo_estoque": 250.0,
        }
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["sucesso"])
        self.assertEqual(data["estoque_atual"], 250.0)

    def test_exportar_excel_view(self):
        url = reverse("core:admin_compras_exportar_excel")
        response = self.client.get(url, {"data_inicio": "2026-12-05", "data_fim": "2026-12-05"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn("attachment; filename=", response["Content-Disposition"])

    def test_exportar_pdf_view(self):
        url = reverse("core:admin_compras_exportar_pdf")
        response = self.client.get(url, {"data_inicio": "2026-12-05", "data_fim": "2026-12-05"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment; filename=", response["Content-Disposition"])
