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


class CategoriaInsumo(models.TextChoices):
    CARNES_AVES = "CARNES_AVES", "Carnes e Aves"
    PESCADOS = "PESCADOS", "Peixes e Frutos do Mar"
    VEGETAL_PROTEINA = "VEGETAL_PROTEINA", "Proteínas Vegetais (Tofu, Grãos)"
    GRAOS_CEREAIS = "GRAOS_CEREAIS", "Grãos, Arroz e Farináceos"
    HORTIFRUTI = "HORTIFRUTI", "Hortifrúti, Legumes e Verduras"
    FRUTAS = "FRUTAS", "Frutas In Natura"
    LATICINIOS_OLEOS = "LATICINIOS_OLEOS", "Laticínios, Ovos e Óleos"
    TEMPEROS_CONDIMENTOS = "TEMPEROS_CONDIMENTOS", "Temperos, Condimentos e Sal"
    BEBIDAS_BASES = "BEBIDAS_BASES", "Bases de Bebidas, Sucos e Chás"
    OUTROS = "OUTROS", "Outros Insumos"


class UnidadeBaseInsumo(models.TextChoices):
    KG = "KG", "Quilograma (kg)"
    L = "L", "Litro (L)"
    UN = "UN", "Unidade (un)"


class TipoLocalArmazenamento(models.TextChoices):
    SECO = "SECO", "Despensa Seca (Grãos, Farinhas, Enlatados)"
    CAMARA_CONGELADOS = "CAMARA_CONGELADOS", "Câmara de Congelados (-18°C) - Carnes e Aves"
    CAMARA_RESFRIADOS = "CAMARA_RESFRIADOS", "Câmara de Resfriados (0°C a 4°C) - Laticínios e Embutidos"
    HORTIFRUTI = "HORTIFRUTI", "Área Climatizada de Hortifrúti (8°C a 12°C)"
    QUIMICOS = "QUIMICOS", "DML - Produtos de Limpeza e Sanitizantes"


class StatusLote(models.TextChoices):
    ATIVO = "ATIVO", "Ativo / Liberado para Consumo"
    QUARENTENA = "QUARENTENA", "Em Quarentena / Análise de Qualidade"
    VENCIDO = "VENCIDO", "Vencido / Bloqueado"
    ESGOTADO = "ESGOTADO", "Totalmente Consumido"
    REJEITADO = "REJEITADO", "Rejeitado na Entrega"


class TipoMovimentacaoEstoque(models.TextChoices):
    ENTRADA_COMPRA = "ENTRADA_COMPRA", "Entrada por Nota Fiscal / Compra"
    ENTRADA_DOACAO = "ENTRADA_DOACAO", "Entrada por Doação / Termo de Fomento"
    SAIDA_COZINHA = "SAIDA_COZINHA", "Saída para Produção / Cozinha Central"
    SAIDA_AVARIA = "SAIDA_AVARIA", "Saída por Avaria / Quebra de Embalagem"
    SAIDA_VALIDADE = "SAIDA_VALIDADE", "Saída por Validade Vencida / Deterioração"
    SAIDA_DESCARTE_CONTAMINACAO = "SAIDA_DESCARTE_CONTAMINACAO", "Descarte por Não-Conformidade Sanitária"
    AJUSTE_INVENTARIO_SOBRA = "AJUSTE_INVENTARIO_SOBRA", "Ajuste de Balanço (Sobra de Contagem)"
    AJUSTE_INVENTARIO_FALTA = "AJUSTE_INVENTARIO_FALTA", "Ajuste de Balanço (Falta de Contagem)"
    TRANSFERENCIA_ENTRE_LOCAIS = "TRANSFERENCIA_ENTRE_LOCAIS", "Transferência entre Almoxarifados"


# Alias semântico para descarte/avaria
TipoMovimentacaoEstoque.PERDA_AVARIA = TipoMovimentacaoEstoque.SAIDA_AVARIA


class StatusRequisicaoProducao(models.TextChoices):
    RASCUNHO = "RASCUNHO", "Planejada / Em Aberto"
    SEPARADA = "SEPARADA", "Separada no Almoxarifado"
    ENTREGUE = "ENTREGUE", "Recebida na Cozinha Central (Baixa Efetivada)"
    CANCELADA = "CANCELADA", "Cancelada"


# Aliases semânticos para fluxo de requisição
StatusRequisicaoProducao.APROVADA = StatusRequisicaoProducao.SEPARADA
StatusRequisicaoProducao.DISPENSADA = StatusRequisicaoProducao.ENTREGUE


class StatusInventario(models.TextChoices):
    ABERTO = "ABERTO", "Contagem em Andamento (Estoque Congelado)"
    CONCILIADO = "CONCILIADO", "Aguardando Aprovação de Ajuste"
    APROVADO = "APROVADO", "Finalizado com Lançamentos de Ajuste Gerados"
    CANCELADO = "CANCELADO", "Cancelado"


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

    # Códigos de Confirmação Manual / Pendência do Operador
    PENDENTE_CONFIRMACAO_OPERADOR = "PENDENTE_CONFIRMACAO_OPERADOR", "Pendente: Repetição de Refeição Aguardando Liberação do Operador"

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


# ==============================================================================
# FICHAS TÉCNICAS E INGREDIENTES POR PORÇÃO (INSTITUCIONAL RU / BANDEJÃO)
# ==============================================================================

INGREDIENTES_PADRAO_RECEITAS = {
    # Acompanhamentos
    "Arroz Branco Agulhinha": "60g de arroz agulhinha cru, 0.5ml de azeite, 1.5g de alho picado, 0.3g de sal refinado, 120ml de água",
    "Arroz Integral com Gergelim": "60g de arroz integral cru, 3g de sementes de gergelim tostadas, 0.5ml de azeite, 1.5g de alho, 0.3g de sal, 150ml de água",
    "Arroz Integral com Linhaça": "60g de arroz integral cru, 3g de sementes de linhaça dourada, 0.5ml de azeite, 1.5g de alho, 0.3g de sal, 150ml de água",
    "Farofa Crocante de Alho": "35g de farinha de mandioca torrada, 5g de alho dourado laminado, 2ml de óleo vegetal, 0.2g de sal, 1g de salsinha fresca",
    "Feijão Carioca": "50g de feijão carioca cru, 0.5ml de óleo vegetal, 1.5g de alho amassado, 6g de cebola picada, 0.1g de folha de louro, 0.3g de sal, 150ml de água",
    "Feijão Carioca Especial": "50g de feijão carioca cru, 0.5ml de azeite, 2g de alho amassado, 8g de cebola roxa, 0.1g de louro, 0.3g de sal, 150ml de água",
    "Feijão Fradinho Temperado": "50g de feijão fradinho cru, 1ml de azeite extravirgem, 10g de pimentão colorido, 5g de cebola picada, 1g de coentro, 0.3g de sal",
    "Feijão Preto": "50g de feijão preto cru, 0.5ml de óleo vegetal, 1.5g de alho amassado, 6g de cebola, 0.1g de louro, 0.3g de sal, 160ml de água",
    "Feijão Preto Carioca": "50g de feijão preto cru, 0.5ml de óleo vegetal, 2g de alho picado, 8g de cebola picada, 0.1g de louro, 0.3g de sal, 160ml de água",

    # Proteínas
    "Almôndegas ao Molho Sugo": "110g de carne moída bovina magra, 15g de farelo de pão, 10g de cebola ralada, 1g de alho, 50ml de molho de tomate artesanal, 0.5g de sal, orégano",
    "Bife ao molho madeira": "120g de alcatra bovina, 30ml de caldo de carne artesanal, 10ml de vinho tinto seco, 8g de cogumelo champignon, 2g de amido de milho, 1g de alho, 0.4g de sal",
    "Bife de Alcatra Acebolado": "120g de alcatra bovina fresca, 35g de cebola em rodelas, 1ml de óleo de soja, 1g de alho amassado, 0.4g de sal refinado, 0.05g de pimenta-do-reino",
    "Bisteca Suína Grelhada": "130g de bisteca suína limpa com osso, 1g de alho amassado, 5ml de suco de limão fresco, 0.5ml de azeite, 0.4g de sal, alecrim a gosto",
    "Carne Moída com Batatas e Ervilhas": "90g de carne moída bovina de primeira, 30g de batata inglesa em cubos, 15g de ervilhas frescas, 10g de molho de tomate, 1g de alho, 6g de cebola, 0.4g de sal",
    "Carne Moída com Legumes": "90g de carne moída bovina, 20g de cenoura picada, 15g de vagem em rodelas, 10g de milho verde, 1g de alho, 5g de cebola, 0.4g de sal",
    "Carne de Panela com Molho Rústico": "120g de acém bovino em cubos, 30g de batata em rodelas grossas, 15g de cenoura, 20ml de caldo rústico, 1.5g de alho, 8g de cebola, 0.4g de sal",
    "Costelinha Suína ao Forno com Limão": "140g de costelinha suína in natura, 8ml de suco de limão taiti, 1.5g de alho triturado, 0.5ml de azeite, 0.5g de sal refinado, 0.1g de páprica doce",
    "Escondidinho de Frango Desfiado": "80g de peito de frango cozido e desfiado, 70g de purê de mandioca com leite, 10g de molho de tomate caseiro, 5g de requeijão cremoso, 0.4g de sal",
    "Feijoada Tradicional Completa": "80g de feijão preto cru, 30g de lombo suíno, 20g de carne-seca desfiada, 20g de linguiça calabresa defumada, 1.5g de alho, 10g de cebola, 0.1g de louro",
    "Filé de Frango Grelhado": "130g de peito de frango sem osso, 1g de alho amassado, 0.5ml de azeite, 3ml de suco de limão, 0.4g de sal refinado, 0.05g de pimenta branca",
    "Filé de Peixe ao Molho de Ervas": "120g de filé de tilápia fresca, 5ml de azeite de oliva, 3g de ervas finas (salsa, cebolinha, tomilho), 5ml de suco de limão, 0.4g de sal",
    "Frango Assado Especial de Domingo": "140g de coxa e sobrecoxa com osso, 1g de alho, 5ml de suco de laranja, 0.5ml de óleo vegetal, 0.4g de sal, 0.1g de colorau",
    "Frango Grelhado com Ervas": "130g de peito de frango sem pele, 1g de alho, 0.5ml de azeite extravirgem, 2g de alecrim e orégano frescos, 0.4g de sal refinado",
    "Frango Xadrez com Pimentões": "110g de peito de frango em cubos, 20g de pimentão vermelho, 20g de pimentão verde, 15g de cebola em pétalas, 8g de amendoim torrado, 5ml de shoyu, 0.3g de sal",
    "Iscas de Carne Bovina Salteadas": "110g de coxão mole em tiras, 1ml de óleo de soja, 1.5g de alho amassado, 8g de cebola fatiada, 0.4g de sal refinado, cheiro-verde a gosto",
    "Iscas de Carne com Cebola": "110g de alcatra em tiras, 25g de cebola juliene, 1ml de óleo vegetal, 1g de alho picado, 0.4g de sal, 0.05g de pimenta-do-reino",
    "Iscas de Frango Acebolado": "120g de peito de frango em tiras, 25g de cebola dourada em rodelas, 0.5ml de óleo vegetal, 1g de alho amassado, 0.4g de sal, salsa picada",
    "Iscas de Peixe Empanado": "110g de filé de pescada em iscas, 15g de farinha de rosca, 10g de fubá mimoso, 3ml de limão, 1g de alho, 0.4g de sal, óleo para grelhar",
    "Lombinho ao Molho Barbecue": "120g de lombo suíno assado fatiado, 25ml de molho barbecue caseiro, 1g de alho, 0.5ml de azeite, 0.4g de sal refinado",
    "Omelete de Forno com Queijo": "2 unidades de ovos frescos de galinha, 20g de queijo minas frescal ralado, 10g de tomate em cubinhos, 5g de cebolinha picada, 0.3g de sal",
    "Peito de Frango Empanado": "120g de filé de peito de frango, 20g de farinha de rosca fina, 5g de farinha de trigo, 1g de alho picado, 0.4g de sal, 0.05g de pimenta",
    "Picadinho de Carne ao Molho": "110g de carne bovina em cubos pequenos, 25ml de molho de tomate rústico, 10g de cenoura em cubos, 1.5g de alho, 8g de cebola, 0.4g de sal",
    "Sobrecoxa Assada Dourada": "140g de sobrecoxa de frango limpa, 1g de alho amassado, 0.5ml de óleo vegetal, 0.4g de sal refinado, 0.1g de páprica e cúrcuma",
    "Sopa Creme de Frango com Mandioca": "50g de peito de frango desfiado, 80g de mandioca cozida batida, 150ml de caldo de legumes, 1g de alho, 5g de cebola, 0.3g de sal, salsinha fresca",
    "Strogonoff Clássico de Carne": "110g de alcatra bovina em tiras finas, 25g de creme de leite leve, 15g de cogumelos champignon laminados, 10g de extrato de tomate, 3g de mostarda, 0.4g de sal",

    # Vegano
    "Almôndegas de Lentilha": "60g de lentilha marrom cozida, 15g de aveia em flocos finos, 8g de cebola picada, 1g de alho, 0.3g de sal, cheiro-verde fresco a gosto",
    "Almôndegas de Lentilha ao Pomodoro": "60g de lentilha cozida, 15g de aveia em flocos, 40ml de molho de tomate pomodoro com manjericão, 1g de alho, 0.3g de sal",
    "Bobó Vegano de Palmito Pupunha": "70g de mandioca cozida e batida, 40g de palmito pupunha em rodelas, 15ml de leite de coco, 1ml de azeite de dendê, 10g de pimentão, 0.3g de sal",
    "Escondidinho de Cogumelos com Mandioca": "50g de cogumelos paris e shimeji salteados, 80g de purê de mandioca com azeite, 10g de molho de tomate, 1g de alho, 0.3g de sal",
    "Estrogonofe de Cogumelos": "60g de cogumelos champignon e paris frescos, 30g de creme vegetal de aveia, 10g de molho de tomate, 3g de mostarda amarela, 1g de alho, 0.3g de sal",
    "Estrogonofe de Cogumelos Shimeji": "60g de cogumelos shimeji frescos desfiados, 30g de leite de castanha-de-caju caseiro, 10g de molho de tomate, 3g de mostarda amarela, 1g de alho, 0.3g de sal",
    "Falafel Assado com Tahine": "60g de grão-de-bico demolhado cru, 10g de molho tahine (pasta de gergelim), 2g de cominho em pó, 1g de alho, 5g de coentro fresco, 0.3g de sal",
    "Feijoada Vegana com Tofu Defumado": "70g de feijão preto cru, 30g de tofu defumado artesanal em cubos, 20g de abóbora cabotiá, 15g de cenoura, 1.5g de alho, 0.1g de louro, 0.3g de sal",
    "Feijão Branco Refogado com Legumes": "60g de feijão branco cozido, 20g de abobrinha em cubos, 15g de cenoura, 10g de tomate picado, 1g de alho, 0.5ml de azeite, 0.3g de sal",
    "Grão-de-Bico ao Curry com Tofu": "55g de grão-de-bico cozido, 35g de tofu prensado em cubos, 15ml de leite de coco leve, 1.5g de curry em pó indiano, 1g de gengibre fresco, 0.3g de sal",
    "Hambúrguer Artesanal de Grão-de-Bico": "70g de grão-de-bico cozido amassado, 15g de farinha de aveia, 8g de cenoura ralada, 1g de alho amassado, 0.5ml de azeite, 0.3g de sal",
    "Moqueca de Grão-de-Bico com Dendê": "50g de grão-de-bico cozido, 20ml de leite de coco, 15g de pimentão amarelo, 15g de tomate pelado, 10g de cebola, 1ml de azeite de dendê, 1g de coentro, 0.3g de sal",
    "Quibe de Soja Assado com Hortelã": "45g de proteína de soja miúda texturizada, 25g de trigo para quibe demolhado, 3g de folhas de hortelã fresca picadas, 8g de cebola, 0.3g de sal",
    "Risoto Vegano de Cogumelos Frescos": "60g de arroz arbóreo cru, 30g de cogumelos frescos salteados, 10ml de caldo de legumes aromático, 2ml de azeite extravirgem, 1g de alho-poró, 0.3g de sal",
    "Sopa Creme de Legumes com Croutons": "40g de abóbora, 30g de batata, 20g de cenoura, 15g de chuchu cozidos e batidos, 15g de croutons torrados de pão integral, 0.3g de sal",
    "Tofu Salteado com Brócolis e Shoyu": "75g de tofu firme orgânico em cubos, 45g de floretes de brócolis ninja, 5ml de molho shoyu tradicional, 1ml de óleo de gergelim tostado, 1g de gengibre",
    "Yakisoba Vegano de Legumes": "50g de macarrão para yakisoba sem ovos, 25g de acelga, 20g de brócolis, 15g de cenoura em tiras, 10g de pimentão, 6ml de molho à base de shoyu e gergelim",

    # Guarnições
    "Batata Rústica Assada com Alecrim": "110g de batata asterix com casca, 1ml de azeite de oliva, 0.5g de alecrim fresco, 0.3g de sal refinado",
    "Batata Rústica ao Forno": "110g de batata inglesa fresca com casca em gomos, 1ml de azeite, 0.2g de páprica doce defumada, 0.3g de sal refinado",
    "Batata Rústica com Alecrim": "110g de batata fresca com casca em gomos, 1ml de azeite extravirgem, 0.5g de alecrim fresco, 0.3g de sal marinho",
    "Batata Souté com Salsinha": "100g de batata bolinha cozida sem casca, 2g de manteiga com sal, 1g de salsinha fresca finamente picada, 0.2g de sal refinado",
    "Couve Refogada no Azeite": "70g de folhas de couve-manteiga fatiadas fininhas, 1ml de azeite de oliva extravirgem, 1g de alho laminado dourado, 0.2g de sal",
    "Farofa Crocante de Cenoura": "35g de farinha de mandioca flocada, 20g de cenoura fresca ralada fina, 2ml de óleo vegetal de girassol, 5g de cebola picada, 0.2g de sal",
    "Farofa Rica de Cenoura e Ovos": "30g de farinha de mandioca, 15g de cenoura ralada, 1/2 unidade de ovo caipira cozido picado, 1.5ml de óleo vegetal, 0.2g de sal, salsinha",
    "Farofa Tradicional de Milho": "35g de farinha de milho amarela em flocos, 5g de cebola dourada, 2ml de óleo vegetal, 0.2g de sal refinado, 1g de cebolinha picada",
    "Legumes Assados com Azeite e Ervas": "35g de abobrinha em rodelas, 30g de cenoura, 25g de berinjela, 15g de cebola roxa, 1.5ml de azeite extravirgem, 0.3g de sal, tomilho e orégano",
    "Macarrão Alho e Óleo": "70g de espaguete cru de sêmola, 2ml de azeite de oliva, 2g de alho laminado frito dourado, 0.3g de sal, salsinha fresca picada",
    "Macarrão Alho e Óleo com Ervas": "70g de massa pene crua, 2ml de azeite de oliva extravirgem, 2g de alho laminado, 1g de manjericão e salsa frescos, 0.3g de sal",
    "Mandioca Cozida na Manteiga de Garrafa": "110g de mandioca mansa cozida macia, 2.5ml de manteiga de garrafa nordestina, 0.3g de sal refinado, cheiro-verde a gosto",
    "Pirão de Peixe Tradicional": "40g de farinha de mandioca fina, 120ml de caldo concentrado de peixe e legumes, 1g de coentro fresco picado, 0.3g de sal refinado",
    "Polenta Cremosa com Parmesão": "35g de fubá mimoso pré-cozido, 150ml de água mineral, 5g de queijo parmesão ralado, 1g de manteiga, 0.3g de sal refinado",
    "Purê de Batata Doce Aveludado": "110g de batata-doce cozida e espremida, 15ml de leite desnatado, 1.5g de manteiga sem sal, 0.2g de sal, noz-moscada ralada a gosto",
    "Purê de Mandioquinha": "100g de mandioquinha (batata baroa) cozida e amassada, 15ml de leite integral, 2g de manteiga com sal, 0.2g de sal refinado",
    "Purê de Mandioquinha Cremoso": "100g de batata baroa selecionada cozida, 20ml de leite integral pasteurizado, 2g de manteiga de primeira qualidade, 0.2g de sal refinado",
    "Torradas Artesanais com Ervas": "30g de pão francês fatiado fino, 1.5ml de azeite extravirgem, 0.2g de orégano desidratado e alecrim seco, 0.1g de sal",

    # Saladas
    "Abobrinha Grelhada com Ervas": "60g de abobrinha italiana fatiada em tiras finas, 0.8ml de azeite extravirgem, 0.2g de orégano seco, 0.1g de sal marinho",
    "Acelga Fatiada com Gergelim": "50g de folhas de acelga fresca fatiadas finamente, 2g de sementes de gergelim tostadas, 0.5ml de azeite, 0.1g de sal refinado",
    "Alface Americana e Tomate": "30g de folhas de alface americana crocante, 40g de tomate caqui em fatias, 0.8ml de azeite extravirgem, 0.1g de sal marinho",
    "Alface Crespa e Roxa": "25g de alface crespa hidropônica, 25g de alface roxa fresca, 0.8ml de azeite extravirgem, 1ml de vinagre de maçã, 0.1g de sal",
    "Beterraba Cozida": "70g de beterraba fresca cozida e fatiada em rodelas, 0.5ml de azeite de oliva, 0.1g de sal refinado",
    "Beterraba Cozida com Cheiro Verde": "70g de beterraba cozida em cubos médios, 2g de salsinha e cebolinha frescas, 0.5ml de azeite, 0.1g de sal refinado",
    "Cenoura Baby Cozida": "60g de cenouras baby tenras cozidas no vapor, 0.5ml de azeite de oliva, 0.1g de sal refinado",
    "Cenoura Cozida no Vapor": "65g de cenoura fresca em rodelas onduladas cozidas no vapor, 0.5ml de azeite de oliva, 0.1g de sal refinado",
    "Cenoura e Beterraba Raladas": "35g de cenoura fresca ralada fina, 35g de beterraba crua ralada fina, 0.8ml de azeite, 0.1g de sal refinado",
    "Chuchu ao Vapor Temperado": "70g de chuchu tenro em fatias cozido no vapor, 0.5ml de azeite de oliva extravirgem, 0.1g de sal marinho, orégano desidratado",
    "Mix de Folhas": "20g de alface crespa, 15g de alface americana, 15g de rúcula selecionada, 0.8ml de azeite extravirgem, 0.1g de sal refinado",
    "Mix de Folhas Frescas": "20g de alface lisa, 15g de alface roxa, 15g de agrião fresco, 0.8ml de azeite extravirgem, 0.1g de sal refinado",
    "Mix de Folhas Leves": "25g de alface americana, 15g de endívia, 10g de alface mimosa, 0.8ml de azeite extravirgem, 0.1g de sal",
    "Mix de Folhas Nobres": "20g de rúcula hidropônica, 15g de radicchio roxo, 15g de alface romana, 0.8ml de azeite extravirgem, 0.1g de sal",
    "Mix de Folhas Verdes": "20g de alface crespa verde, 15g de chicória escarola, 15g de agrião, 0.8ml de azeite extravirgem, 0.1g de sal",
    "Mix de Folhas com Rúcula": "25g de alface americana higienizada, 25g de folhas de rúcula jovem, 0.8ml de azeite extravirgem, 0.1g de sal",
    "Mix de Folhas com Tomate Cereja": "30g de mix de alfaces variadas, 30g de tomates-cereja maduros partidos ao meio, 0.8ml de azeite extravirgem, 0.1g de sal",
    "Mix de Folhas e Pepino Japonês": "30g de alface crespa fresca, 30g de pepino japonês com casca em rodelas finas, 0.8ml de azeite, 0.1g de sal",
    "Pepino com Ervas": "60g de pepino comum higienizado fatiado, 0.5g de hortelã picada, 0.5g de endro/dill, 0.5ml de azeite, 0.1g de sal refinado",
    "Salada Tropical com Manga": "25g de alface americana, 15g de rúcula, 25g de manga tommy madura em cubos, 0.8ml de azeite extravirgem, 0.1g de sal",
    "Salada Verde com Alface e Rúcula": "25g de folhas de alface crespa, 25g de folhas de rúcula frescas, 0.8ml de azeite de oliva, 0.1g de sal refinado",
    "Salada de Cenoura Ralada": "65g de cenoura fresca ralada fininha, 0.5ml de azeite extravirgem, gotas de suco de limão taiti, 0.1g de sal",
    "Salada de Folhas Verdes": "25g de alface crespa selecionada, 25g de folhas de espinafre baby, 0.8ml de azeite extravirgem, 0.1g de sal refinado",
    "Salada de Rabanete com Limão": "50g de rabanetes frescos laminados bem finos, 3ml de suco de limão taiti fresco, 0.5ml de azeite, 0.1g de sal marinho",
    "Salada de Repolho Bicolor": "35g de repolho verde ralado finamente, 25g de repolho roxo ralado, 1ml de vinagre de maçã, 0.5ml de azeite, 0.1g de sal",
    "Salada de Vinagrete Fresco": "30g de tomate em cubinhos, 20g de cebola picada, 15g de pimentão verde, 2ml de vinagre de vinho branco, 1ml de azeite, 0.2g de sal",
    "Tabule Tradicional": "20g de trigo para quibe hidratado, 25g de tomate em cubinhos, 15g de pepino, 5g de hortelã, 5g de salsinha, 1ml de azeite, 2ml de limão, 0.2g de sal",
    "Tomate Caqui com Manjericão": "70g de fatias de tomate caqui maduro, 2g de folhas de manjericão fresco de horta, 0.8ml de azeite extravirgem, 0.1g de sal",
    "Tomate Italiano": "70g de gomos de tomate italiano higienizado maduro, 0.8ml de azeite extravirgem, 0.1g de sal refinado",
    "Tomate em Rodelas com Manjericão": "70g de tomate em rodelas, 2g de folhas de manjericão fresco, 0.8ml de azeite de oliva, 0.1g de sal marinho",
    "Tomate em Rodelas com Orégano": "70g de tomate em rodelas maduro, 0.3g de orégano desidratado aromático, 0.8ml de azeite de oliva, 0.1g de sal marinho",

    # Bebidas
    "Chá Gelado de Pêssego": "200ml de infusão de chá preto gelado, 30ml de polpa de pêssego natural, 6g de açúcar cristal, cubos de gelo",
    "Chá Mate Gelado com Limão": "200ml de infusão de erva-mate tostada concentrada, 15ml de suco de limão fresco taiti, 5g de açúcar orgânico, gelo",
    "Chá de Camomila Gelado com Maçã": "200ml de infusão de flores de camomila, 30ml de suco natural de maçã integral, cubos de gelo filtrado",
    "Refresco de Abacaxi com Hortelã": "60g de polpa de abacaxi maduro, 3 folhas de hortelã fresca, 180ml de água mineral, 5g de açúcar cristal",
    "Refresco de Frutas Cítricas": "20ml de suco de limão taiti, 30ml de suco de laranja pera, 190ml de água mineral, 6g de açúcar refinado",
    "Refresco de Limonada Suíça": "40ml de suco de limão taiti batido com casca macerada, 190ml de água filtrada, 8g de açúcar cristal",
    "Refresco de Maracujá": "40ml de polpa natural de maracujá azedo com sementes, 190ml de água potável, 8g de açúcar cristal",
    "Suco Natural de Acerola": "70g de acerolas frescas selecionadas batidas, 180ml de água mineral, 6g de açúcar cristal",
    "Suco Natural de Laranja 250ml": "250ml de suco de laranja pera 100% integral espremido na hora, sem adição de água",
    "Suco Natural de Maracujá": "50g de polpa concentrada de maracujá fresco, 180ml de água mineral gelada, 8g de açúcar cristal",
    "Suco de Caju 250ml": "60g de polpa integral de caju congelada, 190ml de água mineral, 6g de açúcar cristal",
    "Suco de Goiaba 250ml": "60g de polpa integral de goiaba vermelha rica em licopeno, 190ml de água mineral, 6g de açúcar cristal",
    "Suco de Uva Integral Diluído": "125ml de suco de uva tinto 100% integral sem conservantes, 125ml de água mineral gelada",
    "Suco de Uva Natural 250ml": "250ml de suco de uva integral pasteurizado de cooperativa agrícola gaúcha",

    # Frutas
    "Abacaxi em Fatias": "1 fatia grossa de abacaxi pérola maduro descascado (aprox. 110g in natura)",
    "Banana Prata": "1 unidade de banana prata fresca com casca (aprox. 90g in natura)",
    "Laranja Pera Fatiada": "1 unidade de laranja pera fresca descascada e cortada em quartos (aprox. 130g in natura)",
    "Laranja Pera em Rodelas": "1 unidade de laranja pera em rodelas higienizadas (aprox. 120g in natura)",
    "Mamão Papaya com Gotas de Limão": "1/2 unidade de mamão papaya pequeno sem sementes (aprox. 120g in natura), 2ml de gotas de limão taiti",
    "Maçã Fuji": "1 unidade de maçã fuji nacional higienizada com casca (aprox. 120g in natura)",
    "Maçã Gala": "1 unidade de maçã gala fresca selecionada higienizada (aprox. 120g in natura)",
    "Melancia Fatiada Gelada": "1 talhada generosa de melancia vermelha fresca (aprox. 180g in natura com casca)",
    "Melancia em Fatias": "1 fatia triangular de melancia fresca madura (aprox. 160g in natura)",
    "Melão Fatiado": "1 fatia de melão amarelo doce fatiado sem sementes (aprox. 140g in natura)",
    "Pera Willians": "1 unidade de pera willians fresca madura higienizada (aprox. 120g in natura)",
    "Tangerina Ponkan": "1 unidade de tangerina ponkan madura de casca solta (aprox. 130g in natura)",
}


def obter_ingredientes_padrao(nome: str, tipo: str = "") -> str:
    """
    Retorna os ingredientes detalhados por porção (ficha técnica institucional) para o item culinário.
    Caso o item não esteja no catálogo padrão, gera uma composição proporcional e balanceada.
    """
    if nome in INGREDIENTES_PADRAO_RECEITAS:
        return INGREDIENTES_PADRAO_RECEITAS[nome]
    
    t = str(tipo).upper()
    if t == "PROTEINA":
        return f"120g de {nome.lower()}, 1g de alho amassado, 0.5ml de azeite, 0.4g de sal"
    elif t == "VEGANO":
        return f"100g de base vegetal ({nome.lower()}), 1g de alho, 0.5ml de azeite, 0.3g de sal"
    elif t == "GUARNICAO":
        return f"90g de {nome.lower()}, 1ml de óleo vegetal, 0.3g de sal"
    elif t == "ACOMPANHAMENTO":
        return f"60g de {nome.lower()} cru, 0.5ml de azeite, 1g de alho, 0.3g de sal"
    elif t == "SALADA":
        return f"60g de {nome.lower()} fresco, 0.8ml de azeite extravirgem, 0.1g de sal"
    elif t == "BEBIDA":
        return f"200ml de {nome.lower()}, 5g de açúcar (opcional)"
    elif t == "FRUTA":
        return f"1 unidade/porção de {nome.lower()} in natura (aprox. 100g)"
    return f"1 porção padrão institucional de {nome.lower()}"
