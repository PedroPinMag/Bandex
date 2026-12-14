from django.contrib import admin
from core.models import (
    Estudante,
    PerfilFuncionario,
    PontoDeEntrada,
    ConfiguracaoOperacional,
    ComponenteCardapio,
    CardapioRefeicao,
    RefeicaoPreProgramada,
    LogAcessoBandejao,
    TransacaoFinanceira,
    Insumo,
    ComponenteIngrediente,
    CalendarioAcademico,
    MetricaConsumoRefeicao,
    AlmoxarifadoLocal,
    Fornecedor,
    LoteInsumo,
    RequisicaoProducao,
    ItemRequisicaoProducao,
    MovimentacaoEstoque,
    InventarioEstoque,
    ItemInventario,
)


class _LedgerImutavelAdminMixin:
    """Protege tabelas de livro-razão/auditoria contra edição ou exclusão manual no Admin."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ComponenteIngredienteInline(admin.TabularInline):
    model = ComponenteIngrediente
    extra = 1
    autocomplete_fields = ["insumo"]


@admin.register(PerfilFuncionario)
class PerfilFuncionarioAdmin(admin.ModelAdmin):
    list_display = (
        "nome_completo",
        "user",
        "pode_acessar_catraca",
        "pode_acessar_central",
        "pode_acessar_cardapios",
        "pode_acessar_estoque",
        "pode_acessar_admin",
        "ativo",
    )
    list_filter = (
        "ativo",
        "pode_acessar_catraca",
        "pode_acessar_central",
        "pode_acessar_cardapios",
        "pode_acessar_estoque",
        "pode_acessar_admin",
    )
    search_fields = ("nome_completo", "user__username")
    list_select_related = ("user",)


@admin.register(Estudante)
class EstudanteAdmin(admin.ModelAdmin):
    list_display = (
        "matricula",
        "nome_completo",
        "categoria",
        "status_elegibilidade",
        "saldo",
        "permite_dois_almocos_por_janta",
        "permite_duas_jantas_por_almoco",
    )
    search_fields = ("matricula", "nome_completo")
    list_filter = ("categoria", "status_elegibilidade")


@admin.register(PontoDeEntrada)
class PontoDeEntradaAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nome", "ativo", "ultimo_evento_em")
    list_filter = ("ativo",)


@admin.register(ConfiguracaoOperacional)
class ConfiguracaoOperacionalAdmin(admin.ModelAdmin):
    list_display = ("id", "cafe_aberto", "almoco_aberto", "jantar_aberto", "bloqueio_emergencia", "atualizado_em")

    def has_add_permission(self, request):
        return not ConfiguracaoOperacional.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ComponenteCardapio)
class ComponenteCardapioAdmin(admin.ModelAdmin):
    list_display = ("nome", "tipo", "categoria_proteica", "valor_energetico_kcal", "vezes_utilizado", "ativo")
    list_filter = ("tipo", "categoria_proteica", "ativo")
    search_fields = ("nome",)
    inlines = [ComponenteIngredienteInline]


@admin.register(Insumo)
class InsumoAdmin(admin.ModelAdmin):
    list_display = ("codigo_sku", "nome", "categoria", "unidade_base", "fator_correcao", "custo_unitario", "estoque_atual", "ativo")
    list_filter = ("categoria", "unidade_base", "ativo")
    search_fields = ("codigo_sku", "nome")


@admin.register(ComponenteIngrediente)
class ComponenteIngredienteAdmin(admin.ModelAdmin):
    list_display = ("componente", "insumo", "quantidade_liquida_porcao", "quantidade_bruta_porcao")
    search_fields = ("componente__nome", "insumo__nome")
    list_filter = ("insumo__categoria",)
    list_select_related = ("componente", "insumo")
    autocomplete_fields = ("componente", "insumo")


@admin.register(CalendarioAcademico)
class CalendarioAcademicoAdmin(admin.ModelAdmin):
    list_display = ("data", "is_letivo", "semana_semestre", "is_semana_provas", "is_recesso", "is_feriado", "descricao_evento")
    list_filter = ("is_letivo", "is_semana_provas", "is_recesso", "is_feriado")
    date_hierarchy = "data"


@admin.register(MetricaConsumoRefeicao)
class MetricaConsumoRefeicaoAdmin(admin.ModelAdmin):
    list_display = ("data_refeicao", "tipo_refeicao", "categoria_proteina_principal", "total_checkins", "total_bolsistas", "total_pagantes")
    list_filter = ("tipo_refeicao", "categoria_proteina_principal")
    date_hierarchy = "data_refeicao"


@admin.register(CardapioRefeicao)
class CardapioRefeicaoAdmin(admin.ModelAdmin):
    list_display = ("data_refeicao", "tipo_refeicao", "calorias_totais", "criado_em")
    list_filter = ("tipo_refeicao", "data_refeicao")


@admin.register(RefeicaoPreProgramada)
class RefeicaoPreProgramadaAdmin(admin.ModelAdmin):
    list_display = ("nome", "tipo_refeicao_padrao", "ativo", "criado_em")
    search_fields = ("nome", "descricao")


@admin.register(LogAcessoBandejao)
class LogAcessoBandejaoAdmin(_LedgerImutavelAdminMixin, admin.ModelAdmin):
    list_display = (
        "data_hora",
        "matricula_lida",
        "tipo_refeicao",
        "acesso_liberado",
        "codigo_decisao",
        "valor_debitado",
        "calorias_consumidas",
    )
    list_filter = ("acesso_liberado", "tipo_refeicao", "codigo_decisao")
    search_fields = ("matricula_lida", "mensagem_decisao")
    date_hierarchy = "data_hora"
    list_select_related = ("estudante", "ponto_entrada", "operador")
    raw_id_fields = ("estudante", "cardapio", "operador")


@admin.register(TransacaoFinanceira)
class TransacaoFinanceiraAdmin(_LedgerImutavelAdminMixin, admin.ModelAdmin):
    list_display = (
        "criado_em",
        "estudante",
        "tipo",
        "valor",
        "saldo_anterior",
        "saldo_posterior",
        "codigo_documento",
    )
    list_filter = ("tipo",)
    search_fields = ("estudante__matricula", "codigo_documento")
    list_select_related = ("estudante", "operador")
    raw_id_fields = ("estudante", "operador")


# ==============================================================================
# ADMIN: ESTOQUE E ALMOXARIFADO
# ==============================================================================

@admin.register(AlmoxarifadoLocal)
class AlmoxarifadoLocalAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nome", "tipo", "temperatura_monitorada", "temperatura_alvo_celsius", "ativo")
    list_filter = ("tipo", "temperatura_monitorada", "ativo")
    search_fields = ("codigo", "nome")


@admin.register(Fornecedor)
class FornecedorAdmin(admin.ModelAdmin):
    list_display = ("nome_fantasia", "razao_social", "cnpj", "lead_time_padrao_dias", "ativo")
    search_fields = ("nome_fantasia", "razao_social", "cnpj", "numero_contrato_licitacao")
    list_filter = ("ativo",)


@admin.register(LoteInsumo)
class LoteInsumoAdmin(admin.ModelAdmin):
    list_display = ("numero_lote", "insumo", "local_armazenamento", "quantidade_atual", "data_validade", "status")
    list_filter = ("status", "local_armazenamento", "data_validade")
    search_fields = ("numero_lote", "insumo__nome", "numero_nota_fiscal", "chave_acesso_nfe")
    date_hierarchy = "data_validade"
    list_select_related = ("insumo", "local_armazenamento", "fornecedor")
    autocomplete_fields = ("insumo", "fornecedor")


class ItemRequisicaoProducaoInline(admin.TabularInline):
    model = ItemRequisicaoProducao
    extra = 0
    autocomplete_fields = ["insumo", "lote_atendido"]


@admin.register(RequisicaoProducao)
class RequisicaoProducaoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "data_refeicao", "tipo_refeicao", "comensais_previstos", "status", "nutricionista_responsavel")
    list_filter = ("status", "tipo_refeicao", "data_refeicao")
    search_fields = ("codigo",)
    inlines = [ItemRequisicaoProducaoInline]
    date_hierarchy = "data_refeicao"
    list_select_related = ("cardapio", "nutricionista_responsavel", "almoxarife_atendente")


@admin.register(MovimentacaoEstoque)
class MovimentacaoEstoqueAdmin(_LedgerImutavelAdminMixin, admin.ModelAdmin):
    list_display = ("data_hora", "tipo", "insumo", "quantidade", "saldo_anterior", "saldo_posterior", "operador")
    list_filter = ("tipo", "data_hora")
    search_fields = ("insumo__nome", "documento_fiscal", "observacao_motivo")
    date_hierarchy = "data_hora"
    list_select_related = ("insumo", "lote", "operador", "local_origem", "local_destino")
    raw_id_fields = ("insumo", "lote", "requisicao_origem", "operador")


class ItemInventarioInline(admin.TabularInline):
    model = ItemInventario
    extra = 0
    autocomplete_fields = ["insumo", "lote"]


@admin.register(InventarioEstoque)
class InventarioEstoqueAdmin(admin.ModelAdmin):
    list_display = ("codigo", "local", "data_abertura", "status", "valor_total_divergencia", "responsavel_abertura")
    list_filter = ("status", "local")
    search_fields = ("codigo", "local__nome")
    inlines = [ItemInventarioInline]
    date_hierarchy = "data_abertura"
    list_select_related = ("local", "responsavel_abertura", "responsavel_aprovacao")

