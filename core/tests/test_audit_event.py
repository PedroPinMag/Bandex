from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from core.models import AuditEvent
from core.services.audit_service import AuditService

User = get_user_model()


class AuditEventTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="auditor_upg13", password="123")

    def test_audit_event_imutavel(self):
        ev = AuditService.registrar(
            operador=self.user,
            acao="ALTERACAO_TARIFA",
            alvo_modelo="ConfiguracaoOperacional",
            alvo_id="1",
            detalhes={"antes": "2.00", "depois": "2.50"},
        )
        self.assertEqual(AuditEvent.objects.count(), 1)
        ev.acao = "OUTRA"
        with self.assertRaises(ValidationError):
            ev.save()
        with self.assertRaises(ValidationError):
            ev.delete()
