from django.contrib import admin
from core.models import (
    Estudante,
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
)


class ComponenteIngredienteInline(admin.TabularInline):
    model = ComponenteIngrediente
    extra = 1
    autocomplete_fields = ["insumo"]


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
class LogAcessoBandejaoAdmin(admin.ModelAdmin):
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


@admin.register(TransacaoFinanceira)
class TransacaoFinanceiraAdmin(admin.ModelAdmin):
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
