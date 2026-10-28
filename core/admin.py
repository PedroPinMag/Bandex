from django.contrib import admin
from core.models import (
    Estudante,
    PontoDeEntrada,
    ConfiguracaoOperacional,
    ComponenteCardapio,
    CardapioRefeicao,
    LogAcessoBandejao,
    TransacaoFinanceira,
)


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
    list_display = ("nome", "tipo", "valor_energetico_kcal", "vezes_utilizado", "ativo")
    list_filter = ("tipo", "ativo")
    search_fields = ("nome",)


@admin.register(CardapioRefeicao)
class CardapioRefeicaoAdmin(admin.ModelAdmin):
    list_display = ("data_refeicao", "tipo_refeicao", "calorias_totais", "criado_em")
    list_filter = ("tipo_refeicao", "data_refeicao")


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
