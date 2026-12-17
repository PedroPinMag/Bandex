import base64
import io
import json
import os
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import openpyxl
from PIL import Image
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.constants import (
    CategoriaEstudante,
    CategoriaInsumo,
    MotivoDecisaoAcesso,
    StatusElegibilidade,
    StatusInventario,
    StatusLote,
    StatusRequisicaoProducao,
    TipoComponenteCardapio,
    TipoLocalArmazenamento,
    TipoMovimentacaoEstoque,
    TipoRefeicao,
    TipoTransacao,
    UnidadeBaseInsumo,
)
from core.forms import FuncionarioUpdateForm
from core.models import (
    AlmoxarifadoLocal,
    CardapioRefeicao,
    ComponenteCardapio,
    ConfiguracaoOperacional,
    Estudante,
    Fornecedor,
    Insumo,
    InventarioEstoque,
    LogAcessoBandejao,
    LoteInsumo,
    MovimentacaoEstoque,
    PerfilFuncionario,
    PontoDeEntrada,
    RequisicaoProducao,
    TransacaoFinanceira,
)
from core.services.analytics_service import AnalyticsService
from core.services.credit_service import CreditService
from core.services.demand_forecasting_service import DemandForecastingService
from core.services.gate_service import GateAccessService
from core.services.kitchen_requisition_service import KitchenRequisitionService
from core.services.menu_optimization_service import MenuOptimizationSolver
from core.services.procurement_service import ProcurementService
from core.services.stock_engine_service import (
    EstoqueException,
    InventarioBloqueadoError,
    StockEngineService,
)

User = get_user_model()


class SecurityAuditTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.superuser = User.objects.create_superuser("super_sec", "super@bandex.local", "SenhaForte!2026")
        self.perfil_super = PerfilFuncionario.objects.create(
            user=self.superuser,
            nome_completo="Super Admin",
            pode_acessar_admin=True,
            pode_acessar_catraca=True,
            pode_acessar_central=True,
            pode_acessar_cardapios=True,
            pode_acessar_estoque=True,
            ativo=True,
        )

        self.admin_comum = User.objects.create_user("admin_sec", "admin@bandex.local", "SenhaForte!2026")
        self.perfil_admin = PerfilFuncionario.objects.create(
            user=self.admin_comum,
            nome_completo="Admin Não Superuser",
            pode_acessar_admin=True,
            pode_acessar_catraca=True,
            pode_acessar_central=True,
            pode_acessar_cardapios=True,
            pode_acessar_estoque=True,
            ativo=True,
        )

        self.estudante = Estudante.objects.create(
            matricula="20269990001",
            nome_completo="Estudante Auditoria Segurança",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("20.00"),
        )

    # ------------------------------------------------------------------
    # SEC-01: Escalonamento de Privilégio, Auto-Lockout & Autocomplete
    # ------------------------------------------------------------------
    def test_sec01_admin_comum_nao_pode_editar_ou_trocar_senha_superuser(self):
        self.client.force_login(self.admin_comum)
        url = reverse("core:admin_funcionario_update", kwargs={"pk": self.perfil_super.pk})

        resp_get = self.client.get(url)
        self.assertEqual(resp_get.status_code, 403)

        resp_post = self.client.post(url, {
            "nome_completo": "Hacked",
            "nova_senha": "NovaSenhaSuper!999",
            "ativo": "on",
        })
        self.assertEqual(resp_post.status_code, 403)

        self.superuser.refresh_from_db()
        self.assertTrue(self.superuser.check_password("SenhaForte!2026"))

        # Bloqueio de auto-desativação
        form_self = FuncionarioUpdateForm(
            data={"nome_completo": "Admin Não Superuser", "pode_acessar_admin": False, "ativo": False},
            instance=self.perfil_admin,
            request_user=self.admin_comum,
        )
        self.assertFalse(form_self.is_valid())

        # Autocomplete seguro na tela de funcionário
        url_novo = reverse("core:admin_funcionario_create")
        resp_form = self.client.get(url_novo)
        self.assertEqual(resp_form.status_code, 200)
        self.assertContains(resp_form, 'autocomplete="new-password"')

    # ------------------------------------------------------------------
    # SEC-02: Integridade Financeira, Comprovante Único e Limites
    # ------------------------------------------------------------------
    def test_sec02_recarga_duplicada_normalizacao_limites_e_constraint(self):
        CreditService.adicionar_saldo(
            matricula=self.estudante.matricula,
            valor=Decimal("10.00"),
            codigo_documento="PIX-SEC-100",
            operador=self.admin_comum,
        )

        # Normalização case-insensitive e remoção de espaços múltiplos
        with self.assertRaises(ValidationError):
            CreditService.adicionar_saldo(
                matricula=self.estudante.matricula,
                valor=Decimal("10.00"),
                codigo_documento="  pix-sec-100  ",
                operador=self.admin_comum,
            )

        # Valores inválidos (arredondamento para 0, NaN, Inf, acima do teto)
        for invalido in [Decimal("0.004"), Decimal("NaN"), Decimal("Infinity"), Decimal("1000.01")]:
            with self.assertRaises(ValidationError):
                CreditService.adicionar_saldo(
                    matricula=self.estudante.matricula,
                    valor=invalido,
                    codigo_documento=f"DOC-{id(invalido)}",
                    operador=self.admin_comum,
                )

        # UniqueConstraint de banco bloqueia duplicidade mesmo via create direto
        with self.assertRaises(IntegrityError):
            TransacaoFinanceira.objects.create(
                estudante=self.estudante,
                tipo=TipoTransacao.RECARGA,
                valor=Decimal("5.00"),
                saldo_anterior=Decimal("30.00"),
                saldo_posterior=Decimal("35.00"),
                codigo_documento="PIX-SEC-100",
                operador=self.admin_comum,
            )

    # ------------------------------------------------------------------
    # SEC-03: ML LightGBM Nativo com SHA-256 (Zero Pickle/Joblib)
    # ------------------------------------------------------------------
    def test_sec03_modelo_lightgbm_sem_joblib_e_validacao_sha256(self):
        ai_dir = Path(settings.BASE_DIR) / "core" / "ai_models"
        self.assertFalse((ai_dir / "demand_forecaster_v1.joblib").exists())
        self.assertTrue((ai_dir / "demand_forecaster_p50.txt").exists())
        self.assertTrue((ai_dir / "demand_forecaster_p85.txt").exists())

        DemandForecastingService._modelo_carregado = None
        try:
            pred = DemandForecastingService.prever_demanda(
                data_refeicao=date(2026, 11, 10),
                tipo_refeicao=TipoRefeicao.ALMOCO,
                categoria_proteina="Bovina",
            )
            self.assertEqual(pred["metodo_utilizado"], "MACHINE_LEARNING")

            # Hash adulterado deve falhar fechado (retornar None e acionar failsafe)
            DemandForecastingService._modelo_carregado = None
            with patch(
                "core.services.demand_forecasting_service._calcular_sha256_arquivo",
                return_value="0" * 64,
            ):
                self.assertIsNone(DemandForecastingService.carregar_modelo())
                pred_safe = DemandForecastingService.prever_demanda(
                    data_refeicao=date(2026, 11, 10),
                    tipo_refeicao=TipoRefeicao.ALMOCO,
                    categoria_proteina="Bovina",
                )
                self.assertEqual(pred_safe["metodo_utilizado"], "HEURISTICA_FAILSAFE")
        finally:
            DemandForecastingService._modelo_carregado = None

    # ------------------------------------------------------------------
    # SEC-04: Hardening em settings.py
    # ------------------------------------------------------------------
    def test_sec04_configuracoes_seguranca_explicitas(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.CSRF_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")
        self.assertEqual(settings.SECURE_CROSS_ORIGIN_OPENER_POLICY, "same-origin")
        self.assertEqual(settings.DATA_UPLOAD_MAX_MEMORY_SIZE, 5 * 1024 * 1024)

    # ------------------------------------------------------------------
    # SEC-05: Excel e CSV Formula Injection (CWE-1236)
    # ------------------------------------------------------------------
    def test_sec05_excel_e_csv_neutralizam_formulas_em_todas_abas(self):
        dados_fake = {
            "periodo": {"data_inicio_formatada": "01/11/2026", "data_fim_formatada": "07/11/2026", "total_dias": 7},
            "parametros": {"modelo_previsao_utilizado": "P85", "margem_seguranca_percentual": 4.0},
            "totais": {"total_comensais_previstos": 100, "custo_total_compra": 100.0, "total_refeicoes_planejadas": 1, "total_insumos_analisados": 1, "total_itens_comprar": 1},
            "itens": [{
                "codigo_sku": " =1+1",
                "categoria_display": "@SUM(A1)",
                "nome": "=CMD('calc')",
                "unidade_base": "KG",
                "fator_correcao": 1.0,
                "demanda_bruta": 10.0,
                "demanda_com_margem": 10.4,
                "estoque_atual": 0.0,
                "estoque_minimo": 0.0,
                "qtd_a_comprar": 10.4,
                "custo_unitario": 10.0,
                "custo_total": 104.0,
                "status_estoque": "CRITICO",
                "precisa_comprar": True,
            }],
            "resumo_por_categoria": [{
                "categoria_nome": "+MALICIOSO",
                "total_itens": 1,
                "itens_a_comprar": 1,
                "custo_total_categoria": 104.0,
            }],
            "refeicoes": [{
                "data_formatada": "01/11/2026",
                "tipo_refeicao_display": "Almoço",
                "proteina_principal_nome": "=HYPERLINK(\"http://x\",\"x\")",
                "opcao_vegana_nome": " -FORMULA",
                "comensais_previstos": 100,
                "calorias_totais": 850.0,
            }],
        }
        buf = ProcurementService.gerar_planilha_excel(dados_fake)
        wb = openpyxl.load_workbook(buf)

        c1 = wb["Ordem de Compras"].cell(row=5, column=3)
        self.assertTrue(str(c1.value).startswith("'="))
        self.assertEqual(c1.data_type, "s")

        c2 = wb["Resumo Fornecedores"].cell(row=5, column=1)
        self.assertTrue(str(c2.value).startswith("'+"))
        self.assertEqual(c2.data_type, "s")

        c3 = wb["Refeições Planejadas"].cell(row=4, column=3)
        c4 = wb["Refeições Planejadas"].cell(row=4, column=4)
        self.assertTrue(str(c3.value).startswith("'="))
        self.assertTrue(str(c4.value).startswith("' "))
        self.assertEqual(c3.data_type, "s")

        # CSV
        LogAcessoBandejao.objects.create(
            data_referencia=date(2026, 11, 1),
            matricula_lida="20269990001",
            estudante=self.estudante,
            nome_estudante_snapshot="=SE(1=1;1;0)",
            tipo_refeicao="+ALMOCO",
            acesso_liberado=True,
            codigo_decisao=MotivoDecisaoAcesso.LIBERADO_REGULAR,
            mensagem_decisao=" =SUM(1,2)",
        )
        csv_out = "".join(AnalyticsService.gerar_csv_super_log(LogAcessoBandejao.objects.all()))
        self.assertIn("'=SE(1=1;1;0)", csv_out)
        self.assertIn("'+ALMOCO", csv_out)
        self.assertIn("' =SUM(1,2)", csv_out)

    # ------------------------------------------------------------------
    # SEC-06: Limites Anti-DoS (MILP e Compras)
    # ------------------------------------------------------------------
    def test_sec06_limites_antidos_milp_e_compras(self):
        with self.assertRaises(ValueError):
            MenuOptimizationSolver(data_inicio=date(2026, 11, 1), dias=90)
        with self.assertRaises(ValueError):
            MenuOptimizationSolver(data_inicio=date(2026, 11, 1), turnos=["INVALIDO"])
        with self.assertRaises(ValueError):
            MenuOptimizationSolver(data_inicio=date(2026, 11, 1), kcal_min=float("nan"))
        with self.assertRaises(ValueError):
            MenuOptimizationSolver(data_inicio=date(2026, 11, 1), cooldown_proteina_dias=30)
        with self.assertRaises(ValueError):
            MenuOptimizationSolver.salvar_grade_aprovada([{}] * 121)

        with self.assertRaises(ValueError):
            ProcurementService.calcular_ordem_compras(
                data_inicio=date(2026, 11, 1),
                data_fim=date(2027, 4, 1),
            )
        with self.assertRaises(ValueError):
            ProcurementService.calcular_ordem_compras(
                data_inicio=date(2026, 11, 1),
                data_fim=date(2026, 11, 5),
                margem_seguranca=float("inf"),
            )

    # ------------------------------------------------------------------
    # SEC-07: Imutabilidade em Nível de Model/ORM nos Ledgers
    # ------------------------------------------------------------------
    def test_sec07_ledgers_sao_imutaveis_no_orm(self):
        log = LogAcessoBandejao.objects.create(
            data_referencia=date(2026, 11, 1),
            matricula_lida="20269990001",
            tipo_refeicao=TipoRefeicao.ALMOCO,
            acesso_liberado=True,
            codigo_decisao=MotivoDecisaoAcesso.LIBERADO_REGULAR,
            mensagem_decisao="Teste imutável",
        )
        tx = TransacaoFinanceira.objects.create(
            estudante=self.estudante,
            tipo=TipoTransacao.RECARGA,
            valor=Decimal("10.00"),
            saldo_anterior=Decimal("20.00"),
            saldo_posterior=Decimal("30.00"),
            codigo_documento="DOC-IMUTAVEL-1",
            operador=self.admin_comum,
        )
        ins = Insumo.objects.create(
            codigo_sku="SKU-IMUT",
            nome="Insumo Imutável",
            categoria=CategoriaInsumo.OUTROS,
            unidade_base=UnidadeBaseInsumo.KG,
            estoque_atual=Decimal("10.000"),
            custo_unitario=Decimal("5.0000"),
        )
        mov = MovimentacaoEstoque.objects.create(
            insumo=ins,
            tipo=TipoMovimentacaoEstoque.ENTRADA_COMPRA,
            quantidade=Decimal("10.000"),
            saldo_anterior=Decimal("0.000"),
            saldo_posterior=Decimal("10.000"),
            custo_unitario_momento=Decimal("5.0000"),
            valor_total_movimento=Decimal("50.00"),
            operador=self.admin_comum,
        )

        for modelo_cls, inst, campo, val in [
            (LogAcessoBandejao, log, "mensagem_decisao", "Alterado"),
            (TransacaoFinanceira, tx, "valor", Decimal("999.00")),
            (MovimentacaoEstoque, mov, "quantidade", Decimal("999.000")),
        ]:
            setattr(inst, campo, val)
            with self.assertRaises(ValidationError):
                inst.save()
            with self.assertRaises(ValidationError):
                inst.delete()
            with self.assertRaises(ValidationError):
                modelo_cls.objects.filter(pk=inst.pk).update(**{campo: val})
            with self.assertRaises(ValidationError):
                modelo_cls.objects.filter(pk=inst.pk).delete()
            with self.assertRaises(ValidationError):
                modelo_cls.objects.bulk_update([inst], [campo])

    # ------------------------------------------------------------------
    # SEC-08: Guardas de Ambiente em Seed/Endpoint
    # ------------------------------------------------------------------
    @override_settings(DEBUG=False, TESTING=False)
    def test_sec08_comandos_e_seed_bloqueados_em_producao(self):
        self.client.force_login(self.admin_comum)
        resp = self.client.post(
            reverse("core:api_instagram_seed_semana"),
            data=json.dumps({"semana": "2026-11-02"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 403)

        for cmd in ["seed_bandex", "seed_estoque_fase1", "lotear_database", "popular_fase1_insumos_e_fichas"]:
            with self.assertRaises(CommandError):
                call_command(cmd)

    # ------------------------------------------------------------------
    # SEC-09: Motor de Estoque, Inventário Bloqueado & Views de Estoque
    # ------------------------------------------------------------------
    def test_sec09_estoque_inventario_bloqueado_validacoes_e_views(self):
        hoje = timezone.localdate()
        local = AlmoxarifadoLocal.objects.create(codigo="loc-sec", nome="Local Sec", tipo=TipoLocalArmazenamento.SECO)
        forn = Fornecedor.objects.create(razao_social="Fornecedor Sec Ltda", nome_fantasia="Forn Sec", cnpj="99.999.999/0001-99")
        ins = Insumo.objects.create(codigo_sku="SKU-SEC", nome="Arroz Sec", categoria=CategoriaInsumo.GRAOS_CEREAIS, unidade_base=UnidadeBaseInsumo.KG)

        # Validações de entrada (lote vencido, NaN, NF vazia/chave inválida)
        with self.assertRaises(EstoqueException):
            StockEngineService.registrar_entrada_nf(
                fornecedor_id=forn.pk,
                numero_nota_fiscal="NF-VENC",
                chave_acesso_nfe="",
                data_emissao=hoje,
                itens=[{
                    "insumo_id": ins.pk,
                    "numero_lote": "L1",
                    "local_armazenamento_id": local.pk,
                    "data_validade": hoje - timedelta(days=1),
                    "quantidade": Decimal("10.000"),
                    "custo_unitario": Decimal("5.0000"),
                }],
                operador=self.admin_comum,
            )

        with self.assertRaises(EstoqueException):
            StockEngineService.debitar_insumo_fefo(insumo_id=ins.pk, quantidade_necessaria=Decimal("NaN"), operador=self.admin_comum)

        # Inventário aberto bloqueia movimentações no local
        InventarioEstoque.objects.create(
            codigo="INV-SEC-01",
            local=local,
            status=StatusInventario.ABERTO,
            responsavel_abertura=self.admin_comum,
        )
        with self.assertRaises(InventarioBloqueadoError):
            StockEngineService.registrar_entrada_nf(
                fornecedor_id=forn.pk,
                numero_nota_fiscal="NF-BLOQ",
                chave_acesso_nfe="",
                data_emissao=hoje,
                itens=[{
                    "insumo_id": ins.pk,
                    "numero_lote": "L2",
                    "local_armazenamento_id": local.pk,
                    "data_validade": hoje + timedelta(days=30),
                    "quantidade": Decimal("10.000"),
                    "custo_unitario": Decimal("5.0000"),
                }],
                operador=self.admin_comum,
            )

        # Requisição em RASCUNHO não pode ser dispensada
        prot = ComponenteCardapio.objects.create(nome="Frango Sec", tipo=TipoComponenteCardapio.PROTEINA, valor_energetico_kcal=250)
        veg = ComponenteCardapio.objects.create(nome="Tofu Sec", tipo=TipoComponenteCardapio.VEGANO, valor_energetico_kcal=200)
        guarn = ComponenteCardapio.objects.create(nome="Farofa Sec", tipo=TipoComponenteCardapio.GUARNICAO, valor_energetico_kcal=150)
        card = CardapioRefeicao.objects.create(data_refeicao=hoje, tipo_refeicao=TipoRefeicao.ALMOCO, proteina_principal=prot, opcao_vegana=veg, guarnicao=guarn)
        req_rascunho = RequisicaoProducao.objects.create(
            codigo="REQ-RASCUNHO-SEC",
            cardapio=card,
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            comensais_previstos=100,
            status=StatusRequisicaoProducao.RASCUNHO,
            nutricionista_responsavel=self.admin_comum,
        )
        with self.assertRaises(EstoqueException):
            KitchenRequisitionService.dispensar_requisicao_producao(req_rascunho.pk, self.admin_comum)

        # Views de estoque tratam IDs inválidos sem HTTP 500
        self.client.force_login(self.admin_comum)
        resp_inv = self.client.post(reverse("core:estoque_inventario"), {"local_id": "abc"})
        self.assertEqual(resp_inv.status_code, 302)
        resp_req = self.client.post(reverse("core:estoque_requisicoes"), {"cardapio_id": "abc"})
        self.assertEqual(resp_req.status_code, 302)

    # ------------------------------------------------------------------
    # SEC-10: Portaria Inativa & Minimização LGPD + TTL no Visor
    # ------------------------------------------------------------------
    def test_sec10_catraca_inativa_e_privacidade_visor_ttl(self):
        ConfiguracaoOperacional.objects.update_or_create(
            pk=1,
            defaults={"cafe_aberto": False, "almoco_aberto": True, "jantar_aberto": False, "bloqueio_emergencia": False},
        )
        ponto_inativo = PontoDeEntrada.objects.create(codigo="catraca-off", nome="Inativa", ativo=False)
        with self.assertRaises(PontoDeEntrada.DoesNotExist):
            GateAccessService.processar_leitura_catraca(
                matricula_raw=self.estudante.matricula,
                ponto_identificador=ponto_inativo.codigo,
                operador=self.admin_comum,
            )

        ponto_ativo = PontoDeEntrada.objects.create(codigo="catraca-lgpd", nome="Catraca LGPD", ativo=True)
        aluno_bloq = Estudante.objects.create(
            matricula="20269990002",
            nome_completo="Aluno Bloqueado LGPD",
            status_elegibilidade=StatusElegibilidade.SUSPENSO,
            motivo_inelegibilidade="Processo sigiloso interno XYZ",
        )
        GateAccessService.processar_leitura_catraca(
            matricula_raw=aluno_bloq.matricula,
            ponto_identificador=ponto_ativo.codigo,
            operador=self.admin_comum,
        )

        # Chamada pública (anônima) dentro do TTL não expõe motivo_inelegibilidade
        self.client.logout()
        resp = self.client.get(reverse("core:api_estado_ponto", kwargs={"codigo_ponto": ponto_ativo.codigo}))
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()["ponto"]["ultimo_evento_payload"]
        self.assertIsNotNone(payload)
        self.assertNotIn("Processo sigiloso interno XYZ", payload["mensagem"])

        # Após expiração do TTL (>20s), payload público retorna None
        PontoDeEntrada.objects.filter(pk=ponto_ativo.pk).update(
            ultimo_evento_em=timezone.now() - timedelta(seconds=25)
        )
        resp_exp = self.client.get(reverse("core:api_estado_ponto", kwargs={"codigo_ponto": ponto_ativo.codigo}))
        self.assertIsNone(resp_exp.json()["ponto"]["ultimo_evento_payload"])

    # ------------------------------------------------------------------
    # SEC-11 / SEC-12 / SEC-13: Upload Seguro, JSON Dict, Zero x-html / |safe
    # ------------------------------------------------------------------
    def test_sec11_12_13_upload_seguro_json_validacao_e_templates_limpos(self):
        # 1. Rejeita SVG em base64 e remove EXIF + matrícula de JPEG válido
        svg_b64 = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>").decode()
        with self.assertRaises(ValidationError):
            CreditService.processar_foto_base64(svg_b64, "20269990001")

        img = Image.new("RGB", (100, 100), color="red")
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        jpg_b64 = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        arquivo = CreditService.processar_foto_base64(jpg_b64, "20269990001")
        self.assertIsNotNone(arquivo)
        self.assertNotIn("20269990001", arquivo.name)
        self.assertTrue(arquivo.name.endswith(".jpg"))

        # 2. JSON array [] em endpoints críticos retorna 400
        self.client.force_login(self.admin_comum)
        for url_name in ["core:api_validar_entrada", "core:api_recarga_saldo"]:
            resp = self.client.post(
                reverse(url_name),
                data=json.dumps([1, 2, 3]),
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 400)

        # 3. Varredura estática dos templates: zero |safe, autoescape off, x-html=, e target="_blank" com noopener
        templates_dir = Path(settings.BASE_DIR) / "templates"
        for html_file in templates_dir.rglob("*.html"):
            conteudo = html_file.read_text(encoding="utf-8")
            self.assertNotIn("|safe", conteudo, f"|safe encontrado em {html_file}")
            self.assertNotIn("autoescape off", conteudo, f"autoescape off encontrado em {html_file}")
            self.assertNotIn("x-html=", conteudo, f"x-html encontrado em {html_file}")
            for tag in re.findall(r"<a\b[^>]*target=[\"']_blank[\"'][^>]*>", conteudo):
                self.assertIn("noopener", tag, f"target=_blank sem noopener em {html_file}: {tag}")
                self.assertIn("noreferrer", tag, f"target=_blank sem noreferrer em {html_file}: {tag}")
