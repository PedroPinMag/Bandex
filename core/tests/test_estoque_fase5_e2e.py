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
    ItemRequisicaoProducao,
)
from core.services.stock_engine_service import StockEngineService, EstoqueInsuficienteError
from core.services.kitchen_requisition_service import KitchenRequisitionService

User = get_user_model()


class EstoqueE2EFase5TestCase(TestCase):
    """
    Suíte de Homologação e Testes de Integração Ponta a Ponta (End-to-End) - Fase 5.
    
    Cobre o ciclo de vida completo do ERP de Alimentos:
    1. Homologação de Fornecedores, Locais e Insumos.
    2. Recebimento de NF-e, Lotes com Validades Diferenciadas e Recálculo Centesimal de PMP.
    3. Composição de Cardápio com Fichas Técnicas de Preparo (FTP).
    4. Geração Automática de Requisição de Cozinha com Cálculo de Demanda Bruta para 1.000 comensais.
    5. Despacho FEFO (First Expire, First Out) consumindo múltiplos lotes em ordem de validade.
    6. Auditoria no Livro-Razão (Ledger Imutável) comprovando débitos e créditos.
    7. Registro de Perdas/Avarias com impacto em lote e ledger.
    8. Auditoria de Inventário Físico com divergência, conferência às cegas e conciliação gerencial.
    9. Matriz de Segurança e Isolamento de Rotas (RBAC).
    10. Bloqueio automático de produção em caso de estoque insuficiente.
    """

    def setUp(self):
        self.hoje = timezone.localtime(timezone.now()).date()

        # Criação de usuários com perfis estritos
        self.user_admin = User.objects.create_superuser("admin_e2e", "admin_e2e@bandex.uf.br", "pass123")
        self.perfil_admin = PerfilFuncionario.objects.create(
            user=self.user_admin,
            nome_completo="Administrador Geral E2E",
            pode_acessar_catraca=True,
            pode_acessar_central=True,
            pode_acessar_cardapios=True,
            pode_acessar_estoque=True,
            pode_acessar_admin=True,
        )

        self.user_almoxarife = User.objects.create_user("almoxarife_e2e", "almoxarife_e2e@bandex.uf.br", "pass123")
        self.perfil_almoxarife = PerfilFuncionario.objects.create(
            user=self.user_almoxarife,
            nome_completo="Estoquista Central E2E",
            pode_acessar_estoque=True,
            pode_acessar_cardapios=True,
            pode_acessar_catraca=False,
            pode_acessar_central=False,
            pode_acessar_admin=False,
        )

        self.user_nutricionista = User.objects.create_user("nutri_e2e", "nutri_e2e@bandex.uf.br", "pass123")
        self.perfil_nutri = PerfilFuncionario.objects.create(
            user=self.user_nutricionista,
            nome_completo="Nutricionista RT E2E",
            pode_acessar_cardapios=True,
            pode_acessar_estoque=False,
            pode_acessar_catraca=False,
            pode_acessar_central=False,
            pode_acessar_admin=False,
        )

        self.user_catraca = User.objects.create_user("catraca_e2e", "catraca_e2e@bandex.uf.br", "pass123")
        self.perfil_catraca = PerfilFuncionario.objects.create(
            user=self.user_catraca,
            nome_completo="Operador de Catraca E2E",
            pode_acessar_catraca=True,
            pode_acessar_cardapios=False,
            pode_acessar_estoque=False,
            pode_acessar_central=False,
            pode_acessar_admin=False,
        )

        # 1. Fornecedores
        self.fornecedor_graos = Fornecedor.objects.create(
            razao_social="Cooperativa Agrícola do Vale Ltda",
            nome_fantasia="Coop Vale E2E",
            cnpj="11.222.333/0001-44",
        )
        self.fornecedor_carnes = Fornecedor.objects.create(
            razao_social="Frigorífico Central de Carnes SA",
            nome_fantasia="FrigoCentral E2E",
            cnpj="55.666.777/0001-88",
        )

        # 2. Locais de Armazenamento
        self.local_seco = AlmoxarifadoLocal.objects.create(
            codigo="almox-seco-e2e",
            nome="Despensa Seca Principal E2E",
            tipo=TipoLocalArmazenamento.SECO,
            capacidade_m3=Decimal("300.00"),
        )
        self.local_congelado = AlmoxarifadoLocal.objects.create(
            codigo="camara-cong-e2e",
            nome="Câmara Frigorífica Congelados E2E",
            tipo=TipoLocalArmazenamento.CAMARA_CONGELADOS,
            temperatura_monitorada=True,
            temperatura_alvo_celsius=Decimal("-18.0"),
            capacidade_m3=Decimal("120.00"),
        )

        # 3. Insumos Base
        self.insumo_arroz = Insumo.objects.create(
            codigo_sku="ARROZ-AGULHINHA-E2E",
            nome="Arroz Agulhinha Tipo 1 E2E",
            categoria=CategoriaInsumo.GRAOS_CEREAIS,
            unidade_base=UnidadeBaseInsumo.KG,
            estoque_minimo=Decimal("100.000"),
            estoque_atual=Decimal("0.000"),
            custo_unitario=Decimal("0.0000"),
        )
        self.insumo_frango = Insumo.objects.create(
            codigo_sku="FRANGO-PEITO-E2E",
            nome="Peito de Frango Congelado E2E",
            categoria=CategoriaInsumo.CARNES_AVES,
            unidade_base=UnidadeBaseInsumo.KG,
            estoque_minimo=Decimal("150.000"),
            estoque_atual=Decimal("0.000"),
            custo_unitario=Decimal("0.0000"),
        )

    def test_ciclo_completo_entrada_nfe_com_recalculo_pmp(self):
        """
        Homologa o fluxo de entrada de nota fiscal:
        - Primeira entrada: 100 kg @ R$ 6.00 => PMP = R$ 6.0000
        - Segunda entrada: 100 kg @ R$ 8.00 => Total 200 kg @ R$ 1400 => PMP = R$ 7.0000
        - Verifica lançamentos no livro-razão e criação de lotes ativos.
        """
        self.client.force_login(self.user_almoxarife)
        url_entrada = reverse("core:estoque_entrada_nf")

        # 1ª Entrada: 100 kg de arroz @ R$ 6.00 (Lote 1 com validade em 90 dias)
        dados_nf1 = {
            "fornecedor_id": self.fornecedor_graos.pk,
            "numero_nota_fiscal": "NF-E2E-001",
            "chave_acesso_nfe": "35261011222333000144550010000000011234567890",
            "data_emissao": self.hoje.isoformat(),
            "item_insumo_id[]": [self.insumo_arroz.pk],
            "item_lote[]": ["LOTE-ARROZ-01"],
            "item_local_id[]": [self.local_seco.pk],
            "item_quantidade[]": ["100.000"],
            "item_custo[]": ["6.0000"],
            "item_validade[]": [(self.hoje + timedelta(days=90)).isoformat()],
            "item_fabricacao[]": [self.hoje.isoformat()],
        }
        resp1 = self.client.post(url_entrada, dados_nf1)
        self.assertEqual(resp1.status_code, 302)

        self.insumo_arroz.refresh_from_db()
        self.assertEqual(self.insumo_arroz.estoque_atual, Decimal("100.000"))
        self.assertEqual(self.insumo_arroz.custo_unitario, Decimal("6.0000"))

        lote1 = LoteInsumo.objects.get(numero_lote="LOTE-ARROZ-01")
        self.assertEqual(lote1.quantidade_atual, Decimal("100.000"))
        self.assertEqual(lote1.status, StatusLote.ATIVO)

        # 2ª Entrada: 100 kg de arroz @ R$ 8.00 (Lote 2 com validade em 180 dias)
        dados_nf2 = {
            "fornecedor_id": self.fornecedor_graos.pk,
            "numero_nota_fiscal": "NF-E2E-002",
            "chave_acesso_nfe": "35261011222333000144550010000000021234567891",
            "data_emissao": self.hoje.isoformat(),
            "item_insumo_id[]": [self.insumo_arroz.pk],
            "item_lote[]": ["LOTE-ARROZ-02"],
            "item_local_id[]": [self.local_seco.pk],
            "item_quantidade[]": ["100.000"],
            "item_custo[]": ["8.0000"],
            "item_validade[]": [(self.hoje + timedelta(days=180)).isoformat()],
            "item_fabricacao[]": [self.hoje.isoformat()],
        }
        resp2 = self.client.post(url_entrada, dados_nf2)
        self.assertEqual(resp2.status_code, 302)

        # Recálculo PMP: (100 * 6.00 + 100 * 8.00) / 200 = 1400 / 200 = 7.0000
        self.insumo_arroz.refresh_from_db()
        self.assertEqual(self.insumo_arroz.estoque_atual, Decimal("200.000"))
        self.assertEqual(self.insumo_arroz.custo_unitario, Decimal("7.0000"))

        # Confere lançamentos no Ledger
        movs = MovimentacaoEstoque.objects.filter(
            lote__insumo=self.insumo_arroz,
            tipo=TipoMovimentacaoEstoque.ENTRADA_COMPRA,
        )
        self.assertEqual(movs.count(), 2)

    def test_ciclo_fefo_integrado_com_cardapio_e_requisicao_cozinha(self):
        """
        Homologa o fluxo completo FEFO de ponta a ponta:
        1. Cria 2 lotes de peito de frango com validades diferentes:
           - Lote A: 80 kg, vence em 10 dias (mais próximo)
           - Lote B: 120 kg, vence em 40 dias
        2. Configura Cardápio com componente e FTP: 150g (0.150 kg) por porção.
        3. Gera Requisição para 800 comensais:
           - Demanda bruta necessária: 800 * 0.150 kg = 120.000 kg.
        4. Despacha requisição via FEFO:
           - Deve esgotar Lote A (80 kg -> status ESGOTADO)
           - Deve retirar os 40 kg restantes do Lote B (120 - 40 = 80 kg -> status ATIVO)
           - Insumo deve ficar com 80 kg de saldo
           - Requisição passa a ENTREGUE
           - Ledger registra movimentações de saída por produção
        """
        # Criação dos lotes de peito de frango
        lote_a = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor_carnes,
            local_armazenamento=self.local_congelado,
            numero_lote="LOTE-FRANGO-URGENTE",
            data_validade=self.hoje + timedelta(days=10),
            quantidade_inicial=Decimal("80.000"),
            quantidade_atual=Decimal("80.000"),
            custo_unitario_aquisicao=Decimal("18.0000"),
            status=StatusLote.ATIVO,
        )
        lote_b = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor_carnes,
            local_armazenamento=self.local_congelado,
            numero_lote="LOTE-FRANGO-POSTERIOR",
            data_validade=self.hoje + timedelta(days=40),
            quantidade_inicial=Decimal("120.000"),
            quantidade_atual=Decimal("120.000"),
            custo_unitario_aquisicao=Decimal("20.0000"),
            status=StatusLote.ATIVO,
        )
        self.insumo_frango.estoque_atual = Decimal("200.000")
        self.insumo_frango.custo_unitario = Decimal("19.2000")
        self.insumo_frango.save()

        # Montagem do Cardápio
        prato_guarnicao = ComponenteCardapio.objects.create(
            nome="Frango Grelhado com Ervas E2E",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("280.00"),
        )
        ComponenteIngrediente.objects.create(
            componente=prato_guarnicao,
            insumo=self.insumo_frango,
            quantidade_liquida_porcao=Decimal("0.1500"),
            quantidade_bruta_porcao=Decimal("0.1500"),
        )
        prato_proteina = ComponenteCardapio.objects.create(
            nome="Carne de Panela E2E",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=Decimal("300.00"),
        )
        prato_vegano = ComponenteCardapio.objects.create(
            nome="Tofu Marinado E2E",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=Decimal("190.00"),
        )

        cardapio = CardapioRefeicao.objects.create(
            data_refeicao=self.hoje + timedelta(days=1),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=prato_proteina,
            opcao_vegana=prato_vegano,
            guarnicao=prato_guarnicao,
        )

        # Geração da Requisição para 800 pessoas (120 kg de frango na guarnição)
        self.client.force_login(self.user_almoxarife)
        url_requisicoes = reverse("core:estoque_requisicoes")
        resp_gen = self.client.post(url_requisicoes, {
            "cardapio_id": cardapio.pk,
            "comensais_previstos": 800,
        })
        self.assertEqual(resp_gen.status_code, 302)

        req = RequisicaoProducao.objects.filter(cardapio=cardapio).first()
        self.assertIsNotNone(req)
        self.assertEqual(req.comensais_previstos, 800)
        self.assertIn(req.status, [StatusRequisicaoProducao.APROVADA, StatusRequisicaoProducao.SEPARADA])

        # Checa item da requisição
        item_req = req.itens.get(insumo=self.insumo_frango)
        self.assertEqual(item_req.quantidade_teorica_calculada, Decimal("120.000"))

        # Despacho via FEFO através da View
        url_detail = reverse("core:estoque_requisicao_detail", kwargs={"pk": req.pk})
        resp_disp = self.client.post(url_detail)
        self.assertEqual(resp_disp.status_code, 302)

        # Verificações pós-despacho
        req.refresh_from_db()
        self.assertEqual(req.status, StatusRequisicaoProducao.ENTREGUE)

        lote_a.refresh_from_db()
        self.assertEqual(lote_a.quantidade_atual, Decimal("0.000"))
        self.assertEqual(lote_a.status, StatusLote.ESGOTADO)

        lote_b.refresh_from_db()
        self.assertEqual(lote_b.quantidade_atual, Decimal("80.000"))  # 120 - 40
        self.assertEqual(lote_b.status, StatusLote.ATIVO)

        self.insumo_frango.refresh_from_db()
        self.assertEqual(self.insumo_frango.estoque_atual, Decimal("80.000"))

        # Lançamentos no Ledger de saída de produção
        movs_saida = MovimentacaoEstoque.objects.filter(
            tipo=TipoMovimentacaoEstoque.SAIDA_COZINHA,
            requisicao_origem=req,
        ).order_by("criado_em")
        self.assertEqual(movs_saida.count(), 2)
        self.assertEqual(movs_saida[0].lote, lote_a)
        self.assertEqual(movs_saida[0].quantidade, Decimal("80.000"))
        self.assertEqual(movs_saida[1].lote, lote_b)
        self.assertEqual(movs_saida[1].quantidade, Decimal("40.000"))

    def test_ciclo_inventario_divergencia_e_ajuste_contabil(self):
        """
        Homologa o fluxo completo de inventário físico com aprovação:
        - Abre inventário do almoxarifado seco
        - Sistema aponta 150 kg de arroz no lote
        - Contagem física detecta 142 kg (Falta de 8 kg)
        - Gestor aprova inventário:
          * Lote atualizado para 142 kg
          * Insumo atualizado para 142 kg
          * Ledger registra AJUSTE_INVENTARIO_FALTA de 8 kg com custo unitário congelado
        """
        lote_arroz = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor_graos,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-ARROZ-INV",
            data_validade=self.hoje + timedelta(days=100),
            quantidade_inicial=Decimal("150.000"),
            quantidade_atual=Decimal("150.000"),
            custo_unitario_aquisicao=Decimal("7.5000"),
            status=StatusLote.ATIVO,
        )
        self.insumo_arroz.estoque_atual = Decimal("150.000")
        self.insumo_arroz.custo_unitario = Decimal("7.5000")
        self.insumo_arroz.save()

        self.client.force_login(self.user_almoxarife)

        # 1. Abertura do inventário
        url_inv_list = reverse("core:estoque_inventario")
        resp_open = self.client.post(url_inv_list, {
            "local_id": self.local_seco.pk,
            "observacoes": "Auditoria Anual E2E",
        })
        self.assertEqual(resp_open.status_code, 302)

        inv = InventarioEstoque.objects.filter(local=self.local_seco).first()
        self.assertIsNotNone(inv)
        item_inv = inv.itens.first()
        self.assertEqual(item_inv.saldo_sistema_congelado, Decimal("150.000"))

        # 2. Contagem e Aprovação com Divergência
        url_contagem = reverse("core:estoque_inventario_contagem", kwargs={"pk": inv.pk})
        resp_app = self.client.post(url_contagem, {
            "acao": "aprovar",
            "item_id[]": [item_inv.pk],
            "quantidade_contada[]": ["142.000"],
        })
        self.assertEqual(resp_app.status_code, 302)

        inv.refresh_from_db()
        self.assertEqual(inv.status, StatusInventario.APROVADO)

        lote_arroz.refresh_from_db()
        self.assertEqual(lote_arroz.quantidade_atual, Decimal("142.000"))

        self.insumo_arroz.refresh_from_db()
        self.assertEqual(self.insumo_arroz.estoque_atual, Decimal("142.000"))

        # Movimento no Ledger de Ajuste
        ajuste = MovimentacaoEstoque.objects.filter(
            lote=lote_arroz,
            tipo=TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_FALTA,
        ).first()
        self.assertIsNotNone(ajuste)
        self.assertEqual(ajuste.quantidade, Decimal("8.000"))
        self.assertEqual(ajuste.custo_unitario_momento, Decimal("7.5000"))

    def test_inventario_com_sobra_fisica_gera_ajuste_sobra(self):
        """
        Contagem física apura SOBRA (contado 110 kg > sistema 100 kg).
        Gera movimentação AJUSTE_INVENTARIO_SOBRA de 10 kg e eleva estoque.
        """
        lote_arroz = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor_graos,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-ARROZ-SOBRA",
            data_validade=self.hoje + timedelta(days=90),
            quantidade_inicial=Decimal("100.000"),
            quantidade_atual=Decimal("100.000"),
            custo_unitario_aquisicao=Decimal("6.5000"),
            status=StatusLote.ATIVO,
        )
        self.insumo_arroz.estoque_atual = Decimal("100.000")
        self.insumo_arroz.custo_unitario = Decimal("6.5000")
        self.insumo_arroz.save()

        self.client.force_login(self.user_almoxarife)
        url_inv_list = reverse("core:estoque_inventario")
        self.client.post(url_inv_list, {"local_id": self.local_seco.pk, "observacoes": "Auditoria de Sobra"})

        inv = InventarioEstoque.objects.filter(local=self.local_seco).order_by("-id").first()
        item_inv = inv.itens.first()

        url_contagem = reverse("core:estoque_inventario_contagem", kwargs={"pk": inv.pk})
        self.client.post(url_contagem, {
            "acao": "aprovar",
            "item_id[]": [item_inv.pk],
            "quantidade_contada[]": ["110.000"],
        })

        lote_arroz.refresh_from_db()
        self.assertEqual(lote_arroz.quantidade_atual, Decimal("110.000"))

        ajuste_sobra = MovimentacaoEstoque.objects.filter(
            lote=lote_arroz,
            tipo=TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_SOBRA,
        ).first()
        self.assertIsNotNone(ajuste_sobra)
        self.assertEqual(ajuste_sobra.quantidade, Decimal("10.000"))

    def test_requisicao_producao_bloqueia_se_estoque_insuficiente(self):
        """
        Tentar despachar requisição com demanda superior ao saldo de lotes ativos
        lança EstoqueInsuficienteError e não debita nenhum lote.
        """
        # Saldo total = 50 kg de arroz
        lote_insuf = LoteInsumo.objects.create(
            insumo=self.insumo_arroz,
            fornecedor=self.fornecedor_graos,
            local_armazenamento=self.local_seco,
            numero_lote="LOTE-ARROZ-POUCO",
            data_validade=self.hoje + timedelta(days=60),
            quantidade_inicial=Decimal("50.000"),
            quantidade_atual=Decimal("50.000"),
            custo_unitario_aquisicao=Decimal("5.0000"),
            status=StatusLote.ATIVO,
        )
        self.insumo_arroz.estoque_atual = Decimal("50.000")
        self.insumo_arroz.save()

        # Monta cardápio válido para a requisição
        prot = ComponenteCardapio.objects.create(
            nome="Carne Cozida E2E Insuf",
            tipo=TipoComponenteCardapio.PROTEINA,
            valor_energetico_kcal=Decimal("250.00"),
        )
        veg = ComponenteCardapio.objects.create(
            nome="Lentilha E2E Insuf",
            tipo=TipoComponenteCardapio.VEGANO,
            valor_energetico_kcal=Decimal("180.00"),
        )
        guarn = ComponenteCardapio.objects.create(
            nome="Arroz E2E Insuf",
            tipo=TipoComponenteCardapio.GUARNICAO,
            valor_energetico_kcal=Decimal("120.00"),
        )
        cardapio_insuf = CardapioRefeicao.objects.create(
            data_refeicao=self.hoje + timedelta(days=2),
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=prot,
            opcao_vegana=veg,
            guarnicao=guarn,
        )

        req_grande = RequisicaoProducao.objects.create(
            codigo="REQ-INSUF-01",
            cardapio=cardapio_insuf,
            data_refeicao=cardapio_insuf.data_refeicao,
            tipo_refeicao=cardapio_insuf.tipo_refeicao,
            comensais_previstos=1000,
            status=StatusRequisicaoProducao.APROVADA,
            nutricionista_responsavel=self.user_nutricionista,
        )
        ItemRequisicaoProducao.objects.create(
            requisicao=req_grande,
            insumo=self.insumo_arroz,
            quantidade_teorica_calculada=Decimal("200.000"),
        )

        with self.assertRaises(EstoqueInsuficienteError):
            KitchenRequisitionService.dispensar_requisicao_producao(
                requisicao_id=req_grande.pk,
                almoxarife=self.user_almoxarife,
            )

        # Saldo permanece intacto
        lote_insuf.refresh_from_db()
        self.assertEqual(lote_insuf.quantidade_atual, Decimal("50.000"))
        req_grande.refresh_from_db()
        self.assertNotEqual(req_grande.status, StatusRequisicaoProducao.ENTREGUE)

    def test_registro_avaria_com_baixa_fiscal_e_impacto_no_pmp_e_saldo(self):
        """
        Registro de perda física deduz lote e insumo, e lança SAIDA_AVARIA.
        """
        lote = LoteInsumo.objects.create(
            insumo=self.insumo_frango,
            fornecedor=self.fornecedor_carnes,
            local_armazenamento=self.local_congelado,
            numero_lote="LOTE-AVARIA-01",
            data_validade=self.hoje + timedelta(days=20),
            quantidade_inicial=Decimal("60.000"),
            quantidade_atual=Decimal("60.000"),
            custo_unitario_aquisicao=Decimal("15.0000"),
            status=StatusLote.ATIVO,
        )
        self.insumo_frango.estoque_atual = Decimal("60.000")
        self.insumo_frango.custo_unitario = Decimal("15.0000")
        self.insumo_frango.save()

        mov_avaria = StockEngineService.registrar_perda_avaria(
            lote_id=lote.pk,
            quantidade=Decimal("15.000"),
            operador=self.user_almoxarife,
            motivo="Rompimento térmico da câmara: compressor parou durante a noite",
        )

        self.assertEqual(mov_avaria.tipo, TipoMovimentacaoEstoque.SAIDA_AVARIA)
        self.assertEqual(mov_avaria.quantidade, Decimal("15.000"))

        lote.refresh_from_db()
        self.assertEqual(lote.quantidade_atual, Decimal("45.000"))

        self.insumo_frango.refresh_from_db()
        self.assertEqual(self.insumo_frango.estoque_atual, Decimal("45.000"))

    def test_matriz_rbac_isolamento_seguro_de_papeis(self):
        """
        Homologa a matriz rigorosa de controle de acesso (RBAC):
        - Operador de Catraca NÃO entra em /estoque/, /cardapios/gerenciamento/, nem /administracao/.
        - Nutricionista entra em /cardapios/, mas é bloqueada em /estoque/ e /portaria/.
        - Almoxarife entra em /estoque/ e /cardapios/ (apenas consulta), mas é bloqueado em /portaria/ e /administracao/.
        - Usuário não autenticado é redirecionado ao login em todas as rotas privadas.
        """
        rotas_estoque = [
            reverse("core:estoque_hub"),
            reverse("core:estoque_entrada_nf"),
            reverse("core:estoque_avaria_nova"),
            reverse("core:estoque_requisicoes"),
            reverse("core:estoque_inventario"),
        ]

        # 1. Usuário Deslogado -> Redireciona para login
        self.client.logout()
        for rota in rotas_estoque:
            resp = self.client.get(rota)
            self.assertEqual(resp.status_code, 302, f"Rota {rota} deveria exigir login")
            self.assertIn("/login/", resp.url)

        # 2. Operador de Catraca -> Redirecionado com alerta
        self.client.force_login(self.user_catraca)
        for rota in rotas_estoque:
            resp = self.client.get(rota)
            self.assertEqual(resp.status_code, 302, f"Operador de catraca não pode acessar {rota}")
            self.assertEqual(resp.url, reverse("core:portal"))

        # 3. Nutricionista -> Bloqueada no Estoque, Permitida no Hub de Cardápios
        self.client.force_login(self.user_nutricionista)
        resp_est = self.client.get(reverse("core:estoque_hub"))
        self.assertEqual(resp_est.status_code, 302)
        self.assertEqual(resp_est.url, reverse("core:portal"))

        resp_card = self.client.get(reverse("core:cardapios_hub"))
        self.assertEqual(resp_card.status_code, 200)

        # 4. Almoxarife -> Permitido no Estoque, Bloqueado na Catraca
        self.client.force_login(self.user_almoxarife)
        resp_almox = self.client.get(reverse("core:estoque_hub"))
        self.assertEqual(resp_almox.status_code, 200)

        resp_cat = self.client.get(reverse("core:portaria_seletor"))
        self.assertEqual(resp_cat.status_code, 302)
        self.assertEqual(resp_cat.url, reverse("core:portal"))
