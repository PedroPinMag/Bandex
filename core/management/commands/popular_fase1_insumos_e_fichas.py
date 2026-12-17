import re
from decimal import Decimal
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from datetime import date, timedelta

from core.constants import CategoriaInsumo, UnidadeBaseInsumo, TipoComponenteCardapio
from core.models import ComponenteCardapio, Insumo, ComponenteIngrediente, CalendarioAcademico


# Catálogo canônico de Insumos com dados nutricionais e engenharia de alimentos (IBGE / Tabela TACO / PNAE)
# FC = Peso Bruto / Peso Líquido (descarte de casca, ossos, aparas)
# FCoc = Peso Cozido / Peso Cru (rendimento no cozimento)
CATALOGO_INSUMOS_PADRAO = {
    # Grãos e Cereais
    "INS-GRAO-ARROZ-AGULHINHA": {
        "nome": "Arroz Agulhinha Beneficiado",
        "aliases": ["arroz agulhinha", "arroz agulhinha cru", "arroz"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("2.500"),  # Arroz expande 2.5x ao cozinhar
        "custo_unitario": Decimal("5.2000"),
        "estoque_atual": Decimal("1250.000"),
        "estoque_minimo": Decimal("400.000"),
        "lead_time_dias": 2,
    },
    "INS-GRAO-ARROZ-INTEGRAL": {
        "nome": "Arroz Integral Cru",
        "aliases": ["arroz integral", "arroz integral cru"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("2.300"),
        "custo_unitario": Decimal("6.8000"),
        "estoque_atual": Decimal("480.000"),
        "estoque_minimo": Decimal("150.000"),
        "lead_time_dias": 3,
    },
    "INS-GRAO-ARROZ-ARBOREO": {
        "nome": "Arroz Arbóreo Especial",
        "aliases": ["arroz arbóreo", "arroz arbóreo cru"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("2.400"),
        "custo_unitario": Decimal("16.5000"),
        "estoque_atual": Decimal("120.000"),
        "estoque_minimo": Decimal("40.000"),
        "lead_time_dias": 4,
    },
    "INS-GRAO-FEIJAO-CAROCA": {
        "nome": "Feijão Carioca Tipo 1",
        "aliases": ["feijão carioca", "feijão carioca cru"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.020"),  # Catação de pedrinhas/grãos ruins
        "fator_coccao": Decimal("2.200"),
        "custo_unitario": Decimal("7.4000"),
        "estoque_atual": Decimal("900.000"),
        "estoque_minimo": Decimal("300.000"),
        "lead_time_dias": 2,
    },
    "INS-GRAO-FEIJAO-PRETO": {
        "nome": "Feijão Preto Tipo 1",
        "aliases": ["feijão preto", "feijão preto cru"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.020"),
        "fator_coccao": Decimal("2.200"),
        "custo_unitario": Decimal("7.8000"),
        "estoque_atual": Decimal("750.000"),
        "estoque_minimo": Decimal("250.000"),
        "lead_time_dias": 2,
    },
    "INS-GRAO-FEIJAO-FRADINHO": {
        "nome": "Feijão Fradinho Cru",
        "aliases": ["feijão fradinho", "feijão fradinho cru"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.020"),
        "fator_coccao": Decimal("2.100"),
        "custo_unitario": Decimal("8.5000"),
        "estoque_atual": Decimal("300.000"),
        "estoque_minimo": Decimal("100.000"),
        "lead_time_dias": 3,
    },
    "INS-GRAO-FEIJAO-BRANCO": {
        "nome": "Feijão Branco Selecionado",
        "aliases": ["feijão branco", "feijão branco cozido", "feijão branco cru"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.020"),
        "fator_coccao": Decimal("2.150"),
        "custo_unitario": Decimal("11.0000"),
        "estoque_atual": Decimal("200.000"),
        "estoque_minimo": Decimal("60.000"),
        "lead_time_dias": 3,
    },
    "INS-GRAO-LENTILHA": {
        "nome": "Lentilha Seca Marrom",
        "aliases": ["lentilha", "lentilha marrom cozida", "lentilha cozida"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.010"),
        "fator_coccao": Decimal("2.100"),
        "custo_unitario": Decimal("12.5000"),
        "estoque_atual": Decimal("180.000"),
        "estoque_minimo": Decimal("50.000"),
        "lead_time_dias": 3,
    },
    "INS-GRAO-GRAO-DE-BICO": {
        "nome": "Grão-de-Bico Seco",
        "aliases": ["grão-de-bico", "grão-de-bico cozido", "grão-de-bico demolhado cru"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.020"),
        "fator_coccao": Decimal("2.100"),
        "custo_unitario": Decimal("13.2000"),
        "estoque_atual": Decimal("240.000"),
        "estoque_minimo": Decimal("80.000"),
        "lead_time_dias": 3,
    },
    "INS-FARINHA-MANDIOCA": {
        "nome": "Farinha de Mandioca Torrada",
        "aliases": ["farinha de mandioca torrada", "farinha de mandioca", "farinha de mandioca flocada", "farinha de mandioca fina"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("5.8000"),
        "estoque_atual": Decimal("350.000"),
        "estoque_minimo": Decimal("100.000"),
        "lead_time_dias": 3,
    },
    "INS-FARINHA-MILHO": {
        "nome": "Farinha de Milho / Fubá",
        "aliases": ["farinha de milho", "farinha de milho amarela", "farinha de milho amarela em flocos", "fubá", "fubá mimoso", "fubá mimoso pré-cozido"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("3.500"),  # Polenta rende muito com água
        "custo_unitario": Decimal("4.2000"),
        "estoque_atual": Decimal("220.000"),
        "estoque_minimo": Decimal("60.000"),
        "lead_time_dias": 2,
    },
    "INS-FARINHA-AVEIA": {
        "nome": "Aveia em Flocos Finos",
        "aliases": ["aveia em flocos finos", "aveia em flocos", "farinha de aveia"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.500"),
        "custo_unitario": Decimal("9.5000"),
        "estoque_atual": Decimal("160.000"),
        "estoque_minimo": Decimal("40.000"),
        "lead_time_dias": 3,
    },
    "INS-FARINHA-TRIGO": {
        "nome": "Farinha de Trigo Especial",
        "aliases": ["farinha de trigo", "trigo para quibe", "trigo para quibe demolhado", "trigo para quibe hidratado"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.200"),
        "custo_unitario": Decimal("4.6000"),
        "estoque_atual": Decimal("300.000"),
        "estoque_minimo": Decimal("80.000"),
        "lead_time_dias": 2,
    },
    "INS-MASSA-ESPAGUETE": {
        "nome": "Massa / Macarrão Sêmola",
        "aliases": ["espaguete cru", "espaguete", "massa pene", "macarrão", "macarrão para yakisoba"],
        "categoria": CategoriaInsumo.GRAOS_CEREAIS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("2.200"),  # Macarrão dobra de peso ao cozinhar
        "custo_unitario": Decimal("6.2000"),
        "estoque_atual": Decimal("400.000"),
        "estoque_minimo": Decimal("120.000"),
        "lead_time_dias": 3,
    },

    # Carnes e Aves
    "INS-CARNE-FRANGO-PEITO": {
        "nome": "Peito de Frango Desossado e Congelado",
        "aliases": ["peito de frango", "filé de frango", "filé de peito de frango", "peito de frango sem pele", "peito de frango cozido e desfiado", "frango"],
        "categoria": CategoriaInsumo.CARNES_AVES,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.080"),  # Aparas de gordura
        "fator_coccao": Decimal("0.780"),  # Perda hídrica na cocção
        "custo_unitario": Decimal("17.9000"),
        "estoque_atual": Decimal("850.000"),
        "estoque_minimo": Decimal("300.000"),
        "lead_time_dias": 2,
    },
    "INS-CARNE-FRANGO-COXA": {
        "nome": "Coxa e Sobrecoxa de Frango com Osso",
        "aliases": ["coxa e sobrecoxa com osso", "sobrecoxa de frango limpa", "frango assado"],
        "categoria": CategoriaInsumo.CARNES_AVES,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.350"),  # Descarte de ossos
        "fator_coccao": Decimal("0.720"),
        "custo_unitario": Decimal("11.5000"),
        "estoque_atual": Decimal("620.000"),
        "estoque_minimo": Decimal("200.000"),
        "lead_time_dias": 2,
    },
    "INS-CARNE-BOVINA-MOIDA": {
        "nome": "Carne Moída Bovina de Primeira (Patinho/Coxão)",
        "aliases": ["carne moída bovina magra", "carne moída bovina de primeira", "carne moída bovina", "carne moída"],
        "categoria": CategoriaInsumo.CARNES_AVES,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.020"),
        "fator_coccao": Decimal("0.750"),
        "custo_unitario": Decimal("31.5000"),
        "estoque_atual": Decimal("500.000"),
        "estoque_minimo": Decimal("180.000"),
        "lead_time_dias": 2,
    },
    "INS-CARNE-BOVINA-ALCATRA": {
        "nome": "Alcatra Bovina Fresca em Peça / Bifes",
        "aliases": ["alcatra bovina", "alcatra bovina fresca", "alcatra", "alcatra em tiras"],
        "categoria": CategoriaInsumo.CARNES_AVES,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.120"),  # Limpeza de membranas e sebo
        "fator_coccao": Decimal("0.720"),
        "custo_unitario": Decimal("38.9000"),
        "estoque_atual": Decimal("420.000"),
        "estoque_minimo": Decimal("150.000"),
        "lead_time_dias": 2,
    },
    "INS-CARNE-BOVINA-ACEM": {
        "nome": "Acém / Coxão Mole Bovino em Cubos",
        "aliases": ["acém bovino", "coxão mole em tiras", "carne bovina em cubos", "carne bovina", "carne de panela", "picadinho"],
        "categoria": CategoriaInsumo.CARNES_AVES,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.150"),
        "fator_coccao": Decimal("0.680"),
        "custo_unitario": Decimal("29.0000"),
        "estoque_atual": Decimal("460.000"),
        "estoque_minimo": Decimal("160.000"),
        "lead_time_dias": 2,
    },
    "INS-CARNE-SUINA-BISTECA": {
        "nome": "Bisteca Suína com Osso Fresca",
        "aliases": ["bisteca suína", "bisteca suína limpa com osso", "costelinha suína", "lombo suíno", "lombinho"],
        "categoria": CategoriaInsumo.CARNES_AVES,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.280"),  # Osso e aparas
        "fator_coccao": Decimal("0.700"),
        "custo_unitario": Decimal("21.5000"),
        "estoque_atual": Decimal("380.000"),
        "estoque_minimo": Decimal("120.000"),
        "lead_time_dias": 2,
    },
    "INS-CARNE-FEIJOADA-EMBUTIDOS": {
        "nome": "Carnes Salgadas & Linguiça Calabresa",
        "aliases": ["carne-seca", "linguiça calabresa", "linguiça calabresa defumada", "carne-seca desfiada"],
        "categoria": CategoriaInsumo.CARNES_AVES,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.080"),
        "fator_coccao": Decimal("0.850"),
        "custo_unitario": Decimal("34.0000"),
        "estoque_atual": Decimal("250.000"),
        "estoque_minimo": Decimal("80.000"),
        "lead_time_dias": 3,
    },

    # Pescados
    "INS-PESCADO-TILAPIA": {
        "nome": "Filé de Tilápia / Peixe Branco",
        "aliases": ["filé de tilápia", "filé de pescada", "peixe"],
        "categoria": CategoriaInsumo.PESCADOS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.080"),  # Degelo e toalete
        "fator_coccao": Decimal("0.750"),
        "custo_unitario": Decimal("32.0000"),
        "estoque_atual": Decimal("300.000"),
        "estoque_minimo": Decimal("100.000"),
        "lead_time_dias": 2,
    },

    # Proteína Vegetal e Ovos
    "INS-VEGANO-TOFU": {
        "nome": "Tofu Firme Orgânico",
        "aliases": ["tofu", "tofu defumado", "tofu firme", "tofu prensado"],
        "categoria": CategoriaInsumo.VEGETAL_PROTEINA,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("0.900"),
        "custo_unitario": Decimal("24.0000"),
        "estoque_atual": Decimal("140.000"),
        "estoque_minimo": Decimal("50.000"),
        "lead_time_dias": 3,
    },
    "INS-VEGANO-PTS": {
        "nome": "Proteína Texturizada de Soja (PTS)",
        "aliases": ["proteína de soja", "proteína de soja miúda", "soja"],
        "categoria": CategoriaInsumo.VEGETAL_PROTEINA,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("2.800"),  # PTS triplica de volume ao hidratar
        "custo_unitario": Decimal("11.8000"),
        "estoque_atual": Decimal("200.000"),
        "estoque_minimo": Decimal("60.000"),
        "lead_time_dias": 3,
    },
    "INS-LATICINIO-OVO": {
        "nome": "Ovos Médios de Galinha (Dúzia/Un)",
        "aliases": ["ovo", "ovos", "ovo caipira", "ovos frescos"],
        "categoria": CategoriaInsumo.LATICINIOS_OLEOS,
        "unidade_base": UnidadeBaseInsumo.UN,
        "fator_correcao": Decimal("1.120"),  # Casca do ovo (12% do peso)
        "fator_coccao": Decimal("0.950"),
        "custo_unitario": Decimal("0.7500"),  # R$ 0,75 por ovo
        "estoque_atual": Decimal("2400.000"),
        "estoque_minimo": Decimal("800.000"),
        "lead_time_dias": 2,
    },
    "INS-LATICINIO-QUEIJO": {
        "nome": "Queijo Minas Frescal / Parmesão",
        "aliases": ["queijo minas", "queijo minas frescal", "parmesão", "queijo parmesão", "requeijão"],
        "categoria": CategoriaInsumo.LATICINIOS_OLEOS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("36.0000"),
        "estoque_atual": Decimal("85.000"),
        "estoque_minimo": Decimal("25.000"),
        "lead_time_dias": 3,
    },
    "INS-LATICINIO-CREME-LEITE": {
        "nome": "Creme de Leite / Creme Vegetal",
        "aliases": ["creme de leite", "creme vegetal", "creme de leite leve", "leite", "leite integral", "leite de coco"],
        "categoria": CategoriaInsumo.LATICINIOS_OLEOS,
        "unidade_base": UnidadeBaseInsumo.L,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("0.950"),
        "custo_unitario": Decimal("8.5000"),
        "estoque_atual": Decimal("180.000"),
        "estoque_minimo": Decimal("60.000"),
        "lead_time_dias": 2,
    },

    # Hortifrúti e Verduras
    "INS-HORTI-BATATA-INGLESA": {
        "nome": "Batata Inglesa / Asterix",
        "aliases": ["batata", "batata inglesa", "batata asterix", "batata bolinha"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.200"),  # Casca e defeitos (20% descarte)
        "fator_coccao": Decimal("0.900"),
        "custo_unitario": Decimal("4.8000"),
        "estoque_atual": Decimal("750.000"),
        "estoque_minimo": Decimal("250.000"),
        "lead_time_dias": 2,
    },
    "INS-HORTI-BATATA-DOCE": {
        "nome": "Batata-Doce Roxa/Branca",
        "aliases": ["batata-doce", "batata doce"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.220"),
        "fator_coccao": Decimal("0.920"),
        "custo_unitario": Decimal("4.5000"),
        "estoque_atual": Decimal("300.000"),
        "estoque_minimo": Decimal("100.000"),
        "lead_time_dias": 2,
    },
    "INS-HORTI-MANDIOCA": {
        "nome": "Mandioca / Aipim / Mandioquinha",
        "aliases": ["mandioca", "mandioca mansa", "mandioquinha", "batata baroa"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.350"),  # Casca grossa da mandioca
        "fator_coccao": Decimal("0.950"),
        "custo_unitario": Decimal("5.2000"),
        "estoque_atual": Decimal("420.000"),
        "estoque_minimo": Decimal("140.000"),
        "lead_time_dias": 2,
    },
    "INS-HORTI-CENOURA": {
        "nome": "Cenoura Fresca Selecionada",
        "aliases": ["cenoura", "cenoura fresca", "cenoura baby"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.180"),  # Casca e pontas
        "fator_coccao": Decimal("0.920"),
        "custo_unitario": Decimal("4.9000"),
        "estoque_atual": Decimal("450.000"),
        "estoque_minimo": Decimal("150.000"),
        "lead_time_dias": 2,
    },
    "INS-HORTI-TOMATE": {
        "nome": "Tomate Caqui / Italiano / Cereja",
        "aliases": ["tomate", "tomate caqui", "tomate italiano", "tomate-cereja", "tomates-cereja"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.120"),  # Pedúnculo e sementes
        "fator_coccao": Decimal("0.850"),
        "custo_unitario": Decimal("6.5000"),
        "estoque_atual": Decimal("400.000"),
        "estoque_minimo": Decimal("130.000"),
        "lead_time_dias": 2,
    },
    "INS-HORTI-CEBOLA": {
        "nome": "Cebola Amarela / Roxa",
        "aliases": ["cebola", "cebola picada", "cebola em rodelas", "cebola roxa"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.140"),  # Casca seca externa
        "fator_coccao": Decimal("0.800"),
        "custo_unitario": Decimal("4.2000"),
        "estoque_atual": Decimal("520.000"),
        "estoque_minimo": Decimal("180.000"),
        "lead_time_dias": 2,
    },
    "INS-HORTI-ALHO": {
        "nome": "Alho Fresco em Bulbos",
        "aliases": ["alho", "alho picado", "alho amassado", "alho triturado", "alho laminado"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.120"),  # Casca
        "fator_coccao": Decimal("0.900"),
        "custo_unitario": Decimal("26.0000"),
        "estoque_atual": Decimal("120.000"),
        "estoque_minimo": Decimal("40.000"),
        "lead_time_dias": 3,
    },
    "INS-HORTI-ALFACE": {
        "nome": "Alface Fresca (Americana/Crespa/Roxa)",
        "aliases": ["alface", "alface americana", "alface crespa", "alface roxa", "alface lisa", "mix de folhas", "mix de alfaces"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.250"),  # Talos grossos e folhas murchas externas
        "fator_coccao": Decimal("1.000"),  # Servido cru
        "custo_unitario": Decimal("7.0000"),
        "estoque_atual": Decimal("180.000"),
        "estoque_minimo": Decimal("60.000"),
        "lead_time_dias": 1,  # Hortaliça folhosa lead time diário
    },
    "INS-HORTI-COUVE": {
        "nome": "Couve-Manteiga em Maços",
        "aliases": ["couve", "couve-manteiga", "folhas de couve-manteiga"],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.280"),  # Retirada do talo central
        "fator_coccao": Decimal("0.650"),  # Murcha bastante ao refogar
        "custo_unitario": Decimal("6.5000"),
        "estoque_atual": Decimal("120.000"),
        "estoque_minimo": Decimal("40.000"),
        "lead_time_dias": 1,
    },
    "INS-HORTI-LEGUMES-VARIADOS": {
        "nome": "Legumes Diversos (Abobrinha/Beterraba/Chuchu/Brócolis)",
        "aliases": [
            "abobrinha", "abobrinha italiana", "beterraba", "beterraba fresca", "chuchu",
            "brócolis", "brócolis ninja", "berinjela", "abóbora", "abóbora cabotiá",
            "palmito", "palmito pupunha", "cogumelos", "cogumelo", "shimeji", "champignon"
        ],
        "categoria": CategoriaInsumo.HORTIFRUTI,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.200"),
        "fator_coccao": Decimal("0.850"),
        "custo_unitario": Decimal("7.5000"),
        "estoque_atual": Decimal("350.000"),
        "estoque_minimo": Decimal("120.000"),
        "lead_time_dias": 2,
    },

    # Frutas
    "INS-FRUTA-BANANA": {
        "nome": "Banana Prata Climatizada",
        "aliases": ["banana", "banana prata"],
        "categoria": CategoriaInsumo.FRUTAS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.450"),  # Casca representa 45% do peso bruto
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("5.8000"),
        "estoque_atual": Decimal("450.000"),
        "estoque_minimo": Decimal("150.000"),
        "lead_time_dias": 2,
    },
    "INS-FRUTA-MACA": {
        "nome": "Maçã Nacional (Gala/Fuji)",
        "aliases": ["maçã", "maçã gala", "maçã fuji"],
        "categoria": CategoriaInsumo.FRUTAS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.100"),  # Miolo/sementes
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("7.9000"),
        "estoque_atual": Decimal("380.000"),
        "estoque_minimo": Decimal("120.000"),
        "lead_time_dias": 3,
    },
    "INS-FRUTA-LARANJA": {
        "nome": "Laranja Pera de Mesa",
        "aliases": ["laranja", "laranja pera", "laranja pera fatiada"],
        "categoria": CategoriaInsumo.FRUTAS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.400"),  # Casca e bagaço
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("3.8000"),
        "estoque_atual": Decimal("600.000"),
        "estoque_minimo": Decimal("200.000"),
        "lead_time_dias": 2,
    },
    "INS-FRUTA-MELANCIA": {
        "nome": "Melancia Graúda",
        "aliases": ["melancia", "melancia fatiada"],
        "categoria": CategoriaInsumo.FRUTAS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.500"),  # Casca grossa (50% do peso bruto)
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("2.4000"),
        "estoque_atual": Decimal("800.000"),
        "estoque_minimo": Decimal("250.000"),
        "lead_time_dias": 2,
    },
    "INS-FRUTA-MELAO": {
        "nome": "Melão Amarelo Doce",
        "aliases": ["melão", "melão fatiado"],
        "categoria": CategoriaInsumo.FRUTAS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.380"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("4.8000"),
        "estoque_atual": Decimal("350.000"),
        "estoque_minimo": Decimal("100.000"),
        "lead_time_dias": 2,
    },
    "INS-FRUTA-ABACAXI": {
        "nome": "Abacaxi Pérola Fresco",
        "aliases": ["abacaxi", "abacaxi em fatias", "polpa de abacaxi"],
        "categoria": CategoriaInsumo.FRUTAS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.600"),  # Casca e coroa (60% perda)
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("4.2000"),
        "estoque_atual": Decimal("400.000"),
        "estoque_minimo": Decimal("120.000"),
        "lead_time_dias": 2,
    },

    # Óleos, Azeites e Temperos
    "INS-TEMPERO-AZEITE": {
        "nome": "Azeite de Oliva Extravirgem",
        "aliases": ["azeite", "azeite de oliva", "azeite extravirgem"],
        "categoria": CategoriaInsumo.LATICINIOS_OLEOS,
        "unidade_base": UnidadeBaseInsumo.L,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("38.0000"),
        "estoque_atual": Decimal("85.000"),
        "estoque_minimo": Decimal("30.000"),
        "lead_time_dias": 3,
    },
    "INS-TEMPERO-OLEO-SOJA": {
        "nome": "Óleo Vegetal Refinado de Soja",
        "aliases": ["óleo vegetal", "óleo de soja", "óleo"],
        "categoria": CategoriaInsumo.LATICINIOS_OLEOS,
        "unidade_base": UnidadeBaseInsumo.L,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("6.5000"),
        "estoque_atual": Decimal("240.000"),
        "estoque_minimo": Decimal("80.000"),
        "lead_time_dias": 2,
    },
    "INS-TEMPERO-SAL": {
        "nome": "Sal Refinado Iodado",
        "aliases": ["sal", "sal refinado", "sal marinho"],
        "categoria": CategoriaInsumo.TEMPEROS_CONDIMENTOS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("1.8000"),
        "estoque_atual": Decimal("500.000"),
        "estoque_minimo": Decimal("150.000"),
        "lead_time_dias": 3,
    },
    "INS-BEBIDA-SUCO-BASE": {
        "nome": "Polpa e Concentrados de Frutas / Chás",
        "aliases": ["polpa", "suco", "chá", "infusão", "maracujá", "laranja", "uva", "acerola", "caju", "goiaba"],
        "categoria": CategoriaInsumo.BEBIDAS_BASES,
        "unidade_base": UnidadeBaseInsumo.L,
        "fator_correcao": Decimal("1.000"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("7.5000"),
        "estoque_atual": Decimal("350.000"),
        "estoque_minimo": Decimal("100.000"),
        "lead_time_dias": 2,
    },
    "INS-CONDIMENTO-GERAL": {
        "nome": "Condimentos e Ervas Frescas (Salsa/Cebolinha/Louro/Orégano)",
        "aliases": ["salsinha", "cheiro-verde", "louro", "orégano", "alecrim", "vinagre", "limão", "suco de limão", "açúcar"],
        "categoria": CategoriaInsumo.TEMPEROS_CONDIMENTOS,
        "unidade_base": UnidadeBaseInsumo.KG,
        "fator_correcao": Decimal("1.100"),
        "fator_coccao": Decimal("1.000"),
        "custo_unitario": Decimal("14.0000"),
        "estoque_atual": Decimal("90.000"),
        "estoque_minimo": Decimal("30.000"),
        "lead_time_dias": 2,
    },
}


class Command(BaseCommand):
    help = "Fase 1: Popula Insumos oficiais com fatores TACO/IBGE, converte receitas textuais em Fichas Técnicas estruturadas e gera o Calendário Acadêmico."

    def handle(self, *args, **options):
        if not (settings.DEBUG or getattr(settings, "TESTING", False)):
            raise CommandError("Comando restrito ao ambiente de desenvolvimento/testes.")

        self.stdout.write(self.style.NOTICE(">>> Iniciando Fase 1 da Inteligência Artificial..."))

        with transaction.atomic():
            insumos_db = self._popular_insumos()
            self._converter_fichas_tecnicas(insumos_db)
            self._classificar_componentes_proteicos()
            self._gerar_calendario_academico()

        self.stdout.write(self.style.SUCCESS(">>> FASE 1 CONCLUÍDA COM SUCESSO! Base normalizada e estruturada para IA."))

    def _popular_insumos(self) -> dict:
        self.stdout.write("1. Criando e atualizando catálogo institucional de Insumos...")
        insumos_db = {}
        for sku, dados in CATALOGO_INSUMOS_PADRAO.items():
            insumo, created = Insumo.objects.get_or_create(
                codigo_sku=sku,
                defaults={
                    "nome": dados["nome"],
                    "categoria": dados["categoria"],
                    "unidade_base": dados["unidade_base"],
                    "fator_correcao": dados["fator_correcao"],
                    "fator_coccao": dados["fator_coccao"],
                    "custo_unitario": dados["custo_unitario"],
                    "estoque_atual": dados["estoque_atual"],
                    "estoque_minimo": dados["estoque_minimo"],
                    "lead_time_dias": dados["lead_time_dias"],
                    "ativo": True,
                },
            )
            insumos_db[sku] = insumo
        self.stdout.write(self.style.SUCCESS(f"   -> {len(insumos_db)} Insumos cadastrados com Fator de Correção TACO/IBGE."))
        return insumos_db

    def _encontrar_insumo_adequado(self, texto_item: str, insumos_db: dict) -> Insumo:
        texto_lower = texto_item.lower()
        # Busca exata ou por aliases
        for sku, dados in CATALOGO_INSUMOS_PADRAO.items():
            for alias in dados["aliases"]:
                if alias in texto_lower:
                    return insumos_db[sku]
        # Fallback inteligente por palavras-chave
        if any(w in texto_lower for w in ["arroz"]):
            return insumos_db["INS-GRAO-ARROZ-AGULHINHA"]
        if any(w in texto_lower for w in ["feijão", "feijao"]):
            return insumos_db["INS-GRAO-FEIJAO-CAROCA"]
        if any(w in texto_lower for w in ["frango"]):
            return insumos_db["INS-CARNE-FRANGO-PEITO"]
        if any(w in texto_lower for w in ["carne", "alcatra", "bife", "coxão"]):
            return insumos_db["INS-CARNE-BOVINA-ALCATRA"]
        if any(w in texto_lower for w in ["suíno", "suina", "lombo", "bisteca"]):
            return insumos_db["INS-CARNE-SUINA-BISTECA"]
        if any(w in texto_lower for w in ["peixe", "tilápia", "pescada"]):
            return insumos_db["INS-PESCADO-TILAPIA"]
        if any(w in texto_lower for w in ["tofu", "soja", "lentilha", "grão-de-bico"]):
            return insumos_db["INS-VEGANO-TOFU"]
        if any(w in texto_lower for w in ["batata"]):
            return insumos_db["INS-HORTI-BATATA-INGLESA"]
        if any(w in texto_lower for w in ["alface", "folha", "folhas"]):
            return insumos_db["INS-HORTI-ALFACE"]
        if any(w in texto_lower for w in ["tomate"]):
            return insumos_db["INS-HORTI-TOMATE"]
        if any(w in texto_lower for w in ["cebola"]):
            return insumos_db["INS-HORTI-CEBOLA"]
        if any(w in texto_lower for w in ["alho"]):
            return insumos_db["INS-HORTI-ALHO"]
        if any(w in texto_lower for w in ["azeite"]):
            return insumos_db["INS-TEMPERO-AZEITE"]
        if any(w in texto_lower for w in ["óleo", "oleo"]):
            return insumos_db["INS-TEMPERO-OLEO-SOJA"]
        if any(w in texto_lower for w in ["sal"]):
            return insumos_db["INS-TEMPERO-SAL"]
        if any(w in texto_lower for w in ["suco", "chá", "cha", "polpa"]):
            return insumos_db["INS-BEBIDA-SUCO-BASE"]
        if any(w in texto_lower for w in ["banana", "maçã", "maca", "laranja", "melancia", "melão", "melao", "abacaxi"]):
            return insumos_db["INS-FRUTA-LARANJA"]
        return insumos_db["INS-CONDIMENTO-GERAL"]

    def _converter_fichas_tecnicas(self, insumos_db: dict):
        self.stdout.write("2. Migrando strings livres de ingredientes para Fichas Técnicas relacionais (ComponenteIngrediente)...")
        componentes = ComponenteCardapio.objects.all()
        total_fichas = 0

        # Regex para capturar valor e unidade: ex '60g', '0.5ml', '1 unidade', '1 fatia'
        pattern = re.compile(r"^([\d\.,/]+)\s*([a-zA-Zºª/]+)?\s*(?:de\s+)?(.+)$", re.IGNORECASE)

        for comp in componentes:
            raw_text = comp.ingredientes.strip()
            if not raw_text:
                continue

            itens = [p.strip() for p in raw_text.split(",") if p.strip()]
            for item_str in itens:
                match = pattern.match(item_str)
                qtd_liquida = Decimal("0.0500")  # padrão 50g

                if match:
                    raw_val, raw_unit, raw_name = match.groups()
                    raw_unit = (raw_unit or "").lower().strip()
                    try:
                        val_float = float(raw_val.replace(",", ".").replace("1/2", "0.5"))
                    except ValueError:
                        val_float = 1.0

                    if raw_unit in ["g", "gr", "gramas"]:
                        qtd_liquida = Decimal(str(round(val_float / 1000.0, 4)))  # converte para KG
                    elif raw_unit in ["ml", "mls"]:
                        qtd_liquida = Decimal(str(round(val_float / 1000.0, 4)))  # converte para L
                    elif raw_unit in ["kg", "l"]:
                        qtd_liquida = Decimal(str(round(val_float, 4)))
                    elif "unidade" in raw_unit or "fatia" in raw_unit or "talhada" in raw_unit:
                        qtd_liquida = Decimal("1.0000")
                    else:
                        qtd_liquida = Decimal("0.0500")

                insumo_escolhido = self._encontrar_insumo_adequado(item_str, insumos_db)
                ComponenteIngrediente.objects.update_or_create(
                    componente=comp,
                    insumo=insumo_escolhido,
                    defaults={
                        "quantidade_liquida_porcao": qtd_liquida,
                        "descricao_original": item_str[:200],
                    },
                )
                total_fichas += 1

        self.stdout.write(self.style.SUCCESS(f"   -> {total_fichas} itens de Ficha Técnica (FTP) normalizados com sucesso."))

    def _classificar_componentes_proteicos(self):
        self.stdout.write("3. Classificando taxonomia e métodos de cocção para a IA...")
        atualizados = 0
        for comp in ComponenteCardapio.objects.all():
            nome_low = comp.nome.lower()
            tipo = comp.tipo

            cat_prot = ""
            metodo = ""

            if tipo == TipoComponenteCardapio.PROTEINA:
                if any(w in nome_low for w in ["frango", "sobrecoxa", "asa", "peito"]):
                    cat_prot = "Aves (Frango)"
                elif any(w in nome_low for w in ["bife", "alcatra", "carne", "acém", "moída", "strogonoff", "almôndegas"]):
                    cat_prot = "Bovina"
                elif any(w in nome_low for w in ["suína", "suina", "bisteca", "lombo", "costelinha"]):
                    cat_prot = "Suína"
                elif any(w in nome_low for w in ["peixe", "tilápia", "pescada", "pirão"]):
                    cat_prot = "Pescado"
                elif any(w in nome_low for w in ["ovo", "omelete"]):
                    cat_prot = "Ovos"
                else:
                    cat_prot = "Outras Carnes"
            elif tipo == TipoComponenteCardapio.VEGANO:
                cat_prot = "Proteína Vegetal"
            elif tipo == TipoComponenteCardapio.GUARNICAO:
                cat_prot = "Guarnição"
            elif tipo == TipoComponenteCardapio.ACOMPANHAMENTO:
                cat_prot = "Acompanhamento / Grãos"
            elif tipo == TipoComponenteCardapio.SALADA:
                cat_prot = "Hortaliça / Salada"
            elif tipo == TipoComponenteCardapio.BEBIDA:
                cat_prot = "Bebida"
            elif tipo == TipoComponenteCardapio.FRUTA:
                cat_prot = "Sobremesa / Fruta"

            if any(w in nome_low for w in ["grelhado", "grelhada"]):
                metodo = "Grelhado"
            elif any(w in nome_low for w in ["assado", "assada", "ao forno", "rústica"]):
                metodo = "Assado"
            elif any(w in nome_low for w in ["cozido", "cozida", "ao molho", "ensopado"]):
                metodo = "Cozido"
            elif any(w in nome_low for w in ["empanado", "frito", "frita"]):
                metodo = "Frito / Empanado"
            elif any(w in nome_low for w in ["refogado", "refogada", "salteado"]):
                metodo = "Refogado"
            else:
                metodo = "In Natura / Padrão"

            comp.categoria_proteica = cat_prot
            comp.metodo_cocao = metodo
            comp.save(update_fields=["categoria_proteica", "metodo_cocao"])
            atualizados += 1

        self.stdout.write(self.style.SUCCESS(f"   -> {atualizados} Componentes etiquetados com categoria e método de cocção."))

    def _gerar_calendario_academico(self):
        self.stdout.write("4. Populando o Calendário Acadêmico Analítico (2026 a 2027)...")
        # Gerar calendário de 01/01/2026 até 31/12/2026
        dt_inicio = date(2026, 1, 1)
        dt_fim = date(2026, 12, 31)

        total_dias = (dt_fim - dt_inicio).days + 1
        objs_calendario = []

        # Feriados nacionais 2026
        feriados_2026 = {
            date(2026, 1, 1): "Ano Novo",
            date(2026, 2, 16): "Carnaval (Segunda)",
            date(2026, 2, 17): "Carnaval (Terça)",
            date(2026, 4, 3): "Sexta-feira Santa",
            date(2026, 4, 21): "Tiradentes",
            date(2026, 5, 1): "Dia do Trabalho",
            date(2026, 6, 4): "Corpus Christi",
            date(2026, 9, 7): "Independência do Brasil",
            date(2026, 10, 12): "N. Sra. Aparecida",
            date(2026, 11, 2): "Finados",
            date(2026, 11, 15): "Proclamação da República",
            date(2026, 11, 20): "Dia da Consciência Negra",
            date(2026, 12, 25): "Natal",
        }

        for i in range(total_dias):
            dt = dt_inicio + timedelta(days=i)
            mes = dt.month
            dia_sem = dt.weekday()  # 0=Segunda, 6=Domingo

            is_feriado = dt in feriados_2026
            desc_evento = feriados_2026.get(dt, "")

            # Recesso de verão (Janeiro e início de Fevereiro) e Julho
            is_recesso = (mes == 1) or (mes == 2 and dt.day < 23) or (mes == 7 and dt.day >= 6 and dt.day <= 26) or (mes == 12 and dt.day >= 21)

            # Semestre 1: 23/Fev a 04/Jul
            # Semestre 2: 03/Ago a 18/Dez
            is_semestre_1 = (date(2026, 2, 23) <= dt <= date(2026, 7, 4))
            is_semestre_2 = (date(2026, 8, 3) <= dt <= date(2026, 12, 18))

            is_letivo = (is_semestre_1 or is_semestre_2) and not is_feriado and not is_recesso

            semana_sem = 0
            if is_semestre_1:
                semana_sem = min(18, ((dt - date(2026, 2, 23)).days // 7) + 1)
            elif is_semestre_2:
                semana_sem = min(18, ((dt - date(2026, 8, 3)).days // 7) + 1)

            # Semanas de provas finais: Semana 17 e 18 de cada semestre
            is_provas = semana_sem in [17, 18] and is_letivo
            if is_provas:
                desc_evento = "Semana de Provas Finais"

            # Pontes/emendas de feriado
            is_emenda = False
            if is_feriado and dia_sem == 3:  # Quinta feriado -> Sexta emenda
                pass
            if dia_sem == 4 and (dt - timedelta(days=1)) in feriados_2026:
                is_emenda = True
                desc_evento = "Emenda de Feriado"

            objs_calendario.append(
                CalendarioAcademico(
                    data=dt,
                    is_letivo=is_letivo,
                    semana_semestre=semana_sem,
                    is_semana_provas=is_provas,
                    is_recesso=is_recesso,
                    is_feriado=is_feriado,
                    is_emenda_feriado=is_emenda,
                    descricao_evento=desc_evento,
                )
            )

        CalendarioAcademico.objects.bulk_create(objs_calendario, ignore_conflicts=True)
        self.stdout.write(self.style.SUCCESS(f"   -> {len(objs_calendario)} dias do ano letivo de 2026 parametrizados."))
