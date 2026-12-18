from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from core.constants import MotivoDecisaoAcesso, TipoRefeicao
from core.models import Estudante, LogAcessoBandejao, PerfilFuncionario, PontoDeEntrada

User = get_user_model()


class UIStandardsTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_user(username="ui_admin", password="UiPassword!2026")
        PerfilFuncionario.objects.create(
            user=self.admin,
            nome_completo="Admin UI",
            pode_acessar_catraca=True,
            pode_acessar_central=True,
            pode_acessar_admin=True,
            pode_acessar_cardapios=True,
            pode_acessar_estoque=True,
            ativo=True,
        )
        self.client.force_login(self.admin)

    def test_x_cloak_css_presente_no_base_html(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "[x-cloak] { display: none !important; }")
        self.assertContains(resp, "data-theme-toggle")

    def test_nenhum_template_duplica_alternar_tema_admin(self):
        templates_dir = Path(settings.BASE_DIR) / "templates"
        for html_file in templates_dir.rglob("*.html"):
            conteudo = html_file.read_text(encoding="utf-8")
            self.assertNotIn(
                "alternarTemaAdmin",
                conteudo,
                f"Botão duplicado alternarTemaAdmin encontrado em {html_file}",
            )

    def test_paginacao_super_log_nao_duplica_parametro_page(self):
        ponto = PontoDeEntrada.objects.create(codigo="catraca-ui-1", nome="Catraca UI")
        hoje = timezone.localdate()
        logs = [
            LogAcessoBandejao(
                data_referencia=hoje,
                matricula_lida=f"{i:05d}",
                ponto_entrada=ponto,
                tipo_refeicao=TipoRefeicao.ALMOCO,
                acesso_liberado=True,
                codigo_decisao=MotivoDecisaoAcesso.LIBERADO_REGULAR,
                mensagem_decisao="Liberado",
            )
            for i in range(1, 110)
        ]
        LogAcessoBandejao.objects.bulk_create(logs)

        resp = self.client.get("/administracao/super-log/?page=2&liberado=true")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("page=3", html)
        self.assertIn("liberado=true", html)
        self.assertNotIn("page=2&amp;page=3", html)
        self.assertNotIn("page=3&amp;page=2", html)

    def test_central_e_analise_alunos_renderizam_paginacao(self):
        Estudante.objects.bulk_create(
            [
                Estudante(matricula=f"{i:06d}", nome_completo=f"Estudante Teste {i:03d}")
                for i in range(1, 35)
            ]
        )
        resp_central = self.client.get("/central/")
        self.assertEqual(resp_central.status_code, 200)
        self.assertContains(resp_central, 'aria-label="Paginação"')
        self.assertContains(resp_central, "page=2")

        resp_alunos = self.client.get("/administracao/alunos/")
        self.assertEqual(resp_alunos.status_code, 200)
        self.assertContains(resp_alunos, 'aria-label="Paginação"')
        self.assertContains(resp_alunos, "page=2")

    def test_zero_alert_confirm_prompt_nativos(self):
        import re
        pastas = [Path(settings.BASE_DIR) / "templates", Path(settings.BASE_DIR) / "static" / "js"]
        padrao_alert = re.compile(r"\b(?:window\.)?(?:alert|prompt)\s*\(")
        padrao_confirm = re.compile(r"(?<!BandexUI\.)(?<!\.ui\.)\bconfirm\s*\(")

        for pasta in pastas:
            for arq in pasta.rglob("*"):
                if arq.suffix not in (".html", ".js") or arq.name == "bandex_ui.js":
                    continue
                conteudo = arq.read_text(encoding="utf-8")
                self.assertIsNone(
                    padrao_alert.search(conteudo),
                    f"Diálogo nativo alert/prompt encontrado em {arq}",
                )
                self.assertIsNone(
                    padrao_confirm.search(conteudo),
                    f"Diálogo nativo confirm() encontrado em {arq}",
                )

    def test_zero_esc_map_duplicado_nos_templates_e_js(self):
        pastas = [Path(settings.BASE_DIR) / "templates", Path(settings.BASE_DIR) / "static" / "js"]
        for pasta in pastas:
            for arq in pasta.rglob("*"):
                if arq.suffix not in (".html", ".js") or arq.name == "bandex_utils.js":
                    continue
                conteudo = arq.read_text(encoding="utf-8")
                self.assertNotIn("_LOCAL_ESCAPE_MAP", conteudo, f"_LOCAL_ESCAPE_MAP duplicado em {arq}")
                self.assertNotIn("_escMap", conteudo, f"_escMap duplicado em {arq}")
