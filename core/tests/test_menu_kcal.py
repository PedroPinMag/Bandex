import json
from datetime import date
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from core.constants import (
    CategoriaEstudante,
    TipoComponenteCardapio,
    TipoRefeicao,
)
from core.models import (
    Estudante,
    PontoDeEntrada,
    ConfiguracaoOperacional,
    ComponenteCardapio,
    CardapioRefeicao,
    LogAcessoBandejao,
    PerfilFuncionario,
    RefeicaoPreProgramada,
)
from core.services.menu_service import MenuService
from core.services.gate_service import GateAccessService


class MenuKcalTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.ponto = PontoDeEntrada.objects.create(codigo="catraca-01", nome="Catraca Principal")
        self.config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        self.config.almoco_aberto = True
        self.config.save()

        # Admin User
        self.admin = User.objects.create_superuser(username="admin_nutri", password="123")
        PerfilFuncionario.objects.create(
            user=self.admin,
            nome_completo="Nutricionista Chefe",
            pode_acessar_admin=True,
            ativo=True,
        )

        # Componentes com valores definidos
        self.proteina = ComponenteCardapio.objects.create(
            nome="Frango Grelhado", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=Decimal("300.00")
        )
        self.proteina_sec = ComponenteCardapio.objects.create(
            nome="Bife Acebolado", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=Decimal("400.00")
        )
        self.vegano = ComponenteCardapio.objects.create(
            nome="Quibe de Soja", tipo=TipoComponenteCardapio.VEGANO, valor_energetico_kcal=Decimal("200.00")
        )
        self.guarnicao = ComponenteCardapio.objects.create(
            nome="Farofa de Legumes", tipo=TipoComponenteCardapio.GUARNICAO, valor_energetico_kcal=Decimal("100.00")
        )
        self.acomp1 = ComponenteCardapio.objects.create(
            nome="Arroz Branco", tipo=TipoComponenteCardapio.ACOMPANHAMENTO, valor_energetico_kcal=Decimal("150.00")
        )
        self.acomp2 = ComponenteCardapio.objects.create(
            nome="Feijão Preto", tipo=TipoComponenteCardapio.ACOMPANHAMENTO, valor_energetico_kcal=Decimal("120.00")
        )
        self.salada1 = ComponenteCardapio.objects.create(
            nome="Alface", tipo=TipoComponenteCardapio.SALADA, valor_energetico_kcal=Decimal("20.00")
        )
        self.salada2 = ComponenteCardapio.objects.create(
            nome="Beterraba", tipo=TipoComponenteCardapio.SALADA, valor_energetico_kcal=Decimal("30.00")
        )
        self.bebida = ComponenteCardapio.objects.create(
            nome="Suco de Uva", tipo=TipoComponenteCardapio.BEBIDA, valor_energetico_kcal=Decimal("80.00")
        )
        self.fruta = ComponenteCardapio.objects.create(
            nome="Maçã", tipo=TipoComponenteCardapio.FRUTA, valor_energetico_kcal=Decimal("50.00")
        )

    def test_calculo_calorico_media_proteica_e_demais_itens(self):
        """
        Fórmula padrão: (300 + 200)/2 = 250
        250 + 100 (guarnicao) + (150 + 120) (acomps) + (20 + 30) (saladas) + 80 (bebida) + 50 (fruta)
        = 250 + 100 + 270 + 50 + 80 + 50 = 800.00 kcal
        """
        hoje = timezone.localtime(timezone.now()).date()
        cardapio = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.proteina,
            opcao_vegana=self.vegano,
            guarnicao=self.guarnicao,
            bebida=self.bebida,
            fruta=self.fruta,
            acompanhamentos=[self.acomp1, self.acomp2],
            saladas=[self.salada1, self.salada2],
        )

        self.assertEqual(cardapio.calorias_totais, Decimal("800.00"))
        self.proteina.refresh_from_db()
        self.assertEqual(self.proteina.vezes_utilizado, 1)

    def test_calculo_com_proteina_secundaria(self):
        """
        Fórmula com 3 opções proteicas: (300 + 400 + 200) / 3 = 300.00
        300 + 100 (guarnicao) + 270 (acomps) + 50 (saladas) + 80 (bebida) + 50 (fruta)
        = 850.00 kcal
        """
        hoje = timezone.localtime(timezone.now()).date()
        cardapio = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.JANTAR,
            proteina_principal=self.proteina,
            opcao_vegana=self.vegano,
            guarnicao=self.guarnicao,
            proteina_secundaria=self.proteina_sec,
            bebida=self.bebida,
            fruta=self.fruta,
            acompanhamentos=[self.acomp1, self.acomp2],
            saladas=[self.salada1, self.salada2],
        )
        self.assertEqual(cardapio.calorias_totais, Decimal("850.00"))
        self.assertEqual(cardapio.proteina_secundaria, self.proteina_sec)

    def test_componente_busca_e_rapido_api(self):
        self.client.force_login(self.admin)

        # 1. Busca autocomplete
        resp_busca = self.client.get(
            reverse("core:api_componentes_busca") + "?tipo=PROTEINA&q=frango"
        )
        self.assertEqual(resp_busca.status_code, 200)
        data_busca = resp_busca.json()
        self.assertTrue(len(data_busca["componentes"]) >= 1)
        self.assertEqual(data_busca["componentes"][0]["nome"], "Frango Grelhado")

        # 2. Cadastro rápido de item personalizado via pop-up
        payload_novo = {
            "nome": "Tilápia Assada",
            "tipo": "PROTEINA",
            "valor_energetico_kcal": 220.5,
        }
        resp_novo = self.client.post(
            reverse("core:api_componentes_rapido"),
            data=json.dumps(payload_novo),
            content_type="application/json",
        )
        self.assertEqual(resp_novo.status_code, 200)
        data_novo = resp_novo.json()
        self.assertTrue(data_novo["sucesso"])
        self.assertEqual(data_novo["componente"]["nome"], "Tilápia Assada")

        # Verifica persistência no banco
        self.assertTrue(ComponenteCardapio.objects.filter(nome="Tilápia Assada").exists())

    def test_cardapio_cadastrar_view_post_json(self):
        self.client.force_login(self.admin)
        hoje = timezone.localtime(timezone.now()).date()

        payload = {
            "data_refeicao": str(hoje),
            "tipo_refeicao": "ALMOCO",
            "proteina_principal_id": self.proteina.id,
            "proteina_secundaria_id": self.proteina_sec.id,
            "opcao_vegana_id": self.vegano.id,
            "guarnicao_id": self.guarnicao.id,
            "acompanhamentos_ids": [self.acomp1.id, self.acomp2.id],
            "saladas_ids": [self.salada1.id],
            "bebidas_ids": [self.bebida.id],
            "sobremesas_ids": [self.fruta.id],
        }

        resp = self.client.post(
            reverse("core:admin_cardapio_novo"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["sucesso"])
        self.assertIn("calorias_totais", data)

        cardapio_db = CardapioRefeicao.objects.get(pk=data["cardapio_id"])
        self.assertEqual(cardapio_db.proteina_secundaria, self.proteina_sec)
        self.assertEqual(cardapio_db.acompanhamentos.count(), 2)

    def test_associacao_cardapio_em_acesso_liberado_vs_bloqueado(self):
        hoje = timezone.localtime(timezone.now()).date()
        cardapio = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.proteina,
            opcao_vegana=self.vegano,
            guarnicao=self.guarnicao,
            bebida=self.bebida,
            fruta=self.fruta,
            acompanhamentos=[self.acomp1, self.acomp2],
            saladas=[self.salada1, self.salada2],
        )

        aluno_com_saldo = Estudante.objects.create(
            matricula="777",
            nome_completo="Aluno Com Saldo",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("10.00"),
        )
        aluno_sem_saldo = Estudante.objects.create(
            matricula="778",
            nome_completo="Aluno Sem Saldo",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("0.50"),
        )

        res_ok = GateAccessService.processar_leitura_catraca("777", self.ponto.codigo)
        self.assertTrue(res_ok["acesso_liberado"])
        self.assertEqual(Decimal(res_ok["nutricional"]["calorias_contabilizadas"]), Decimal("800.00"))

        log_ok = LogAcessoBandejao.objects.filter(matricula_lida="777").latest("id")
        self.assertEqual(log_ok.cardapio, cardapio)
        self.assertEqual(log_ok.calorias_consumidas, Decimal("800.00"))

        res_bloq = GateAccessService.processar_leitura_catraca("778", self.ponto.codigo)
        self.assertFalse(res_bloq["acesso_liberado"])

    def test_cardapio_cadastrar_nao_tem_data_sugerida(self):
        """
        Garante que, a pedido estrito do usuário, NENHUMA data é pré-sugerida
        ao abrir a tela de nova refeição (data_refeicao deve vir vazia).
        """
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("core:admin_cardapio_novo"))
        self.assertEqual(resp.status_code, 200)
        cardapio_data = json.loads(resp.context["cardapio_data_json"])
        self.assertEqual(cardapio_data["data_refeicao"], "")
        self.assertIn("modelos_preprogramados_json", resp.context)

    def test_cardapio_cadastrar_rejeita_data_vazia(self):
        """
        Garante que o backend rejeita com status 400 se alguém tentar salvar
        uma refeição sem selecionar explicitamente a data.
        """
        self.client.force_login(self.admin)
        payload = {
            "data_refeicao": "",  # VAZIO!
            "tipo_refeicao": TipoRefeicao.ALMOCO,
            "proteina_principal_id": self.proteina.pk,
            "opcao_vegana_id": self.vegano.pk,
            "guarnicao_id": self.guarnicao.pk,
            "acompanhamentos_ids": [self.acomp1.pk],
            "saladas_ids": [],
            "bebidas_ids": [],
            "sobremesas_ids": [],
        }
        resp = self.client.post(
            reverse("core:admin_cardapio_novo"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("obrigatória", resp.json()["error"])

    def test_refeicao_preprogramada_salvar_listar_e_usar(self):
        """
        Testa o ciclo de vida completo de refeições pré-programadas:
        1. Criação de modelo via API.
        2. Listagem de modelos disponíveis.
        3. Aplicação do modelo em uma data específica sem data sugerida.
        4. Exclusão/desativação do modelo.
        """
        self.client.force_login(self.admin)

        # 1. Salvar modelo pré-programado
        payload_modelo = {
            "nome": "Feijoada Universitária Especial",
            "descricao": "Feijoada tradicional com couve, arroz e laranja.",
            "tipo_refeicao_padrao": TipoRefeicao.ALMOCO,
            "proteina_principal_id": self.proteina.pk,
            "proteina_secundaria_id": self.proteina_sec.pk,
            "opcao_vegana_id": self.vegano.pk,
            "guarnicao_id": self.guarnicao.pk,
            "acompanhamentos_ids": [self.acomp1.pk, self.acomp2.pk],
            "saladas_ids": [self.salada1.pk],
            "bebidas_ids": [self.bebida.pk],
            "sobremesas_ids": [self.fruta.pk],
        }
        resp = self.client.post(
            reverse("core:api_modelo_salvar"),
            data=json.dumps(payload_modelo),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        res_data = resp.json()
        self.assertTrue(res_data["sucesso"])
        modelo_id = res_data["modelo"]["id"]
        self.assertEqual(res_data["modelo"]["nome"], "Feijoada Universitária Especial")

        # 2. Listar modelos
        resp_list = self.client.get(reverse("core:api_modelos_list"))
        self.assertEqual(resp_list.status_code, 200)
        modelos = resp_list.json()["modelos"]
        self.assertTrue(any(m["nome"] == "Feijoada Universitária Especial" for m in modelos))

        # 3. Criar refeição a partir dos dados do modelo para uma data específica
        modelo_obj = RefeicaoPreProgramada.objects.get(pk=modelo_id)
        data_escolhida = "2026-11-20"
        payload_cardapio = {
            "data_refeicao": data_escolhida,
            "tipo_refeicao": modelo_obj.tipo_refeicao_padrao,
            "proteina_principal_id": modelo_obj.proteina_principal.pk,
            "proteina_secundaria_id": modelo_obj.proteina_secundaria.pk,
            "opcao_vegana_id": modelo_obj.opcao_vegana.pk,
            "guarnicao_id": modelo_obj.guarnicao.pk,
            "acompanhamentos_ids": [a.pk for a in modelo_obj.acompanhamentos.all()],
            "saladas_ids": [s.pk for s in modelo_obj.saladas.all()],
            "bebidas_ids": [b.pk for b in modelo_obj.bebidas.all()],
            "sobremesas_ids": [f.pk for f in modelo_obj.sobremesas.all()],
        }
        resp_cardapio = self.client.post(
            reverse("core:admin_cardapio_novo"),
            data=json.dumps(payload_cardapio),
            content_type="application/json",
        )
        self.assertEqual(resp_cardapio.status_code, 200)
        self.assertTrue(resp_cardapio.json()["sucesso"])

        cardapio_criado = CardapioRefeicao.objects.get(data_refeicao=data_escolhida, tipo_refeicao=TipoRefeicao.ALMOCO)
        self.assertEqual(cardapio_criado.proteina_principal, self.proteina)
        self.assertEqual(cardapio_criado.proteina_secundaria, self.proteina_sec)
        self.assertEqual(cardapio_criado.acompanhamentos.count(), 2)

        # 4. Desativar modelo
        resp_del = self.client.post(reverse("core:api_modelo_excluir", kwargs={"pk": modelo_id}))
        self.assertEqual(resp_del.status_code, 200)
        self.assertTrue(resp_del.json()["sucesso"])
        modelo_obj.refresh_from_db()
        self.assertFalse(modelo_obj.ativo)
