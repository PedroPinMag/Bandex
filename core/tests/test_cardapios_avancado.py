from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.models import (
    CalendarioAcademico,
    CardapioRefeicao,
    ComponenteCardapio,
    ComponenteIngrediente,
    Insumo,
    TipoRefeicao,
)
from core.services.menu_service import MenuService

User = get_user_model()


class CardapiosAvancadoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="nutri_upg09", password="123", is_staff=True, is_superuser=True
        )
        self.client.force_login(self.user)
        self.prot = ComponenteCardapio.objects.create(
            nome="Frango Assado",
            tipo="PROTEINA",
            valor_energetico_kcal=Decimal("250.0"),
        )
        self.guarnicao = ComponenteCardapio.objects.create(
            nome="Purê de Batata",
            tipo="GUARNICAO",
            valor_energetico_kcal=Decimal("150.0"),
        )

        self.vegano = ComponenteCardapio.objects.create(
            nome="Grão de Bico",
            tipo="VEGANO",
            valor_energetico_kcal=Decimal("180.0"),
        )

    def test_duplicar_semana_clona_e_respeita_sobrescrever(self):
        seg_orig = date(2026, 6, 1)  # segunda
        seg_dest = date(2026, 6, 8)  # segunda seguinte
        CardapioRefeicao.objects.create(
            data_refeicao=seg_orig,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.prot,
            opcao_vegana=self.vegano,
            guarnicao=self.guarnicao,
        )
        res = MenuService.duplicar_semana(seg_orig, seg_dest, sobrescrever=False)
        self.assertEqual(res["copiados"], 1)
        self.assertEqual(res["ignorados"], 0)
        self.assertTrue(
            CardapioRefeicao.objects.filter(
                data_refeicao=seg_dest, tipo_refeicao=TipoRefeicao.ALMOCO
            ).exists()
        )
        # Segunda vez sem sobrescrever -> ignora
        res2 = MenuService.duplicar_semana(seg_orig, seg_dest, sobrescrever=False)
        self.assertEqual(res2["copiados"], 0)
        self.assertEqual(res2["ignorados"], 1)

    def test_grade_semanal_e_lista_componentes(self):
        resp = self.client.get(reverse("core:cardapios_hub"), {"visao": "grade"})
        self.assertEqual(resp.status_code, 200)
        resp_comp = self.client.get(reverse("core:componentes_list"))
        self.assertEqual(resp_comp.status_code, 200)
        self.assertContains(resp_comp, "Frango Assado")

    def test_toggle_ativo_componente(self):
        self.assertTrue(self.prot.ativo)
        resp = self.client.post(reverse("core:componente_toggle", args=[self.prot.pk]))
        self.assertEqual(resp.status_code, 302)
        self.prot.refresh_from_db()
        self.assertFalse(self.prot.ativo)

    def test_calendario_academico_aplicar_periodo(self):
        resp = self.client.post(
            reverse("core:admin_calendario_aplicar"),
            {
                "data_inicio": "2026-07-01",
                "data_fim": "2026-07-03",
                "tipo": "RECESSO",
                "descricao": "Recesso Julho",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(
            CalendarioAcademico.objects.filter(
                data__gte=date(2026, 7, 1),
                data__lte=date(2026, 7, 3),
                is_recesso=True,
                is_letivo=False,
            ).count(),
            3,
        )
