from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.constants import (
    CategoriaInsumo,
    StatusInventario,
    StatusLote,
    StatusRequisicaoProducao,
    TipoComponenteCardapio,
    TipoLocalArmazenamento,
    TipoMovimentacaoEstoque,
    TipoRefeicao,
    UnidadeBaseInsumo,
)
from core.models import (
    AlmoxarifadoLocal,
    CardapioRefeicao,
    ComponenteCardapio,
    ComponenteIngrediente,
    Fornecedor,
    Insumo,
    InventarioEstoque,
    ItemInventario,
    LoteInsumo,
    MovimentacaoEstoque,
    PerfilFuncionario,
    RequisicaoProducao,
)

User = get_user_model()


class EstoqueFase4ViewsTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="almoxarife_tela",
            email="almoxarife_tela@bandex.uf.br",
            password="pass",
        )
        self.perfil = PerfilFuncionario.objects.create(
            user=self.user,
            nome_completo="Carlos Almoxarife Telas",
            pode_acessar_estoque=True,
            pode_acessar_cardapios=True,
        )

        self.user_sem_permissao = User.objects.create_user(
            username="operador_portaria",
            email="portaria@bandex.uf.br",
            password="pass",
        )
        self.perfil_sem_permissao = PerfilFuncionario.objects.create(
            user=self.user_sem_permissao,
            nome_completo="Operador Apenas Catraca",
            pode_acessar_catraca=True,
            pode_acessar_estoque=False,
        )

        self.local_seco = AlmoxarifadoLocal.objects.create(
            codigo="despensa-seca-f4",
            nome="Despensa Seca Fase 4",
            tipo=TipoLocalArmazenamento.SECO,
            capacidade_m3=Decimal("150.00"),
        )

        self.fornecedor = Fornecedor.objects.create(
            razao_social="Distribuidora de Alimentos F4 Ltda",
            nome_fantasia="Alimentos F4",
            cnpj="33.444.555/0001-66",
        )

        self.insumo_feijao = Insumo.objects.create(
            codigo_sku="FEIJAO-CARIOCA",
            nome="Feijão Carioca Tipo 1",
            categoria=CategoriaInsumo.GRAOS_CEREAIS,
            unidade_base=UnidadeBaseInsumo.KG,
            estoque_minimo=Decimal("50.000"),
            estoque_atual=Decimal("80.000"),
            custo_unitario=Decimal("9.0000"),
        )

        self.hoje = timezone.localtime(timezone.now()).date()

        self.lote_feijao = LoteInsumo.objects.create(
            insumo=self.insumo_feijao,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-FEIJAO-01",
            data_validade=self.hoje + timedelta(days=60),
            quantidade_inicial=Decimal("80.000"),
            quantidade_atual=Decimal("80.000"),
            custo_unitario_aquisicao=Decimal("9.0000"),
            status=StatusLote.ATIVO,
        )

    def test_dashboard_estoque_permissao_e_renderizacao(self):
        """Usuário autorizado acessa o dashboard; usuário sem permissão é barrado."""
        url = reverse("core:estoque_hub")

        # 1. Sem login -> redireciona para login
        resp_anon = self.client.get(url)
        self.assertEqual(resp_anon.status_code, 302)

        # 2. Usuário sem permissão -> redireciona para portal com mensagem
        self.client.force_login(self.user_sem_permissao)
        resp_bloq = self.client.get(url)
        self.assertEqual(resp_bloq.status_code, 302)
        self.assertEqual(resp_bloq.url, reverse("core:portal"))

        # 3. Usuário com permissão -> HTTP 200 e dados no contexto
        self.client.force_login(self.user)
        resp_ok = self.client.get(url)
        self.assertEqual(resp_ok.status_code, 200)
        self.assertContains(resp_ok, "Almoxarifado")
        self.assertContains(resp_ok, "Controle de Estoque")
        self.assertContains(resp_ok, "Feijão Carioca Tipo 1")
        self.assertIn("kpis", resp_ok.context)
        self.assertGreaterEqual(resp_ok.context["kpis"]["capital_imobilizado_reais"], 0)

    def test_dashboard_estoque_filtros_busca(self):
        """Busca textual e filtros de categoria refinam os insumos na tabela."""
        self.client.force_login(self.user)
        url = reverse("core:estoque_hub")

        # Busca por termo existente
        resp = self.client.get(url, {"q": "Carioca"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Feijão Carioca Tipo 1")

        # Busca por termo inexistente
        resp_vazia = self.client.get(url, {"q": "InsumoInexistente999"})
        self.assertEqual(resp_vazia.status_code, 200)
        self.assertContains(resp_vazia, "Nenhum insumo encontrado")

    def test_entrada_nf_view_get_e_post(self):
        """GET renderiza o formulário; POST registra os lotes e recalcula PMP."""
        self.client.force_login(self.user)
        url = reverse("core:estoque_entrada_nf")

        # GET
        resp_get = self.client.get(url)
        self.assertEqual(resp_get.status_code, 200)
        self.assertContains(resp_get, "Recebimento Físico")
        self.assertContains(resp_get, "Entrada de NF-e")

        # POST
        dados_post = {
            "fornecedor_id": self.fornecedor.pk,
            "numero_nota_fiscal": "NF-TESTE-444",
            "chave_acesso_nfe": "35261033444555000166550010000004441234567890",
            "data_emissao": self.hoje.isoformat(),
            "item_insumo_id[]": [self.insumo_feijao.pk],
            "item_lote[]": ["LOTE-POST-01"],
            "item_local_id[]": [self.local_seco.pk],
            "item_quantidade[]": ["40.000"],
            "item_custo[]": ["12.0000"],
            "item_validade[]": [(self.hoje + timedelta(days=120)).isoformat()],
            "item_fabricacao[]": [self.hoje.isoformat()],
        }

        resp_post = self.client.post(url, dados_post)
        self.assertEqual(resp_post.status_code, 302)
        self.assertRedirects(resp_post, reverse("core:estoque_hub"))

        # Insumo tinha 80kg @ 9.00 (R$ 720). Entrou 40kg @ 12.00 (R$ 480).
        # Total = 120kg por R$ 1200 => PMP = 10.0000
        self.insumo_feijao.refresh_from_db()
        self.assertEqual(self.insumo_feijao.estoque_atual, Decimal("120.000"))
        self.assertEqual(self.insumo_feijao.custo_unitario, Decimal("10.0000"))

        # Lote criado
        lote_novo = LoteInsumo.objects.filter(numero_lote="LOTE-POST-01").first()
        self.assertIsNotNone(lote_novo)
        self.assertEqual(lote_novo.quantidade_atual, Decimal("40.000"))

    def test_registro_avaria_view_get_e_post(self):
        """GET renderiza os lotes; POST efetua a dedução e gera lançamento no ledger."""
        self.client.force_login(self.user)
        url = reverse("core:estoque_avaria_nova")

        # GET
        resp_get = self.client.get(url)
        self.assertEqual(resp_get.status_code, 200)
        self.assertContains(resp_get, "Registro de Perdas, Avarias")
        self.assertContains(resp_get, "Descarte")

        # POST
        dados_avaria = {
            "lote_id": self.lote_feijao.pk,
            "quantidade": "10.000",
            "tipo_perda": "Quebra ou Rasgo de Embalagem",
            "justificativa": "Saco furado na estante 3.",
        }

        resp_post = self.client.post(url, dados_avaria)
        self.assertEqual(resp_post.status_code, 302)
        self.assertRedirects(resp_post, reverse("core:estoque_hub"))

        self.lote_feijao.refresh_from_db()
        self.assertEqual(self.lote_feijao.quantidade_atual, Decimal("70.000"))  # 80 - 10

        self.insumo_feijao.refresh_from_db()
        self.assertEqual(self.insumo_feijao.estoque_atual, Decimal("70.000"))

        # Movimentação no ledger
        mov = MovimentacaoEstoque.objects.filter(
            lote=self.lote_feijao,
            tipo=TipoMovimentacaoEstoque.SAIDA_AVARIA,
        ).first()
        self.assertIsNotNone(mov)
        self.assertEqual(mov.quantidade, Decimal("10.000"))

    def test_requisicoes_producao_view_e_geracao(self):
        """Gera requisição a partir de cardápio via POST na lista de requisições."""
        self.client.force_login(self.user)

        # Monta pratos para Cardapio
        prot = ComponenteCardapio.objects.create(
            nome="Carne Cozida F4",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=Decimal("250.00"),
        )
        veg = ComponenteCardapio.objects.create(
            nome="Lentilha F4",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=Decimal("180.00"),
        )
        guarn = ComponenteCardapio.objects.create(
            nome="Farofa F4",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("120.00"),
        )
        cardapio = CardapioRefeicao.objects.create(
            data_refeicao=self.hoje + timedelta(days=2),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=prot,
            opcao_vegana=veg,
            guarnicao=guarn,
        )
        # Adiciona ingrediente na FTP da guarnição
        ComponenteIngrediente.objects.create(
            componente=guarn,
            insumo=self.insumo_feijao,
            quantidade_liquida_porcao=Decimal("0.0500"),
            quantidade_bruta_porcao=Decimal("0.0500"),
        )

        url_list = reverse("core:estoque_requisicoes")
        resp_get = self.client.get(url_list)
        self.assertEqual(resp_get.status_code, 200)

        # POST para gerar requisição
        resp_post = self.client.post(url_list, {
            "cardapio_id": cardapio.pk,
            "comensais_previstos": 600,
        })
        self.assertEqual(resp_post.status_code, 302)

        req = RequisicaoProducao.objects.filter(cardapio=cardapio).first()
        self.assertIsNotNone(req)
        self.assertEqual(req.comensais_previstos, 600)

        # Verifica detalhe e dispensa
        url_detail = reverse("core:estoque_requisicao_detail", kwargs={"pk": req.pk})
        resp_det = self.client.get(url_detail)
        self.assertEqual(resp_det.status_code, 200)
        self.assertContains(resp_det, req.codigo)

        # POST para dispensar (FEFO)
        resp_disp = self.client.post(url_detail)
        self.assertEqual(resp_disp.status_code, 302)

        req.refresh_from_db()
        self.assertEqual(req.status, StatusRequisicaoProducao.ENTREGUE)

    def test_insumo_lotes_detail_view(self):
        """Visualização de lotes e histórico contábil de um insumo específico."""
        self.client.force_login(self.user)
        url = reverse("core:estoque_insumo_lotes", kwargs={"pk": self.insumo_feijao.pk})

        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.insumo_feijao.nome)
        self.assertContains(resp, self.lote_feijao.numero_lote)

    def test_inventario_abertura_e_contagem(self):
        """Abertura de auditoria física e conciliação com aprovação gerencial."""
        self.client.force_login(self.user)
        url_inv_list = reverse("core:estoque_inventario")

        # 1. Abertura de Inventário
        resp_abrir = self.client.post(url_inv_list, {
            "local_id": self.local_seco.pk,
            "observacoes": "Auditoria de teste Fase 4",
        })
        self.assertEqual(resp_abrir.status_code, 302)

        inv = InventarioEstoque.objects.filter(local=self.local_seco).first()
        self.assertIsNotNone(inv)
        self.assertEqual(inv.status, StatusInventario.ABERTO)
        self.assertEqual(inv.itens.count(), 1)  # Lote feijão alocado

        item_inv = inv.itens.first()
        url_contagem = reverse("core:estoque_inventario_contagem", kwargs={"pk": inv.pk})

        # 2. Tela de Contagem
        resp_cont = self.client.get(url_contagem)
        self.assertEqual(resp_cont.status_code, 200)
        self.assertContains(resp_cont, inv.codigo)

        # 3. Salvar contagem física com divergência (Sistema=80kg, Físico=75kg -> Falta de 5kg)
        resp_salvar = self.client.post(url_contagem, {
            "acao": "salvar",
            "item_id[]": [item_inv.pk],
            "quantidade_contada[]": ["75.000"],
        })
        self.assertEqual(resp_salvar.status_code, 302)

        item_inv.refresh_from_db()
        self.assertEqual(item_inv.saldo_fisico_contado, Decimal("75.000"))
        self.assertEqual(item_inv.divergencia_quantidade, Decimal("-5.000"))

        # 4. Aprovação gerencial -> Atualiza saldo real e gera ajuste no ledger
        resp_aprovar = self.client.post(url_contagem, {
            "acao": "aprovar",
            "item_id[]": [item_inv.pk],
            "quantidade_contada[]": ["75.000"],
        })
        self.assertEqual(resp_aprovar.status_code, 302)

        inv.refresh_from_db()
        self.assertEqual(inv.status, StatusInventario.APROVADO)

        # Saldo do lote ajustado
        self.lote_feijao.refresh_from_db()
        self.assertEqual(self.lote_feijao.quantidade_atual, Decimal("75.000"))

        # Saldo do insumo ajustado
        self.insumo_feijao.refresh_from_db()
        self.assertEqual(self.insumo_feijao.estoque_atual, Decimal("75.000"))

        # Lançamento contábil de ajuste gerado
        mov_ajuste = MovimentacaoEstoque.objects.filter(
            lote=self.lote_feijao,
            tipo=TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_FALTA,
        ).first()
        self.assertIsNotNone(mov_ajuste)
        self.assertEqual(mov_ajuste.quantidade, Decimal("5.000"))
