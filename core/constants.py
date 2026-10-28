from decimal import Decimal
from django.db import models

# Tarifação Padrão do Restaurante Universitário
PRECO_CAFE = Decimal("0.70")
PRECO_ALMOCO = Decimal("1.45")
PRECO_JANTAR = Decimal("1.45")


class CategoriaEstudante(models.TextChoices):
    GERAL = "GERAL", "Geral (Pagante)"
    BOLSISTA = "BOLSISTA", "Bolsista (Isento)"
    ALOJADO = "ALOJADO", "Alojado (Isento)"


class StatusElegibilidade(models.TextChoices):
    ATIVO = "ATIVO", "Matrícula Ativa / Elegível"
    TRANCADO = "TRANCADO", "Matrícula Trancada"
    FORMADO = "FORMADO", "Concluído / Não Estuda Mais"
    DESLIGADO = "DESLIGADO", "Desligado / Jubilado"
    SUSPENSO = "SUSPENSO", "Benefício Suspenso / Inelegível"
    INVALIDA = "INVALIDA", "Matrícula Inválida / Cancelada"


class TipoRefeicao(models.TextChoices):
    CAFE = "CAFE", "Café da Manhã"
    ALMOCO = "ALMOCO", "Almoço"
    JANTAR = "JANTAR", "Jantar"


class TipoComponenteCardapio(models.TextChoices):
    PROTEINA = "PROTEINA", "Proteína Principal (Animal)"
    VEGANO = "VEGANO", "Opção Vegana (Proteína Vegetal)"
    GUARNICAO = "GUARNICAO", "Guarnição"
    ACOMPANHAMENTO = "ACOMPANHAMENTO", "Acompanhamento"
    SALADA = "SALADA", "Salada"
    BEBIDA = "BEBIDA", "Bebida"
    FRUTA = "FRUTA", "Fruta / Sobremesa"


class TipoTrocaRefeicao(models.TextChoices):
    NENHUMA = "NENHUMA", "Nenhuma"
    DOIS_ALMOCOS_SEM_JANTA_HOJE = "DOIS_ALMOCOS_SEM_JANTA_HOJE", "2º Almoço (Bloqueia Jantar de Hoje)"
    DUAS_JANTAS_SEM_ALMOCO_AMANHA = "DUAS_JANTAS_SEM_ALMOCO_AMANHA", "2º Jantar (Bloqueia Almoço de Amanhã)"


class TipoTransacao(models.TextChoices):
    RECARGA = "RECARGA", "Recarga de Créditos"
    DEBITO_REFEICAO = "DEBITO_REFEICAO", "Débito de Refeição"
    AJUSTE_ESTORNO = "AJUSTE_ESTORNO", "Ajuste / Estorno"


class MotivoDecisaoAcesso(models.TextChoices):
    # Códigos de Sucesso
    LIBERADO_REGULAR = "LIBERADO_REGULAR", "Acesso Liberado (1ª Entrada do Turno)"
    LIBERADO_TROCA_2_ALMOCOS = "LIBERADO_TROCA_2_ALMOCOS", "Acesso Liberado (2º Almoço - Troca pelo Jantar de Hoje)"
    LIBERADO_TROCA_2_JANTARES = "LIBERADO_TROCA_2_JANTARES", "Acesso Liberado (2º Jantar - Troca pelo Almoço de Amanhã)"

    # Códigos de Bloqueio / Negativa
    NEGADO_REFEICAO_FECHADA = "NEGADO_REFEICAO_FECHADA", "Negado: Turno de Refeição Fechado ou Bloqueado"
    NEGADO_MATRICULA_NAO_ENCONTRADA = "NEGADO_MATRICULA_NAO_ENCONTRADA", "Negado: Matrícula Inexistente no Sistema"
    NEGADO_MATRICULA_FORMATO_INVALIDO = "NEGADO_MATRICULA_FORMATO_INVALIDO", "Negado: Formato de Matrícula Inválido"
    NEGADO_INELEGIVEL = "NEGADO_INELEGIVEL", "Negado: Estudante Inelegível (Trancado/Formado/Suspenso)"
    NEGADO_SALDO_INSUFICIENTE = "NEGADO_SALDO_INSUFICIENTE", "Negado: Saldo Insuficiente"
    NEGADO_LIMITE_CAFE_ATINGIDO = "NEGADO_LIMITE_CAFE_ATINGIDO", "Negado: Já realizou o Café da Manhã hoje"
    NEGADO_LIMITE_ALMOCO_SEM_PERMISSAO_TROCA = "NEGADO_LIMITE_ALMOCO_SEM_PERMISSAO_TROCA", "Negado: 1º Almoço já realizado e sem autorização para levar 2 Almoços"
    NEGADO_LIMITE_ALMOCO_MAXIMO_ATINGIDO = "NEGADO_LIMITE_ALMOCO_MAXIMO_ATINGIDO", "Negado: Limite máximo de 2 Almoços já atingido hoje"
    NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM = "NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM", "Negado: Almoço bloqueado pois retirou 2 Jantares no dia anterior"
    NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE = "NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE", "Negado: Jantar bloqueado pois retirou 2 Almoços hoje"
    NEGADO_LIMITE_JANTA_SEM_PERMISSAO_TROCA = "NEGADO_LIMITE_JANTA_SEM_PERMISSAO_TROCA", "Negado: 1º Jantar já realizado e sem autorização para levar 2 Jantares"
    NEGADO_LIMITE_JANTA_MAXIMO_ATINGIDO = "NEGADO_LIMITE_JANTA_MAXIMO_ATINGIDO", "Negado: Limite máximo de 2 Jantares já atingido hoje"
    NEGADO_TROCA_JANTA_CONFLITO_ALMOCO_AMANHA = "NEGADO_TROCA_JANTA_CONFLITO_ALMOCO_AMANHA", "Negado: Conflito na troca de jantar"
