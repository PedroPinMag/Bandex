from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from core.constants import (
    CategoriaInsumo,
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
    ItemRequisicaoProducao,
    LoteInsumo,
    MovimentacaoEstoque,
    PerfilFuncionario,
    RequisicaoProducao,
)
from core.services.kitchen_requisition_service import KitchenRequisitionService
from core.services.stock_engine_service import (
    EstoqueException,
    EstoqueInsuficienteError,
    LoteInvalidoError,
    RequisicaoJaDispensadaError,
    StockEngineService,
)

User = get_user_model()


class StockEngineServiceTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="almoxarife",
            email="almoxarife@bandex.uf.br",
            password="pass",
        )
        self.perfil = PerfilFuncionario.objects.create(
            user=self.user,
            nome_completo="Carlos Almoxarife",
            pode_acessar_estoque=True,
            pode_acessar_cardapios=True,
        )

        self.local_seco = AlmoxarifadoLocal.objects.create(
            codigo="despensa-seca",
            nome="Despensa Seca Central",
            tipo=TipoLocalArmazenamento.SECO,
            capacidade_m3=Decimal("200.00"),
        )
        self.local_frio = AlmoxarifadoLocal.objects.create(
            codigo="camara-fria",
            nome="Câmara Frigorífica",
            tipo=TipoLocalArmazenamento.CAMARA_RESFRIADOS,
            temperatura_monitorada=True,
            temperatura_alvo_celsius=Decimal("2.0"),
            capacidade_m3=Decimal("90.00"),
        )

        self.fornecedor = Fornecedor.objects.create(
            razao_social="Alimentos do Brasil S.A.",
            nome_fantasia="Alimentos Brasil",
            cnpj="11.222.333/0001-44",
            email_pedidos="pedidos@alimentosbrasil.com.br",
        )

        self.insumo_arroz = Insumo.objects.create(
            codigo_sku="ARROZ-AGULHINHA-T1",
            nome="Arroz Agulhinha Tipo 1",
            categoria=CategoriaInsumo.GRAOS_CEREAIS,
            unidade_base=UnidadeBaseInsumo.KG,
            estoque_minimo=Decimal("100.000"),
            estoque_atual=Decimal("100.000"),
            custo_unitario=Decimal("10.0000"),
        )

        self.insumo_frango = Insumo.objects.create(
            codigo_sku="PEITO-FRANGO-CONG",
            nome="Peito de Frango Congelado",
            categoria=CategoriaInsumo.CARNES_AVES,
            unidade_base=UnidadeBaseInsumo.KG,
            estoque_minimo=Decimal("80.000"),
            estoque_atual=Decimal("0.000"),
            custo_unitario=Decimal("0.0000"),
        )

    def test_entrada_nf_cria_lotes_e_recalcula_pmp(self):
        """Verifica a criação do lote, movimentação no ledger e recálculo exato de PMP."""
        hoje = timezone.localtime(timezone.now()).date()
        validade = hoje + timedelta(days=180)

        dados_nf = {
            "fornecedor_id": self.fornecedor.pk,
            "numero_nota_fiscal": "NF-998877",
            "chave_acesso_nfe": "35261011222333000144550010009988771234567890",
            "data_emissao": hoje,
            "operador": self.user,
            "itens": [
                {
                    "insumo_id": self.insumo_arroz.pk,
                    "numero_lote": "LOTE-ARR-01",
                    "local_armazenamento_id": self.local_seco.pk,
                    "data_validade": validade,
                    "data_fabricacao": hoje - timedelta(days=10),
                    "quantidade": Decimal("50.000"),
                    "custo_unitario": Decimal("16.0000"),
                }
            ],
        }

        resultado = StockEngineService.registrar_entrada_nf(**dados_nf)

        # Insumo tinha 100kg @ 10.00 (R$ 1000). Entrou 50kg @ 16.00 (R$ 800).
        # Total = 150kg por R$ 1800 => PMP = 12.0000
        self.insumo_arroz.refresh_from_db()
        self.assertEqual(self.insumo_arroz.estoque_atual, Decimal("150.000"))
        self.assertEqual(self.insumo_arroz.preco_medio_ponderado, Decimal("12.0000"))

        # Lote criado
        lote = LoteInsumo.objects.filter(numero_lote="LOTE-ARR-01").first()
        self.assertIsNotNone(lote)
        self.assertEqual(lote.quantidade_inicial, Decimal("50.000"))
        self.assertEqual(lote.quantidade_atual, Decimal("50.000"))
        self.assertEqual(lote.status, StatusLote.ATIVO)

        # Ledger imutável
        mov = MovimentacaoEstoque.objects.filter(
            lote=lote,
            tipo=TipoMovimentacaoEstoque.ENTRADA_COMPRA,
        ).first()
        self.assertIsNotNone(mov)
        self.assertEqual(mov.quantidade, Decimal("50.000"))
        self.assertEqual(mov.saldo_lote_apos, Decimal("50.000"))
        self.assertEqual(mov.custo_unitario_aplicado, Decimal("16.0000"))
        self.assertEqual(mov.documento_fiscal, "NF NF-998877")

    def test_fefo_prioriza_lote_com_vencimento_mais_proximo(self):
        """O FEFO deve consumir primeiro o lote com menor data de validade."""
        hoje = timezone.localtime(timezone.now()).date()

        # Lote A vence em 10 dias
        lote_a = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            numero_lote="LOTE-FRANGO-PROXIMO",
            data_validade=hoje + timedelta(days=10),
            quantidade_inicial=Decimal("40.000"),
            quantidade_atual=Decimal("40.000"),
            custo_unitario_aquisicao=Decimal("20.0000"),
            status=StatusLote.ATIVO,
        )

        # Lote B vence em 30 dias
        lote_b = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            numero_lote="LOTE-FRANGO-DISTANTE",
            data_validade=hoje + timedelta(days=30),
            quantidade_inicial=Decimal("60.000"),
            quantidade_atual=Decimal("60.000"),
            custo_unitario_aquisicao=Decimal("22.0000"),
            status=StatusLote.ATIVO,
        )

        self.insumo_frango.estoque_atual = Decimal("100.000")
        self.insumo_frango.save()

        # Consome 25kg via FEFO
        movs = StockEngineService.debitar_insumo_fefo(
            insumo_id=self.insumo_frango.pk,
            quantidade=Decimal("25.000"),
            operador=self.user,
            tipo_movimentacao=TipoMovimentacaoEstoque.SAIDA_COZINHA,
            motivo="Preparo Almoço",
        )

        self.assertEqual(len(movs), 1)
        self.assertEqual(movs[0].lote, lote_a)
        self.assertEqual(movs[0].quantidade, Decimal("25.000"))

        lote_a.refresh_from_db()
        lote_b.refresh_from_db()
        self.assertEqual(lote_a.quantidade_atual, Decimal("15.000"))
        self.assertEqual(lote_a.status, StatusLote.ATIVO)
        self.assertEqual(lote_b.quantidade_atual, Decimal("60.000"))  # intocado

        self.insumo_frango.refresh_from_db()
        self.assertEqual(self.insumo_frango.estoque_atual, Decimal("75.000"))

    def test_fefo_consome_multiplos_lotes_quando_necessario(self):
        """Se a quantidade demandada supera o lote mais antigo, consome o próximo lote."""
        hoje = timezone.localtime(timezone.now()).date()

        lote_1 = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            numero_lote="LOTE-1",
            data_validade=hoje + timedelta(days=5),
            quantidade_inicial=Decimal("20.000"),
            quantidade_atual=Decimal("20.000"),
            custo_unitario_aquisicao=Decimal("20.0000"),
            status=StatusLote.ATIVO,
        )
        lote_2 = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            numero_lote="LOTE-2",
            data_validade=hoje + timedelta(days=15),
            quantidade_inicial=Decimal("50.000"),
            quantidade_atual=Decimal("50.000"),
            custo_unitario_aquisicao=Decimal("21.0000"),
            status=StatusLote.ATIVO,
        )

        self.insumo_frango.estoque_atual = Decimal("70.000")
        self.insumo_frango.save()

        # Baixa 35kg: consome 20kg do Lote 1 e 15kg do Lote 2
        movs = StockEngineService.debitar_insumo_fefo(
            insumo_id=self.insumo_frango.pk,
            quantidade=Decimal("35.000"),
            operador=self.user,
        )

        self.assertEqual(len(movs), 2)

        lote_1.refresh_from_db()
        lote_2.refresh_from_db()
        self.assertEqual(lote_1.quantidade_atual, Decimal("0.000"))
        self.assertEqual(lote_1.status, StatusLote.ESGOTADO)

        self.assertEqual(lote_2.quantidade_atual, Decimal("35.000"))
        self.assertEqual(lote_2.status, StatusLote.ATIVO)

        self.insumo_frango.refresh_from_db()
        self.assertEqual(self.insumo_frango.estoque_atual, Decimal("35.000"))

    def test_fefo_ignora_lote_vencido(self):
        """Lotes vencidos não podem ser consumidos no FEFO para preparo sanitário."""
        hoje = timezone.localtime(timezone.now()).date()

        lote_vencido = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            numero_lote="LOTE-VENCIDO",
            data_validade=hoje - timedelta(days=1),
            quantidade_inicial=Decimal("50.000"),
            quantidade_atual=Decimal("50.000"),
            custo_unitario_aquisicao=Decimal("19.0000"),
            status=StatusLote.ATIVO,
        )
        lote_valido = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            numero_lote="LOTE-VALIDO",
            data_validade=hoje + timedelta(days=10),
            quantidade_inicial=Decimal("30.000"),
            quantidade_atual=Decimal("30.000"),
            custo_unitario_aquisicao=Decimal("22.0000"),
            status=StatusLote.ATIVO,
        )

        self.insumo_frango.estoque_atual = Decimal("80.000")
        self.insumo_frango.save()

        # Tentativa de debitar 20kg
        movs = StockEngineService.debitar_insumo_fefo(
            insumo_id=self.insumo_frango.pk,
            quantidade=Decimal("20.000"),
            operador=self.user,
        )

        self.assertEqual(len(movs), 1)
        self.assertEqual(movs[0].lote, lote_valido)

        lote_vencido.refresh_from_db()
        self.assertEqual(lote_vencido.quantidade_atual, Decimal("50.000"))  # Intocado

    def test_debitar_estoque_insuficiente_lanca_excecao(self):
        """Tentativa de debitar além do saldo válido lança EstoqueInsuficienteError e faz rollback."""
        hoje = timezone.localtime(timezone.now()).date()

        lote = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_frio,
            numero_lote="LOTE-PEQUENO",
            data_validade=hoje + timedelta(days=10),
            quantidade_inicial=Decimal("10.000"),
            quantidade_atual=Decimal("10.000"),
            custo_unitario_aquisicao=Decimal("20.0000"),
            status=StatusLote.ATIVO,
        )

        with self.assertRaises(EstoqueInsuficienteError):
            StockEngineService.debitar_insumo_fefo(
                insumo_id=self.insumo_frango.pk,
                quantidade=Decimal("50.000"),
                operador=self.user,
            )

        # Saldo inalterado
        lote.refresh_from_db()
        self.assertEqual(lote.quantidade_atual, Decimal("10.000"))

    def test_registrar_perda_avaria(self):
        """Registra perda sanitária com motivo e tipo PERDA_AVARIA."""
        hoje = timezone.localtime(timezone.now()).date()

        lote = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-ARROZ-AVARIA",
            data_validade=hoje + timedelta(days=90),
            quantidade_inicial=Decimal("50.000"),
            quantidade_atual=Decimal("50.000"),
            custo_unitario_aquisicao=Decimal("10.0000"),
            status=StatusLote.ATIVO,
        )

        mov = StockEngineService.registrar_perda_avaria(
            lote_id=lote.pk,
            quantidade=Decimal("8.000"),
            motivo="Saco rasgado com umidade no transporte interno",
            operador=self.user,
        )

        self.assertEqual(mov.tipo, TipoMovimentacaoEstoque.PERDA_AVARIA)
        self.assertEqual(mov.tipo_movimentacao, TipoMovimentacaoEstoque.PERDA_AVARIA)
        self.assertEqual(mov.quantidade, Decimal("8.000"))
        self.assertEqual(mov.saldo_lote_apos, Decimal("42.000"))

        lote.refresh_from_db()
        self.assertEqual(lote.quantidade_atual, Decimal("42.000"))

    def test_transferir_lote_local(self):
        """Transfere lote entre locais e audita no ledger."""
        hoje = timezone.localtime(timezone.now()).date()

        lote = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-TRANSF",
            data_validade=hoje + timedelta(days=60),
            quantidade_inicial=Decimal("30.000"),
            quantidade_atual=Decimal("30.000"),
            custo_unitario_aquisicao=Decimal("10.0000"),
            status=StatusLote.ATIVO,
        )

        mov = StockEngineService.transferir_lote_local(
            lote_id=lote.pk,
            novo_local_id=self.local_frio.pk,
            operador=self.user,
            motivo="Reorganização de espaço no almoxarifado",
        )

        lote.refresh_from_db()
        self.assertEqual(lote.local_armazenamento, self.local_frio)
        self.assertEqual(mov.tipo, TipoMovimentacaoEstoque.TRANSFERENCIA_ENTRE_LOCAIS)

    def test_obter_resumo_kpis_almoxarifado(self):
        """Calcula os KPIs do almoxarifado corretamente."""
        hoje = timezone.localtime(timezone.now()).date()

        # Insumo com saldo e custo
        LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-KPI-1",
            data_validade=hoje + timedelta(days=5),  # Vence em 5 dias (< 7 dias)
            quantidade_inicial=Decimal("50.000"),
            quantidade_atual=Decimal("50.000"),
            custo_unitario_aquisicao=Decimal("10.0000"),
            status=StatusLote.ATIVO,
        )

        kpis = StockEngineService.obter_resumo_kpis_almoxarifado()

        self.assertIn("capital_imobilizado_reais", kpis)
        self.assertIn("lotes_vencendo_7_dias", kpis)
        self.assertGreaterEqual(kpis["lotes_vencendo_7_dias"], 1)


class KitchenRequisitionServiceTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="nutri_req",
            email="nutri_req@bandex.uf.br",
            password="pass",
        )
        self.perfil = PerfilFuncionario.objects.create(
            user=self.user,
            nome_completo="Dra. Vanessa Nutri",
            pode_acessar_estoque=True,
            pode_acessar_cardapios=True,
        )

        self.local_seco = AlmoxarifadoLocal.objects.create(
            codigo="despensa-cozinha",
            nome="Despensa Cozinha",
            tipo=TipoLocalArmazenamento.SECO,
            capacidade_m3=Decimal("100.00"),
        )

        self.fornecedor = Fornecedor.objects.create(
            razao_social="Cereais Unidos S.A.",
            cnpj="22.333.444/0001-55",
        )

        self.insumo_arroz = Insumo.objects.create(
            codigo_sku="ARR-BRANCO",
            nome="Arroz Branco Polido",
            categoria=CategoriaInsumo.GRAOS_CEREAIS,
            unidade_base=UnidadeBaseInsumo.KG,
            estoque_atual=Decimal("200.000"),
            custo_unitario=Decimal("8.0000"),
        )

        self.insumo_oleo = Insumo.objects.create(
            codigo_sku="OLEO-SOJA",
            nome="Óleo de Soja",
            categoria=CategoriaInsumo.LATICINIOS_OLEOS,
            unidade_base=UnidadeBaseInsumo.L,
            estoque_atual=Decimal("50.000"),
            custo_unitario=Decimal("7.5000"),
        )

        # Pratos básicos para o Cardápio
        self.comp_prot = ComponenteCardapio.objects.create(
            nome="Frango Grelhado Teste",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=Decimal("220.00"),
        )
        self.comp_veg = ComponenteCardapio.objects.create(
            nome="Almôndega de Soja Teste",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=Decimal("160.00"),
        )
        self.comp_guarn = ComponenteCardapio.objects.create(
            nome="Purê de Batatas Teste",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("110.00"),
        )

        # Componente de Cardápio com FTP (Arroz Branco Cozido)
        self.comp_arroz = ComponenteCardapio.objects.create(
            nome="Arroz Branco Simples",
            tipo=TipoComponenteCardapio.ACOMPANHAMENTO,
            valor_energetico_kcal=Decimal("130.00"),
        )
        # 1 porção consome 0.080 kg de arroz bruto e 0.005 L de óleo
        ComponenteIngrediente.objects.create(
            componente=self.comp_arroz,
            insumo=self.insumo_arroz,
            quantidade_liquida_porcao=Decimal("0.0800"),
            quantidade_bruta_porcao=Decimal("0.0800"),
        )
        ComponenteIngrediente.objects.create(
            componente=self.comp_arroz,
            insumo=self.insumo_oleo,
            quantidade_liquida_porcao=Decimal("0.0050"),
            quantidade_bruta_porcao=Decimal("0.0050"),
        )

        # Cardápio planejado
        self.hoje = timezone.localtime(timezone.now()).date() + timedelta(days=1)
        self.cardapio = CardapioRefeicao.objects.create(
            data_refeicao=self.hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=self.comp_prot,
            opcao_vegana=self.comp_veg,
            guarnicao=self.comp_guarn,
        )
        self.cardapio.acompanhamentos.add(self.comp_arroz)

    def test_gerar_requisicao_de_cardapio_via_ftp(self):
        """Gera requisição explodindo itens da FTP com a quantidade de comensais informada."""
        comensais = 1000

        requisicao = KitchenRequisitionService.gerar_requisicao_de_cardapio(
            cardapio_id=self.cardapio.pk,
            nutricionista=self.user,
            comensais_previstos=comensais,
        )

        self.assertIsNotNone(requisicao)
        self.assertEqual(requisicao.cardapio, self.cardapio)
        self.assertEqual(requisicao.comensais_previstos, 1000)
        self.assertEqual(requisicao.status, StatusRequisicaoProducao.APROVADA)

        # Itens explodidos:
        # Arroz: 1000 * 0.080 = 80.000 kg
        # Óleo: 1000 * 0.005 = 5.000 L
        item_arroz = requisicao.itens.filter(insumo=self.insumo_arroz).first()
        self.assertIsNotNone(item_arroz)
        self.assertEqual(item_arroz.quantidade_teorica_calculada, Decimal("80.000"))

        item_oleo = requisicao.itens.filter(insumo=self.insumo_oleo).first()
        self.assertIsNotNone(item_oleo)
        self.assertEqual(item_oleo.quantidade_teorica_calculada, Decimal("5.000"))

    def test_consultar_disponibilidade_requisicao(self):
        """Diagnóstico identifica se todos os insumos possuem saldo suficiente em lotes válidos."""
        requisicao = KitchenRequisitionService.gerar_requisicao_de_cardapio(
            cardapio_id=self.cardapio.pk,
            nutricionista=self.user,
            comensais_previstos=500,  # Arroz: 40kg, Óleo: 2.5L
        )

        # Sem lotes cadastrados => pronto_para_dispensa deve ser False
        diag = KitchenRequisitionService.consultar_disponibilidade_requisicao(requisicao.pk)
        self.assertFalse(diag["pronto_para_dispensa"])
        self.assertEqual(diag["total_itens_com_deficit"], 2)

        # Cadastra lotes válidos suficientes
        LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-ARR-REQ",
            data_validade=self.hoje + timedelta(days=30),
            quantidade_inicial=Decimal("50.000"),
            quantidade_atual=Decimal("50.000"),
            custo_unitario_aquisicao=Decimal("8.0000"),
            status=StatusLote.ATIVO,
        )
        LoteInsumo.objects.create(
            insumo=self.insumo_oleo,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-OLEO-REQ",
            data_validade=self.hoje + timedelta(days=60),
            quantidade_inicial=Decimal("10.000"),
            quantidade_atual=Decimal("10.000"),
            custo_unitario_aquisicao=Decimal("7.5000"),
            status=StatusLote.ATIVO,
        )

        diag_apos = KitchenRequisitionService.consultar_disponibilidade_requisicao(requisicao.pk)
        self.assertTrue(diag_apos["pronto_para_dispensa"])
        self.assertEqual(diag_apos["total_itens_com_deficit"], 0)

    def test_dispensar_requisicao_producao_executa_fefo(self):
        """Dispensar requisição consome os lotes pelo FEFO e marca como DISPENSADA."""
        requisicao = KitchenRequisitionService.gerar_requisicao_de_cardapio(
            cardapio_id=self.cardapio.pk,
            nutricionista=self.user,
            comensais_previstos=500,  # Arroz: 40kg, Óleo: 2.5L
        )

        lote_arroz = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-DISP-ARR",
            data_validade=self.hoje + timedelta(days=30),
            quantidade_inicial=Decimal("100.000"),
            quantidade_atual=Decimal("100.000"),
            custo_unitario_aquisicao=Decimal("8.0000"),
            status=StatusLote.ATIVO,
        )
        lote_oleo = LoteInsumo.objects.create(
            insumo=self.insumo_oleo,
            fornecedor=self.fornecedor,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-DISP-OLEO",
            data_validade=self.hoje + timedelta(days=60),
            quantidade_inicial=Decimal("20.000"),
            quantidade_atual=Decimal("20.000"),
            custo_unitario_aquisicao=Decimal("7.5000"),
            status=StatusLote.ATIVO,
        )

        res = KitchenRequisitionService.dispensar_requisicao_producao(
            requisicao_id=requisicao.pk,
            almoxarife=self.user,
        )

        self.assertEqual(res["status"], StatusRequisicaoProducao.DISPENSADA)

        # Lotes baixados
        lote_arroz.refresh_from_db()
        self.assertEqual(lote_arroz.quantidade_atual, Decimal("60.000"))  # 100 - 40

        lote_oleo.refresh_from_db()
        self.assertEqual(lote_oleo.quantidade_atual, Decimal("17.500"))  # 20 - 2.5

        # Requisicao status e itens
        requisicao.refresh_from_db()
        self.assertEqual(requisicao.status, StatusRequisicaoProducao.DISPENSADA)
        for item in requisicao.itens.all():
            self.assertEqual(item.quantidade_efetivamente_entregue, item.quantidade_teorica_calculada)

        # Tentativa de dispensar novamente lança RequisicaoJaDispensadaError
        with self.assertRaises(RequisicaoJaDispensadaError):
            KitchenRequisitionService.dispensar_requisicao_producao(
                requisicao_id=requisicao.pk,
                almoxarife=self.user,
            )
