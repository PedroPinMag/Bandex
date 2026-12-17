import os
import random
import secrets
from datetime import date, timedelta
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.constants import (
    CategoriaInsumo,
    StatusLote,
    TipoLocalArmazenamento,
    TipoMovimentacaoEstoque,
)
from core.models import (
    AlmoxarifadoLocal,
    Fornecedor,
    Insumo,
    LoteInsumo,
    MovimentacaoEstoque,
)

User = get_user_model()


class Command(BaseCommand):
    help = "Popula o banco com os locais de armazenamento, fornecedores licitados e lotes iniciais de estoque (Fase 1)."

    @transaction.atomic
    def handle(self, *args, **options):
        if not (settings.DEBUG or getattr(settings, "TESTING", False)):
            raise CommandError("Comando restrito ao ambiente de desenvolvimento/testes.")

        self.stdout.write("Inicializando seed do sistema de estoque (Fase 1)...")

        # 1. Obter ou criar usuário administrador para auditoria
        admin_user = User.objects.filter(is_superuser=True).first()
        if not admin_user:
            admin_user = User.objects.filter(is_staff=True).first()
        if not admin_user:
            senha_admin = os.environ.get("BANDEX_SEED_ADMIN_PASSWORD") or secrets.token_urlsafe(20)
            admin_user = User.objects.create_superuser("admin", "admin@bandex.uf.br", senha_admin)
            self.stdout.write("Superusuário 'admin' criado para auditoria.")

        # 2. Locais de Armazenamento
        locais_dados = [
            {
                "codigo": "despensa-seca",
                "nome": "Despensa Seca Central",
                "tipo": TipoLocalArmazenamento.SECO,
                "temperatura_monitorada": False,
                "temperatura_alvo_celsius": None,
                "capacidade_m3": Decimal("180.00"),
            },
            {
                "codigo": "camara-congelados",
                "nome": "Câmara Frigorífica de Congelados",
                "tipo": TipoLocalArmazenamento.CAMARA_CONGELADOS,
                "temperatura_monitorada": True,
                "temperatura_alvo_celsius": Decimal("-18.0"),
                "capacidade_m3": Decimal("95.00"),
            },
            {
                "codigo": "camara-resfriados",
                "nome": "Câmara de Resfriados e Laticínios",
                "tipo": TipoLocalArmazenamento.CAMARA_RESFRIADOS,
                "temperatura_monitorada": True,
                "temperatura_alvo_celsius": Decimal("3.5"),
                "capacidade_m3": Decimal("70.00"),
            },
            {
                "codigo": "area-hortifruti",
                "nome": "Área Climatizada de Hortifrúti",
                "tipo": TipoLocalArmazenamento.HORTIFRUTI,
                "temperatura_monitorada": True,
                "temperatura_alvo_celsius": Decimal("10.0"),
                "capacidade_m3": Decimal("60.00"),
            },
            {
                "codigo": "dml-quimicos",
                "nome": "DML - Almoxarifado de Sanitizantes",
                "tipo": TipoLocalArmazenamento.QUIMICOS,
                "temperatura_monitorada": False,
                "temperatura_alvo_celsius": None,
                "capacidade_m3": Decimal("35.00"),
            },
        ]

        locais_map = {}
        for l_data in locais_dados:
            obj, created = AlmoxarifadoLocal.objects.update_or_create(
                codigo=l_data["codigo"],
                defaults=l_data,
            )
            locais_map[obj.tipo] = obj
            status = "criado" if created else "atualizado"
            self.stdout.write(f"  -> Local '{obj.nome}': {status}")

        # 3. Fornecedores Licitados
        fornecedores_dados = [
            {
                "cnpj": "12.345.678/0001-90",
                "razao_social": "Frigorífico Boi Gordo Distribuidora de Alimentos Ltda",
                "nome_fantasia": "Frigorífico Boi Gordo",
                "numero_contrato_licitacao": "PE-042/2026-RU",
                "email_pedidos": "pedidos@boigordo.ind.br",
                "telefone_contato": "(11) 3456-7890",
                "lead_time_padrao_dias": 2,
            },
            {
                "cnpj": "23.456.789/0001-01",
                "razao_social": "Cooperativa Agrícola Regional da Terra",
                "nome_fantasia": "Coop Terra Verde",
                "numero_contrato_licitacao": "PE-043/2026-RU",
                "email_pedidos": "comercial@coopterraverde.agr.br",
                "telefone_contato": "(11) 3890-1234",
                "lead_time_padrao_dias": 1,
            },
            {
                "cnpj": "34.567.890/0001-12",
                "razao_social": "Laticínios Serra Branca S.A.",
                "nome_fantasia": "Laticínios Serra Branca",
                "numero_contrato_licitacao": "PE-044/2026-RU",
                "email_pedidos": "vendas@serrabranca.com.br",
                "telefone_contato": "(11) 4567-8901",
                "lead_time_padrao_dias": 3,
            },
            {
                "cnpj": "45.678.901/0001-23",
                "razao_social": "Distribuidora Cerealista Grão Nobre EIRELI",
                "nome_fantasia": "Grão Nobre Cereais",
                "numero_contrato_licitacao": "PE-045/2026-RU",
                "email_pedidos": "licitacoes@graonobre.com.br",
                "telefone_contato": "(11) 5678-9012",
                "lead_time_padrao_dias": 3,
            },
            {
                "cnpj": "56.789.012/0001-34",
                "razao_social": "Companhia de Polpas e Sucos Naturais do Brasil",
                "nome_fantasia": "Polpas Naturais Brasil",
                "numero_contrato_licitacao": "PE-046/2026-RU",
                "email_pedidos": "pedidos@polpasbrasil.com.br",
                "telefone_contato": "(11) 6789-0123",
                "lead_time_padrao_dias": 4,
            },
        ]

        fornecedores_objs = []
        for f_data in fornecedores_dados:
            f_obj, created = Fornecedor.objects.update_or_create(
                cnpj=f_data["cnpj"],
                defaults=f_data,
            )
            fornecedores_objs.append(f_obj)
            status = "criado" if created else "atualizado"
            self.stdout.write(f"  -> Fornecedor '{f_obj.nome_fantasia}': {status}")

        forn_carnes = fornecedores_objs[0]
        forn_horti = fornecedores_objs[1]
        forn_laticinios = fornecedores_objs[2]
        forn_graos = fornecedores_objs[3]
        forn_bebidas = fornecedores_objs[4]

        # 4. Lotes e Movimentações para os Insumos Existentes
        insumos = Insumo.objects.filter(ativo=True)
        hoje = timezone.now().date()
        agora = timezone.now()
        lotes_criados_count = 0
        movs_criadas_count = 0

        for insumo in insumos:
            # Seleciona local e fornecedor por categoria
            if insumo.categoria in (CategoriaInsumo.CARNES_AVES, CategoriaInsumo.PESCADOS):
                local = locais_map[TipoLocalArmazenamento.CAMARA_CONGELADOS]
                fornecedor = forn_carnes
                dias_validade = 120
            elif insumo.categoria in (CategoriaInsumo.HORTIFRUTI, CategoriaInsumo.FRUTAS):
                local = locais_map[TipoLocalArmazenamento.HORTIFRUTI]
                fornecedor = forn_horti
                dias_validade = 14
            elif insumo.categoria in (CategoriaInsumo.LATICINIOS_OLEOS,):
                local = locais_map[TipoLocalArmazenamento.CAMARA_RESFRIADOS]
                fornecedor = forn_laticinios
                dias_validade = 45
            elif insumo.categoria in (CategoriaInsumo.BEBIDAS_BASES,):
                local = locais_map[TipoLocalArmazenamento.CAMARA_RESFRIADOS]
                fornecedor = forn_bebidas
                dias_validade = 60
            else:
                local = locais_map[TipoLocalArmazenamento.SECO]
                fornecedor = forn_graos
                dias_validade = 180

            # Cria lotes apenas se ainda não houver lotes para o insumo
            if not insumo.lotes.exists():
                qtd_total = insumo.estoque_atual
                if qtd_total <= Decimal("0.000"):
                    qtd_total = Decimal("50.000")
                    insumo.estoque_atual = qtd_total
                    insumo.save(update_fields=["estoque_atual", "atualizado_em"])

                # Divide o estoque atual em 2 lotes (um mais próximo de vencer, outro mais novo para testar FEFO)
                lote1_qtd = round(qtd_total * Decimal("0.40"), 3)
                lote2_qtd = qtd_total - lote1_qtd

                lote1_val = hoje + timedelta(days=max(5, int(dias_validade * 0.3)))
                lote2_val = hoje + timedelta(days=dias_validade)

                lote1 = LoteInsumo.objects.create(
                    insumo=insumo,
                    numero_lote=f"LT-{hoje:%Y%m}-01-{insumo.id}",
                    fornecedor=fornecedor,
                    local_armazenamento=local,
                    data_fabricacao=hoje - timedelta(days=15),
                    data_validade=lote1_val,
                    quantidade_inicial=lote1_qtd,
                    quantidade_atual=lote1_qtd,
                    custo_unitario_aquisicao=insumo.custo_unitario,
                    status=StatusLote.ATIVO,
                    numero_nota_fiscal="NF-2026/0890",
                    chave_acesso_nfe="35260812345678000190550010000008901234567890",
                )
                lotes_criados_count += 1

                lote2 = LoteInsumo.objects.create(
                    insumo=insumo,
                    numero_lote=f"LT-{hoje:%Y%m}-02-{insumo.id}",
                    fornecedor=fornecedor,
                    local_armazenamento=local,
                    data_fabricacao=hoje - timedelta(days=5),
                    data_validade=lote2_val,
                    quantidade_inicial=lote2_qtd,
                    quantidade_atual=lote2_qtd,
                    custo_unitario_aquisicao=insumo.custo_unitario,
                    status=StatusLote.ATIVO,
                    numero_nota_fiscal="NF-2026/0942",
                    chave_acesso_nfe="35260812345678000190550010000009421234567891",
                )
                lotes_criados_count += 1

                # Registra a movimentação contábil inicial
                MovimentacaoEstoque.objects.create(
                    data_hora=agora - timedelta(days=15),
                    insumo=insumo,
                    lote=lote1,
                    local_destino=local,
                    tipo=TipoMovimentacaoEstoque.ENTRADA_COMPRA,
                    quantidade=lote1_qtd,
                    saldo_anterior=Decimal("0.000"),
                    saldo_posterior=lote1_qtd,
                    custo_unitario_momento=insumo.custo_unitario,
                    valor_total_movimento=round(lote1_qtd * insumo.custo_unitario, 2),
                    documento_fiscal=lote1.numero_nota_fiscal,
                    operador=admin_user,
                    observacao_motivo="Saldo de implantação de estoque (Lote 1).",
                )
                movs_criadas_count += 1

                MovimentacaoEstoque.objects.create(
                    data_hora=agora - timedelta(days=5),
                    insumo=insumo,
                    lote=lote2,
                    local_destino=local,
                    tipo=TipoMovimentacaoEstoque.ENTRADA_COMPRA,
                    quantidade=lote2_qtd,
                    saldo_anterior=lote1_qtd,
                    saldo_posterior=qtd_total,
                    custo_unitario_momento=insumo.custo_unitario,
                    valor_total_movimento=round(lote2_qtd * insumo.custo_unitario, 2),
                    documento_fiscal=lote2.numero_nota_fiscal,
                    operador=admin_user,
                    observacao_motivo="Recebimento de entrega programada (Lote 2).",
                )
                movs_criadas_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Fase 1 concluída com sucesso! "
                f"{len(locais_map)} locais, {len(fornecedores_objs)} fornecedores, "
                f"{lotes_criados_count} lotes e {movs_criadas_count} movimentações registradas."
            )
        )
