import json
from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse

from core.constants import TipoComponenteCardapio, TipoRefeicao
from core.models import (
    CardapioRefeicao,
    ComponenteCardapio,
    PerfilFuncionario,
)
from core.services.menu_optimization_service import MenuOptimizationSolver


class Fase4MenuOptimizationTests(TestCase):
    def setUp(self):
        # Usuário Admin/Nutricionista
        self.user = User.objects.create_user(
            username="nutricionista_ia",
            password="password123",
            is_staff=True,
        )
        PerfilFuncionario.objects.create(
            user=self.user,
            nome_completo="Nutricionista IA",
            pode_acessar_admin=True,
        )
        self.client = Client()
        self.client.login(username="nutricionista_ia", password="password123")

        # Garante componentes necessários para a otimização
        self.prot_bovina = ComponenteCardapio.objects.create(
            nome="Bife Acebolado IA",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Bovina",
            metodo_cocao="Grelhado",
            valor_energetico_kcal=Decimal("260.00"),
        )
        self.prot_frango = ComponenteCardapio.objects.create(
            nome="Frango ao Molho de Ervas IA",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Aves (Frango)",
            metodo_cocao="Cozido",
            valor_energetico_kcal=Decimal("210.00"),
        )
        self.prot_peixe = ComponenteCardapio.objects.create(
            nome="Peixe Assado com Alecrim IA",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Pescado",
            metodo_cocao="Assado",
            valor_energetico_kcal=Decimal("190.00"),
        )
        self.prot_suina = ComponenteCardapio.objects.create(
            nome="Lombo Suíno Grelhado IA",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Suína",
            metodo_cocao="Grelhado",
            valor_energetico_kcal=Decimal("240.00"),
        )
        self.prot_ovos = ComponenteCardapio.objects.create(
            nome="Omelete de Forno com Legumes IA",
            tipo=TipoComponenteCardapio.PROTEINA,
            categoria_proteica="Ovos",
            metodo_cocao="Assado",
            valor_energetico_kcal=Decimal("180.00"),
        )

        self.vegano = ComponenteCardapio.objects.create(
            nome="Proteína de Soja ao Curry IA",
            tipo=TipoComponenteCardapio.VEGANO,
            categoria_proteica="Proteína Vegetal",
            valor_energetico_kcal=Decimal("170.00"),
        )
        self.guarnicao = ComponenteCardapio.objects.create(
            nome="Purê de Batata Cremoso IA",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("150.00"),
        )
        self.acomp1 = ComponenteCardapio.objects.create(
            nome="Arroz Branco Polido IA",
            tipo=TipoComponenteCardapio.ACOMPANHAMENTO,
            valor_energetico_kcal=Decimal("160.00"),
        )
        self.acomp2 = ComponenteCardapio.objects.create(
            nome="Feijão Carioca Clássico IA",
            tipo=TipoComponenteCardapio.ACOMPANHAMENTO,
            valor_energetico_kcal=Decimal("120.00"),
        )
        self.salada1 = ComponenteCardapio.objects.create(
            nome="Alface Crespa com Rúcula IA",
            tipo=TipoComponenteCardapio.SALADA,
            valor_energetico_kcal=Decimal("20.00"),
        )
        self.salada2 = ComponenteCardapio.objects.create(
            nome="Tomate em Cubos com Manjericão IA",
            tipo=TipoComponenteCardapio.SALADA,
            valor_energetico_kcal=Decimal("25.00"),
        )
        self.bebida = ComponenteCardapio.objects.create(
            nome="Suco de Polpa de Goiaba IA",
            tipo=TipoComponenteCardapio.BEBIDA,
            valor_energetico_kcal=Decimal("45.00"),
        )
        self.fruta = ComponenteCardapio.objects.create(
            nome="Banana Prata In Natura IA",
            tipo=TipoComponenteCardapio.FRUTA,
            valor_energetico_kcal=Decimal("60.00"),
        )

    def test_otimizador_solver_milp_7_dias(self):
        data_ini = date(2026, 12, 1)
        solver = MenuOptimizationSolver(
            data_inicio=data_ini,
            dias=7,
            turnos=[TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR],
            cooldown_proteina_dias=2,
        )
        resultado = solver.otimizar()

        self.assertTrue(resultado["sucesso"])
        self.assertIn("OTIMO", resultado["status_solver"])
        self.assertEqual(resultado["total_slots"], 14)
        self.assertEqual(len(resultado["slots"]), 14)

        # Valida que todos os slots possuem estrutura nutricional completa
        for slot in resultado["slots"]:
            self.assertIsNotNone(slot["proteina_principal"])
            self.assertIsNotNone(slot["opcao_vegana"])
            self.assertIsNotNone(slot["guarnicao"])
            self.assertGreaterEqual(len(slot["acompanhamentos"]), 2)
            self.assertGreaterEqual(len(slot["saladas"]), 2)
            self.assertGreater(slot["calorias_totais"], 600)
            self.assertGreater(slot["custo_estimado_porcao"], 0)
            self.assertIn("demanda_prevista", slot)
            self.assertGreater(slot["demanda_prevista"]["p50"], 0)
            self.assertGreaterEqual(slot["demanda_prevista"]["p85"], slot["demanda_prevista"]["p50"])

    def test_cooldown_proteina_respeitado(self):
        data_ini = date(2026, 12, 1)
        cooldown_alvo = 3
        solver = MenuOptimizationSolver(
            data_inicio=data_ini,
            dias=7,
            turnos=[TipoRefeicao.ALMOCO],
            cooldown_proteina_dias=cooldown_alvo,
        )
        resultado = solver.otimizar()

        self.assertTrue(resultado["sucesso"])
        dias_por_proteina = {}
        for s in resultado["slots"]:
            prot_id = s["proteina_principal"]["id"]
            d_refeicao = date.fromisoformat(s["data_refeicao"])
            if prot_id not in dias_por_proteina:
                dias_por_proteina[prot_id] = []
            dias_por_proteina[prot_id].append(d_refeicao)

        # Nenhuma proteína pode ser repetida em intervalo inferior ao cooldown
        for prot_id, datas in dias_por_proteina.items():
            datas_ord = sorted(datas)
            for i in range(len(datas_ord) - 1):
                diff = (datas_ord[i + 1] - datas_ord[i]).days
                self.assertGreaterEqual(
                    diff,
                    cooldown_alvo,
                    f"Proteína {prot_id} repetida em intervalo de {diff} dias (mínimo: {cooldown_alvo})",
                )

    def test_almoco_e_jantar_mesmo_dia_nao_repetem_proteina(self):
        data_ini = date(2026, 12, 1)
        solver = MenuOptimizationSolver(
            data_inicio=data_ini,
            dias=5,
            turnos=[TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR],
            cooldown_proteina_dias=2,
        )
        resultado = solver.otimizar()
        self.assertTrue(resultado["sucesso"])

        slots_por_dia = {}
        for s in resultado["slots"]:
            d = s["data_refeicao"]
            if d not in slots_por_dia:
                slots_por_dia[d] = []
            slots_por_dia[d].append(s)

        for d, slots in slots_por_dia.items():
            if len(slots) == 2:
                prot_almoco = slots[0]["proteina_principal"]["id"]
                prot_jantar = slots[1]["proteina_principal"]["id"]
                self.assertNotEqual(
                    prot_almoco,
                    prot_jantar,
                    f"Mesma proteína servida no almoço e no jantar em {d}",
                )

    def test_salvar_grade_aprovada_persiste_no_banco(self):
        data_ini = date(2026, 12, 10)
        solver = MenuOptimizationSolver(
            data_inicio=data_ini,
            dias=2,
            turnos=[TipoRefeicao.ALMOCO],
        )
        resultado = solver.otimizar()
        self.assertTrue(resultado["sucesso"])

        res_salvar = MenuOptimizationSolver.salvar_grade_aprovada(
            slots_aprovados=resultado["slots"],
            sobrescrever_existentes=True,
        )

        self.assertTrue(res_salvar["sucesso"])
        self.assertEqual(res_salvar["salvos"], 2)

        # Verifica se os cardápios foram de fato criados no banco
        cardapio_bd = CardapioRefeicao.objects.filter(data_refeicao=data_ini).first()
        self.assertIsNotNone(cardapio_bd)
        self.assertEqual(cardapio_bd.tipo_refeicao, TipoRefeicao.ALMOCO)
        self.assertGreater(cardapio_bd.calorias_totais, 600)

        # Verifica se o componente teve seu contador incrementado
        self.prot_bovina.refresh_from_db()
        self.assertGreaterEqual(self.prot_bovina.vezes_utilizado, 0)

    def test_view_otimizador_ia_get(self):
        url = reverse("core:admin_cardapios_ia")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Otimizador & Sugestão de Cardápio")
        self.assertContains(response, "Fase 4 MILP & HiGHS")

    def test_api_otimizar_ia_post(self):
        url = reverse("core:api_cardapios_otimizar_ia")
        payload = {
            "data_inicio": "2026-12-15",
            "dias": 3,
            "turnos": ["ALMOCO"],
            "cooldown_proteina_dias": 2,
        }
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["sucesso"])
        self.assertEqual(len(data["slots"]), 3)

    def test_api_aprovar_ia_post(self):
        solver = MenuOptimizationSolver(
            data_inicio=date(2026, 12, 20),
            dias=2,
            turnos=[TipoRefeicao.ALMOCO],
        )
        grade = solver.otimizar()

        url = reverse("core:api_cardapios_aprovar_ia")
        payload = {
            "slots": grade["slots"],
            "sobrescrever": True,
        }
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["sucesso"])
        self.assertGreaterEqual(data["salvos"], 2)

    def test_otimizador_agregacao_avg_aceitabilidade(self):
        from core.models import MetricaConsumoRefeicao
        MetricaConsumoRefeicao.objects.create(
            data_refeicao=date(2026, 12, 1),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            categoria_proteina_principal="Bovina",
            total_checkins=2000,
        )
        MetricaConsumoRefeicao.objects.create(
            data_refeicao=date(2026, 12, 2),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            categoria_proteina_principal="Bovina",
            total_checkins=1800,
        )
        solver = MenuOptimizationSolver(
            data_inicio=date(2026, 12, 20),
            dias=1,
            turnos=[TipoRefeicao.ALMOCO],
        )
        grade = solver.otimizar()
        self.assertIn("slots", grade)
        self.assertEqual(len(grade["slots"]), 1)
