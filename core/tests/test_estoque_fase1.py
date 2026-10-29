from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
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
    Fornecedor,
    Insumo,
    InventarioEstoque,
    ItemInventario,
    ItemRequisicaoProducao,
    LoteInsumo,
    MovimentacaoEstoque,
    PerfilFuncionario,
    RequisicaoProducao,
)

User = get_user_model()


class EstoqueFase1ModelsTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="nutricionista",
            email="nutri@bandex.uf.br",
            password="password123",
        )
        self.perfil = PerfilFuncionario.objects.create(
            user=self.user,
            nome_completo="Dra. Roberta Nutricionista",
            pode_acessar_cardapios=True,
            pode_acessar_estoque=True,
        )

        self.local_seco = AlmoxarifadoLocal.objects.create(
            codigo="despensa-seca-teste",
            nome="Despensa Seca Teste",
            tipo=TipoLocalArmazenamento.SECO,
            capacidade_m3=Decimal("150.00"),
        )
        self.local_frio = AlmoxarifadoLocal.objects.create(
            codigo="camara-fria-teste",
            nome="Câmara Fria Teste",
            tipo=TipoLocalArmazenamento.CAMARA_CONGELADOS,
            temperatura_monitorada=True,
            temperatura_alvo_celsius=Decimal("-18.0"),
            capacidade_m3=Decimal("80.00"),
        )

        self.fornecedor = Fornecedor.objects.create(
            razao_social="Distribuidora de Carnes e Cereais S.A.",
            nome_fantasia="Cereais & Carnes Brasil",
            cnpj="99.888.777/0001-66",
            email_pedidos="pedidos@ccbrasil.com.br",
            telefone_contato="(11) 9999-8888",
            lead_time_padrao_dias=2,
        )

        self.insumo_arroz = Insumo.objects.create(
            codigo_sku="TEST-ARROZ-01",
            nome="Arroz Branco Polido Teste",
            categoria=CategoriaInsumo.GRAOS_CEREAIS,
            unidade_base=UnidadeBaseInsumo.KG,
            fator_correcao=Decimal("1.000"),
            fator_coccao=Decimal("2.500"),
            custo_unitario=Decimal("5.0000"),
            estoque_atual=Decimal("500.000"),
            estoque_minimo=Decimal("100.000"),
        )

        self.insumo_carne = Insumo.objects.create(
            codigo_sku="TEST-CARNE-01",
            nome="Alcatra Bovina Congelada Teste",
            categoria=CategoriaInsumo.CARNES_AVES,
            unidade_base=UnidadeBaseInsumo.KG,
            fator_correcao=Decimal("1.120"),
            fator_coccao=Decimal("0.780"),
            custo_unitario=Decimal("38.0000"),
            estoque_atual=Decimal("200.000"),
            estoque_minimo=Decimal("50.000"),
        )

    def test_almoxarifado_local_criacao_e_str(self):
        self.assertEqual(str(self.local_frio), "Câmara Fria Teste (Câmara de Congelados (-18°C) - Carnes e Aves)")
        self.assertTrue(self.local_frio.temperatura_monitorada)
        self.assertEqual(self.local_frio.temperatura_alvo_celsius, Decimal("-18.0"))

    def test_fornecedor_criacao_e_unicidade_cnpj(self):
        self.assertEqual(str(self.fornecedor), "Cereais & Carnes Brasil (CNPJ: 99.888.777/0001-66)")
        with self.assertRaises(IntegrityError):
            Fornecedor.objects.create(
                razao_social="Outro Fornecedor com Mesmo CNPJ",
                nome_fantasia="Clone",
                cnpj="99.888.777/0001-66",
            )

    def test_lote_insumo_criacao_e_propriedade_is_vencido(self):
        hoje = timezone.now().date()
        lote_valido = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            numero_lote="LT-ARROZ-2026-A",
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            data_fabricacao=hoje - timedelta(days=30),
            data_validade=hoje + timedelta(days=90),
            quantidade_inicial=Decimal("300.000"),
            quantidade_atual=Decimal("300.000"),
            custo_unitario_aquisicao=Decimal("4.8000"),
            status=StatusLote.ATIVO,
        )
        self.assertFalse(lote_valido.is_vencido)

        lote_vencido = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            numero_lote="LT-ARROZ-2026-VENC",
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            data_fabricacao=hoje - timedelta(days=120),
            data_validade=hoje - timedelta(days=2),
            quantidade_inicial=Decimal("50.000"),
            quantidade_atual=Decimal("50.000"),
            custo_unitario_aquisicao=Decimal("4.5000"),
            status=StatusLote.VENCIDO,
        )
        self.assertTrue(lote_vencido.is_vencido)

    def test_movimentacao_estoque_ledger_auditavel(self):
        hoje = timezone.now().date()
        lote = LoteInsumo.objects.create(
            insumo=self.insumo_carne,
            numero_lote="LT-CARNE-001",
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            data_validade=hoje + timedelta(days=60),
            quantidade_inicial=Decimal("100.000"),
            quantidade_atual=Decimal("100.000"),
            custo_unitario_aquisicao=Decimal("38.0000"),
        )

        mov = MovimentacaoEstoque.objects.create(
            insumo=self.insumo_carne,
            lote=lote,
            local_origem=self.local_frio,
            tipo=TipoMovimentacaoEstoque.SAIDA_COZINHA,
            quantidade=Decimal("25.000"),
            saldo_anterior=Decimal("200.000"),
            saldo_posterior=Decimal("175.000"),
            custo_unitario_momento=Decimal("38.0000"),
            valor_total_movimento=Decimal("950.00"),
            documento_fiscal="REQ-COZ-20261029",
            operador=self.user,
            observacao_motivo="Baixa para preparação do Almoço.",
        )

        self.assertEqual(mov.saldo_anterior - mov.quantidade, mov.saldo_posterior)
        self.assertEqual(mov.operador.username, "nutricionista")
        self.assertIn("Saída para Produção", str(mov))

    def test_requisicao_producao_e_itens(self):
        hoje = timezone.now().date()

        # Cria componentes culinários para o cardápio
        prot = ComponenteCardapio.objects.create(
            nome="Bife Acebolado Teste",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=Decimal("280.00"),
        )
        veg = ComponenteCardapio.objects.create(
            nome="Tofu Teste",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=Decimal("150.00"),
        )
        guarn = ComponenteCardapio.objects.create(
            nome="Batata Teste",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("120.00"),
        )

        cardapio = CardapioRefeicao.objects.create(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=prot,
            opcao_vegana=veg,
            guarnicao=guarn,
        )

        requisicao = RequisicaoProducao.objects.create(
            codigo="REQ-20261029-ALMOCO",
            cardapio=cardapio,
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            comensais_previstos=1250,
            status=StatusRequisicaoProducao.RASCUNHO,
            nutricionista_responsavel=self.user,
        )

        item = ItemRequisicaoProducao.objects.create(
            requisicao=requisicao,
            insumo=self.insumo_carne,
            quantidade_teorica_calculada=Decimal("150.000"),
        )

        self.assertEqual(requisicao.itens.count(), 1)
        self.assertEqual(item.requisicao, requisicao)
        self.assertEqual(requisicao.status, StatusRequisicaoProducao.RASCUNHO)

    def test_inventario_estoque_e_itens(self):
        inventario = InventarioEstoque.objects.create(
            codigo="INV-2026-SECO-01",
            local=self.local_seco,
            status=StatusInventario.ABERTO,
            responsavel_abertura=self.user,
        )

        item_inv = ItemInventario.objects.create(
            inventario=inventario,
            insumo=self.insumo_arroz,
            saldo_sistema_congelado=Decimal("500.000"),
            saldo_fisico_contado=Decimal("492.000"),
            diferenca=Decimal("-8.000"),
            custo_unitario_momento=Decimal("5.0000"),
        )

        self.assertEqual(inventario.itens_contados.count(), 1)
        self.assertEqual(item_inv.diferenca, Decimal("-8.000"))

    def test_perfil_funcionario_novas_permissoes(self):
        self.assertTrue(self.perfil.pode_acessar_cardapios)
        self.assertTrue(self.perfil.pode_acessar_estoque)

    def test_seed_estoque_fase1_idempotencia(self):
        # Executa o comando de seed duas vezes seguidas para garantir idempotência sem duplicidade de CNPJs ou slugs
        call_command("seed_estoque_fase1")
        total_locais_1 = AlmoxarifadoLocal.objects.count()
        total_forn_1 = Fornecedor.objects.count()

        call_command("seed_estoque_fase1")
        total_locais_2 = AlmoxarifadoLocal.objects.count()
        total_forn_2 = Fornecedor.objects.count()

        self.assertEqual(total_locais_1, total_locais_2)
        self.assertEqual(total_forn_1, total_forn_2)
        self.assertGreaterEqual(LoteInsumo.objects.count(), 1)
        self.assertGreaterEqual(MovimentacaoEstoque.objects.count(), 1)
