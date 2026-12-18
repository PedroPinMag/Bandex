import os
import subprocess
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings

from core.models import ConfiguracaoOperacional, PerfilFuncionario

User = get_user_model()


class RenderDeployTestCase(TestCase):
    def setUp(self):
        self.client = Client()

    def test_healthz_retorna_200_sem_autenticacao_e_sem_redirect_ssl(self):
        resp = self.client.get("/healthz/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok"})

        with override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r"^healthz/$"]):
            resp_ssl = self.client.get("/healthz/")
            self.assertEqual(resp_ssl.status_code, 200)
            self.assertEqual(resp_ssl.json(), {"status": "ok"})

    def test_bootstrap_admin_cria_superuser_e_perfil_idempotente(self):
        out = StringIO()
        env_vars = {
            "DJANGO_SUPERUSER_USERNAME": "render_admin",
            "DJANGO_SUPERUSER_PASSWORD": "SenhaSegura!2026",
            "DJANGO_SUPERUSER_EMAIL": "admin@ru.local",
            "DJANGO_SUPERUSER_NAME": "Admin Produção",
        }
        with patch.dict(os.environ, env_vars, clear=False):
            call_command("bootstrap_admin", stdout=out)
            user = User.objects.get(username="render_admin")
            self.assertTrue(user.is_superuser)
            self.assertTrue(user.check_password("SenhaSegura!2026"))
            self.assertNotIn("SenhaSegura!2026", out.getvalue())

            perfil = PerfilFuncionario.objects.get(user=user)
            self.assertTrue(perfil.ativo)
            self.assertTrue(perfil.pode_acessar_catraca)
            self.assertTrue(perfil.pode_acessar_central)
            self.assertTrue(perfil.pode_acessar_admin)
            self.assertTrue(perfil.pode_acessar_cardapios)
            self.assertTrue(perfil.pode_acessar_estoque)
            self.assertTrue(ConfiguracaoOperacional.objects.filter(pk=1).exists())

            # Segunda chamada deve ser idempotente e preservar senha
            env_vars_2 = dict(env_vars, DJANGO_SUPERUSER_PASSWORD="OutraSenhaDiferente!2026")
            with patch.dict(os.environ, env_vars_2, clear=False):
                call_command("bootstrap_admin", stdout=StringIO())
                user.refresh_from_db()
                self.assertTrue(user.check_password("SenhaSegura!2026"))

    def test_bootstrap_admin_rejeita_senha_curta_e_ignora_quando_vazio(self):
        with patch.dict(os.environ, {"DJANGO_SUPERUSER_USERNAME": "", "DJANGO_SUPERUSER_PASSWORD": ""}, clear=False):
            call_command("bootstrap_admin", stdout=StringIO())
            self.assertFalse(User.objects.filter(username="").exists())

        with patch.dict(os.environ, {"DJANGO_SUPERUSER_USERNAME": "curto_admin", "DJANGO_SUPERUSER_PASSWORD": "123"}, clear=False):
            with self.assertRaises(CommandError):
                call_command("bootstrap_admin", stdout=StringIO())

    def test_arquivos_deploy_render_presentes_e_lf_no_entrypoint(self):
        base = Path(settings.BASE_DIR)
        for arq in ("Dockerfile", "render.yaml", "docker-entrypoint.sh", ".dockerignore", ".gitattributes"):
            self.assertTrue((base / arq).exists(), f"{arq} não encontrado")

        entrypoint_bytes = (base / "docker-entrypoint.sh").read_bytes()
        self.assertNotIn(b"\r\n", entrypoint_bytes, "docker-entrypoint.sh deve usar quebra de linha LF.")

    def test_secret_key_render_256bit_44chars_aceita_em_producao(self):
        env_ok = dict(
            os.environ,
            DJANGO_DEBUG="False",
            DJANGO_SECRET_KEY="A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1V=",
            RENDER="true",
            RENDER_EXTERNAL_HOSTNAME="bandex.onrender.com",
        )
        res_ok = subprocess.run(
            [sys.executable, "manage.py", "check"],
            cwd=str(settings.BASE_DIR),
            env=env_ok,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr + res_ok.stdout)

        env_curta = dict(env_ok, DJANGO_SECRET_KEY="chave-muito-curta")
        res_curta = subprocess.run(
            [sys.executable, "manage.py", "check"],
            cwd=str(settings.BASE_DIR),
            env=env_curta,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res_curta.returncode, 0)

    def test_email_settings_usados_no_lugar_de_mailers(self):
        self.assertFalse(hasattr(settings, "MAILERS"))
        self.assertTrue(hasattr(settings, "EMAIL_BACKEND"))
        self.assertTrue(hasattr(settings, "DEFAULT_FROM_EMAIL"))

    def test_readyz_retorna_200_e_503_em_falha_db(self):
        resp_ok = self.client.get("/readyz/")
        self.assertEqual(resp_ok.status_code, 200)
        self.assertEqual(resp_ok.json(), {"status": "ok", "database": "ok"})

        resp_q = self.client.get("/healthz/?db=1")
        self.assertEqual(resp_q.status_code, 200)
        self.assertEqual(resp_q.json(), {"status": "ok", "database": "ok"})

        with patch("bandex.urls.connection.ensure_connection", side_effect=RuntimeError("db down")):
            resp_err = self.client.get("/readyz/")
            self.assertEqual(resp_err.status_code, 503)
            self.assertEqual(resp_err.json(), {"status": "error", "database": "unavailable"})

    def test_signal_bloqueio_emergencia_nao_sobrescreve_turnos_futuros(self):
        from core.models import MetricaConsumoRefeicao
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        config.cafe_aberto = False
        config.almoco_aberto = False
        config.jantar_aberto = False
        config.bloqueio_emergencia = False
        config.save()

        MetricaConsumoRefeicao.objects.all().delete()
        config.bloqueio_emergencia = True
        config.save()
        self.assertEqual(MetricaConsumoRefeicao.objects.count(), 0)

    def test_instagram_obter_fonte_aceita_tupla_fallback_dejavu(self):
        from core.services.instagram_menu_service import InstagramMenuService
        fonte = InstagramMenuService._obter_fonte(("fonte_inexistente_xyz.ttf", "DejaVuSans.ttf"), 20)
        self.assertIsNotNone(fonte)
