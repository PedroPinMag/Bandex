from datetime import date
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from core.models import PerfilFuncionario, CardapioRefeicao, ComponenteCardapio
from core.constants import TipoRefeicao, TipoComponenteCardapio


class CardapioRefactorFase2TestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        # 1. Usuário Nutricionista (Apenas Cardápios)
        cls.user_nutricionista = User.objects.create_user(
            username="nutri_fase2",
            password="password123",
            first_name="Carla",
            last_name="Nutricionista"
        )
        cls.perfil_nutricionista = PerfilFuncionario.objects.create(
            user=cls.user_nutricionista,
            nome_completo="Carla Nutricionista",
            pode_acessar_cardapios=True,
            pode_acessar_catraca=False,
            pode_acessar_central=False,
            pode_acessar_admin=False,
            pode_acessar_estoque=False,
            ativo=True
        )

        # 2. Usuário Administrador Geral
        cls.user_admin = User.objects.create_user(
            username="admin_fase2",
            password="password123",
            first_name="Gestor",
            last_name="Geral"
        )
        cls.perfil_admin = PerfilFuncionario.objects.create(
            user=cls.user_admin,
            nome_completo="Gestor Geral",
            pode_acessar_admin=True,
            pode_acessar_cardapios=False,  # Admin herda automaticamente via permissions
            pode_acessar_catraca=True,
            pode_acessar_central=True,
            pode_acessar_estoque=True,
            ativo=True
        )

        # 3. Usuário Operador de Catraca (Sem acesso a cardápios)
        cls.user_catraca = User.objects.create_user(
            username="catraca_fase2",
            password="password123",
            first_name="Operador",
            last_name="Portaria"
        )
        cls.perfil_catraca = PerfilFuncionario.objects.create(
            user=cls.user_catraca,
            nome_completo="Operador Portaria",
            pode_acessar_catraca=True,
            pode_acessar_central=False,
            pode_acessar_cardapios=False,
            pode_acessar_admin=False,
            pode_acessar_estoque=False,
            ativo=True
        )

        # Dados culinários de teste
        cls.comp_arroz = ComponenteCardapio.objects.create(
            nome="Arroz Branco Agulhinha",
            tipo=TipoComponenteCardapio.ACOMPANHAMENTO,
            valor_energetico_kcal=130.0,
            ativo=True
        )
        cls.comp_feijao = ComponenteCardapio.objects.create(
            nome="Feijão Preto Carioca",
            tipo=TipoComponenteCardapio.ACOMPANHAMENTO,
            valor_energetico_kcal=95.0,
            ativo=True
        )
        cls.comp_frango = ComponenteCardapio.objects.create(
            nome="Sobrecoxa Assada com Ervas",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=260.0,
            ativo=True
        )
        cls.comp_tofu = ComponenteCardapio.objects.create(
            nome="Tofu Grelhado ao Shoyu",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=140.0,
            ativo=True
        )
        cls.comp_pure = ComponenteCardapio.objects.create(
            nome="Purê de Mandioquinha",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=120.0,
            ativo=True
        )

        cls.cardapio_teste = CardapioRefeicao.objects.create(
            data_refeicao=date.today(),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=cls.comp_frango,
            opcao_vegana=cls.comp_tofu,
            guarnicao=cls.comp_pure,
        )
        cls.cardapio_teste.acompanhamentos.add(cls.comp_arroz, cls.comp_feijao)

    def setUp(self):
        self.client = Client()

    def test_rotas_cardapios_resolvem_corretamente(self):
        """Verifica se todas as novas rotas do hub /cardapios/ resolvem para os caminhos esperados."""
        self.assertEqual(reverse("core:cardapios_hub"), "/cardapios/")
        self.assertEqual(reverse("core:cardapio_novo"), "/cardapios/novo/")
        self.assertEqual(reverse("core:cardapio_editar", kwargs={"pk": self.cardapio_teste.pk}), f"/cardapios/{self.cardapio_teste.pk}/editar/")
        self.assertEqual(reverse("core:cardapios_ia"), "/cardapios/otimizador-ia/")
        self.assertEqual(reverse("core:instagram_generator"), "/cardapios/instagram/")
        self.assertEqual(reverse("core:instagram_imagem"), "/cardapios/instagram/imagem/")
        self.assertEqual(reverse("core:instagram_zip"), "/cardapios/instagram/zip/")
        self.assertEqual(reverse("core:componente_create"), "/cardapios/componentes/novo/")

    def test_rotas_antigas_mantem_compatibilidade_reversa(self):
        """Verifica se aliases anteriores continuam funcionando sem quebrar referências legadas."""
        self.assertEqual(reverse("core:admin_cardapios"), "/administracao/cardapios/")
        self.assertEqual(reverse("core:admin_cardapio_novo"), "/administracao/cardapios/novo/")
        self.assertEqual(reverse("core:admin_cardapios_ia"), "/administracao/cardapios/otimizador-ia/")
        self.assertEqual(reverse("core:admin_instagram_generator"), "/administracao/cardapios/instagram/")

    def test_nutricionista_acessa_hub_cardapios_com_sucesso(self):
        """Usuário nutricionista (pode_acessar_cardapios=True) acessa o hub e sub-páginas de nutrição."""
        self.client.login(username="nutri_fase2", password="password123")

        # Hub geral de cardápios
        response = self.client.get(reverse("core:cardapios_hub"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Gestão de Cardápios & Valor Calórico")
        self.assertContains(response, "Calendário & Calorias")
        self.assertContains(response, "Sobrecoxa Assada com Ervas")

        # Novo cardápio
        response_novo = self.client.get(reverse("core:cardapio_novo"))
        self.assertEqual(response_novo.status_code, 200)
        self.assertContains(response_novo, "Planejar Refeição")

        # Otimizador IA
        response_ia = self.client.get(reverse("core:cardapios_ia"))
        self.assertEqual(response_ia.status_code, 200)
        self.assertContains(response_ia, "Otimizador")

        # Instagram Generator
        response_ig = self.client.get(reverse("core:instagram_generator"))
        self.assertEqual(response_ig.status_code, 200)
        self.assertContains(response_ig, "Instagram")

    def test_nutricionista_acessa_e_cria_componente_culinario(self):
        """GET /cardapios/componentes/novo/ renderiza template; POST cria item com sucesso."""
        self.client.login(username="nutri_fase2", password="password123")

        # GET
        resp_get = self.client.get(reverse("core:componente_create"))
        self.assertEqual(resp_get.status_code, 200)
        self.assertContains(resp_get, "Novo Item Culinário")
        self.assertContains(resp_get, "Ficha Técnica")

        # POST
        dados = {
            "nome": "Filé de Tilápia Grelhado",
            "tipo": TipoComponenteCardapio.PROTEINA,
            "valor_energetico_kcal": "210.5",
            "ingredientes": "150g de tilápia, 1ml de azeite, 1g de sal",
        }
        resp_post = self.client.post(reverse("core:componente_create"), dados)
        self.assertEqual(resp_post.status_code, 302)
        self.assertRedirects(resp_post, reverse("core:cardapios_hub"))

        comp = ComponenteCardapio.objects.filter(nome="Filé de Tilápia Grelhado").first()
        self.assertIsNotNone(comp)
        self.assertEqual(comp.tipo, TipoComponenteCardapio.PROTEINA)
        self.assertEqual(float(comp.valor_energetico_kcal), 210.5)

    def test_nutricionista_bloqueado_de_acessar_administracao_governo(self):
        """Nutricionista sem pode_acessar_admin é redirecionado do painel live, auditoria e usuários."""
        self.client.login(username="nutri_fase2", password="password123")

        # Painel live
        resp_admin = self.client.get(reverse("core:admin_dashboard"))
        self.assertEqual(resp_admin.status_code, 302)
        self.assertRedirects(resp_admin, reverse("core:portal"))

        # Super-log
        resp_log = self.client.get(reverse("core:admin_super_log"))
        self.assertEqual(resp_log.status_code, 302)

        # Gestão de funcionários
        resp_func = self.client.get(reverse("core:admin_funcionarios"))
        self.assertEqual(resp_func.status_code, 302)

        # Gestão de pontos/catracas
        resp_pontos = self.client.get(reverse("core:admin_pontos"))
        self.assertEqual(resp_pontos.status_code, 302)

    def test_admin_acessa_ambos_os_modulos_sem_bloqueio(self):
        """Administrador geral (pode_acessar_admin=True) tem acesso total a /administracao/ e /cardapios/."""
        self.client.login(username="admin_fase2", password="password123")

        # Administração
        resp_live = self.client.get(reverse("core:admin_dashboard"))
        self.assertEqual(resp_live.status_code, 200)
        self.assertContains(resp_live, "Painel em Tempo Real")

        # Cardápios
        resp_card = self.client.get(reverse("core:cardapios_hub"))
        self.assertEqual(resp_card.status_code, 200)

    def test_operador_catraca_bloqueado_de_cardapios(self):
        """Operador que só tem permissão de catraca é bloqueado do hub de cardápios."""
        self.client.login(username="catraca_fase2", password="password123")

        resp = self.client.get(reverse("core:cardapios_hub"))
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(resp, reverse("core:portal"))

    def test_portal_exibe_card_cardapios_para_autorizados(self):
        """O portal inicial exibe o card 'Cardápios' apenas para quem tem permissão."""
        # Nutricionista vê Cardápios, mas não Catracas ou Admin
        self.client.login(username="nutri_fase2", password="password123")
        resp_nutri = self.client.get(reverse("core:portal"))
        self.assertEqual(resp_nutri.status_code, 200)
        self.assertContains(resp_nutri, "Cardápios")
        self.assertContains(resp_nutri, reverse("core:cardapios_hub"))
        self.assertNotContains(resp_nutri, reverse("core:portaria_seletor"))
        self.assertNotContains(resp_nutri, reverse("core:admin_dashboard"))

        # Operador de catraca vê Catraca, mas não Cardápios
        self.client.login(username="catraca_fase2", password="password123")
        resp_catraca = self.client.get(reverse("core:portal"))
        self.assertEqual(resp_catraca.status_code, 200)
        self.assertContains(resp_catraca, reverse("core:portaria_seletor"))
        self.assertNotContains(resp_catraca, reverse("core:cardapios_hub"))

    def test_editar_cardapio_muda_data_sem_duplicar_nem_inflar_vezes_utilizado(self):
        from datetime import date
        import json
        from core.constants import TipoComponenteCardapio, TipoRefeicao
        from core.models import CardapioRefeicao, ComponenteCardapio

        prot = ComponenteCardapio.objects.create(nome="Frango UPG04", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=250)
        veg = ComponenteCardapio.objects.create(nome="Tofu UPG04", tipo=TipoComponenteCardapio.VEGANO, valor_energetico_kcal=200)
        guarn = ComponenteCardapio.objects.create(nome="Purê UPG04", tipo=TipoComponenteCardapio.GUARNICAO, valor_energetico_kcal=150)

        total_antes = CardapioRefeicao.objects.count()
        self.client.force_login(self.user_nutricionista)
        resp_create = self.client.post(
            reverse("core:cardapio_novo"),
            data=json.dumps({
                "data_refeicao": "2026-12-20",
                "tipo_refeicao": TipoRefeicao.ALMOCO,
                "proteina_principal_id": prot.pk,
                "opcao_vegana_id": veg.pk,
                "guarnicao_id": guarn.pk,
            }),
            content_type="application/json",
        )
        self.assertEqual(resp_create.status_code, 200)
        cardapio_id = resp_create.json()["cardapio_id"]
        prot.refresh_from_db()
        self.assertEqual(prot.vezes_utilizado, 1)

        resp_edit = self.client.post(
            reverse("core:cardapio_editar", kwargs={"pk": cardapio_id}),
            data=json.dumps({
                "data_refeicao": "2026-12-21",
                "tipo_refeicao": TipoRefeicao.JANTAR,
                "proteina_principal_id": prot.pk,
                "opcao_vegana_id": veg.pk,
                "guarnicao_id": guarn.pk,
            }),
            content_type="application/json",
        )
        self.assertEqual(resp_edit.status_code, 200)
        self.assertEqual(CardapioRefeicao.objects.count(), total_antes + 1)
        cardapio = CardapioRefeicao.objects.get(pk=cardapio_id)
        self.assertEqual(cardapio.data_refeicao, date(2026, 12, 21))
        self.assertEqual(cardapio.tipo_refeicao, TipoRefeicao.JANTAR)
        prot.refresh_from_db()
        self.assertEqual(prot.vezes_utilizado, 1)

    def test_editar_cardapio_bloqueia_colisao_com_outro_cardapio(self):
        import json
        from core.constants import TipoComponenteCardapio, TipoRefeicao
        from core.models import ComponenteCardapio
        from core.services.menu_service import MenuService

        prot = ComponenteCardapio.objects.create(nome="Carne Colisão", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=250)
        veg = ComponenteCardapio.objects.create(nome="Grão Colisão", tipo=TipoComponenteCardapio.VEGANO, valor_energetico_kcal=200)
        guarn = ComponenteCardapio.objects.create(nome="Batata Colisão", tipo=TipoComponenteCardapio.GUARNICAO, valor_energetico_kcal=150)

        from datetime import date
        c1 = MenuService.salvar_ou_atualizar_cardapio(date(2026, 12, 22), TipoRefeicao.ALMOCO, prot, veg, guarn, [], [])
        c2 = MenuService.salvar_ou_atualizar_cardapio(date(2026, 12, 23), TipoRefeicao.ALMOCO, prot, veg, guarn, [], [])

        total_antes = CardapioRefeicao.objects.count()
        self.client.force_login(self.user_nutricionista)
        resp = self.client.post(
            reverse("core:cardapio_editar", kwargs={"pk": c2.pk}),
            data=json.dumps({
                "data_refeicao": "2026-12-22",
                "tipo_refeicao": TipoRefeicao.ALMOCO,
                "proteina_principal_id": prot.pk,
                "opcao_vegana_id": veg.pk,
                "guarnicao_id": guarn.pk,
            }),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Já existe um cardápio", resp.json()["error"])

    def test_excluir_cardapio_livre_e_bloqueio_quando_vinculado_a_requisicao_ou_log(self):
        from datetime import date
        from core.constants import MotivoDecisaoAcesso, TipoComponenteCardapio, TipoRefeicao
        from core.models import CardapioRefeicao, ComponenteCardapio, LogAcessoBandejao
        from core.services.menu_service import MenuService

        prot = ComponenteCardapio.objects.create(nome="Peixe Del", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=220)
        veg = ComponenteCardapio.objects.create(nome="Soja Del", tipo=TipoComponenteCardapio.VEGANO, valor_energetico_kcal=190)
        guarn = ComponenteCardapio.objects.create(nome="Farofa Del", tipo=TipoComponenteCardapio.GUARNICAO, valor_energetico_kcal=140)

        c_livre = MenuService.salvar_ou_atualizar_cardapio(date(2026, 12, 24), TipoRefeicao.ALMOCO, prot, veg, guarn, [], [])
        c_preso = MenuService.salvar_ou_atualizar_cardapio(date(2026, 12, 25), TipoRefeicao.ALMOCO, prot, veg, guarn, [], [])
        LogAcessoBandejao.objects.create(
            data_referencia=date(2026, 12, 25),
            matricula_lida="12345",
            tipo_refeicao=TipoRefeicao.ALMOCO,
            acesso_liberado=True,
            codigo_decisao=MotivoDecisaoAcesso.LIBERADO_REGULAR,
            mensagem_decisao="OK",
            cardapio=c_preso,
        )

        total_antes = CardapioRefeicao.objects.count()
        self.client.force_login(self.user_nutricionista)
        resp_ok = self.client.post(reverse("core:cardapio_excluir", kwargs={"pk": c_livre.pk}))
        self.assertEqual(resp_ok.status_code, 302)
        self.assertFalse(CardapioRefeicao.objects.filter(pk=c_livre.pk).exists())

        resp_blk = self.client.post(reverse("core:cardapio_excluir", kwargs={"pk": c_preso.pk}))
        self.assertEqual(resp_blk.status_code, 302)
        self.assertTrue(CardapioRefeicao.objects.filter(pk=c_preso.pk).exists())
