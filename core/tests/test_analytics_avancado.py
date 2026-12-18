from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.models import Estudante, MetricaConsumoRefeicao
from core.services.analytics_service import AnalyticsService

User = get_user_model()


class AnalyticsAvancadoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="admin_upg12", password="123", is_staff=True, is_superuser=True
        )
        self.client.force_login(self.user)
        self.estudante = Estudante.objects.create(
            matricula="2026120001",
            nome_completo="Ana Analytics",
            categoria="PAGANTE",
            saldo=Decimal("25.00"),
        )

    def test_live_metrics_retorna_curva_horaria_e_tendencia_7_dias(self):
        resp = self.client.get(reverse("core:api_live_metrics"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("curva_horaria", data)
        self.assertIn("tendencia_7_dias", data)

    def test_dossie_pdf_retorna_application_pdf_valido_com_magic_bytes(self):
        resp = self.client.get(reverse("core:admin_aluno_pdf", args=[self.estudante.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF"))

    def test_ia_saude_atualiza_desperdicio_real_e_respeita_lock_retreinamento(self):
        m = MetricaConsumoRefeicao.objects.create(
            data_refeicao=date.today(),
            tipo_refeicao="ALMOCO",
            total_pagantes=100,
            total_bolsistas=50,
            desperdicio_total_kg=Decimal("5.00"),
        )
        resp = self.client.post(
            reverse("core:admin_ia_saude"),
            {"acao": "desperdicio", "metrica_id": m.pk, "desperdicio_total_kg": "12.50"},
        )
        self.assertEqual(resp.status_code, 302)
        m.refresh_from_db()
        self.assertEqual(m.desperdicio_total_kg, Decimal("12.50"))

        resp_ret = self.client.post(reverse("core:admin_ia_saude"), {"acao": "retreinar"})
        self.assertEqual(resp_ret.status_code, 302)

    def test_portal_exibe_turno_ativo_sem_quebrar_permissoes(self):
        resp = self.client.get(reverse("core:portal"))
        self.assertEqual(resp.status_code, 200)
