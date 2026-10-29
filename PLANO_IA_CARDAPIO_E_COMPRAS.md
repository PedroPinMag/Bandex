# Projeto de Inteligência Artificial: Sugestão de Cardápio e Previsão de Compras para o Restaurante Universitário (Bandex)

---

## 1. Sumário Executivo & Objetivos do Sistema

O presente documento técnico estabelece o plano detalhado de arquitetura, modelagem de dados, algoritmos de Machine Learning e otimização matemática para o módulo de **Inteligência Artificial de Cardápios e Compras do Bandex**.

### 1.1. Objetivos Centrais
1. **Previsão Preditiva de Demanda (Check-ins)**: Estimar com alta acurácia (WAPE < 4%) o volume de comensais que comparecerão a cada turno (Almoço, Jantar e Café), cruzando:
   - Data do ano e sazonalidade climática/mensal;
   - Dia da semana (segunda a domingo);
   - Fase do calendário acadêmico (início de semestre, semanas de provas, feriados prolongados, recessos, greves);
   - Histórico de atratividade e adesão real registrado nas catracas para as mesmas composições de pratos e proteínas no passado.
2. **Sugestão Prescritiva de Cardápio**: Gerar sugestões semanais e mensais de cardápios balanceados, que maximizem a satisfação da comunidade acadêmica respeitando restrições rígidas (limites calóricos, diretrizes nutricionais do PNAE/FNDE para RUs, restrições orçamentárias de custo e regras de rotatividade contra monotonia).
3. **Cálculo Automatizado de Suprimentos (Lista de Compras)**: Traduzir o número previsto de comensais e os pratos selecionados em uma ordem de compra exata de insumos (em kg, litros ou unidades comerciais), aplicando **Fatores de Correção (FC)**, perdas na cocção (**Fator de Cocção - FCoc/IC**), estoque existente em despensa e margens estatísticas de segurança.

---

## 2. Diagnóstico da Base Atual & Gargalos de Otimização

Uma análise técnica aprofundada dos modelos atuais (`core/models.py`) revelou gargalos estruturais que inviabilizariam o treinamento e a inferência eficiente de um modelo de Inteligência Artificial em produção. A seguir, detalham-se os gargalos e as respectivas soluções arquiteturais.

```
+----------------------------------------------------------------------------------------------------+
|                                    GARGALOS IDENTIFICADOS                                         |
+------------------------------------+---------------------------------------------------------------+
| Gargalo Atual                      | Impacto no Pipeline de Inteligência Artificial                |
+------------------------------------+---------------------------------------------------------------+
| 1. Ingredientes como Texto Livre   | Impossibilita queries relacionais SUM(), agregação por        |
|    (TextField não-estruturado)     | fornecedor e cálculo vetorizado de matriz de compras.        |
+------------------------------------+---------------------------------------------------------------+
| 2. Agregação em Raw Catracas       | Full scans em milhões de registros de LogAcessoBandejao       |
|    (Transações individuais)        | para treinar modelos gera latência inaceitável e locks no DB. |
+------------------------------------+---------------------------------------------------------------+
| 3. Ausência de Calendário Acadêmico| A IA confunde queda de público de férias com rejeição ao      |
|    (Apenas datas gregorianas)      | prato; impossível prever semanas de provas ou recessos.       |
+------------------------------------+---------------------------------------------------------------+
| 4. Falta de Identificador Canônico | Pratos com pequenas variações textuais são tratados como      |
|    de Combinação de Cardápio       | chaves distintas, fragmentando o histórico estatístico.       |
+------------------------------------+---------------------------------------------------------------+
```

---

### Gargalo 1: Ingredientes como Texto Não-Estruturado
* **Situação Atual**: O campo `ComponenteCardapio.ingredientes` armazena strings livres (ex: `"60g de arroz cru, 0.5ml de azeite, 0.3g de sal, 1.5g de alho"`).
* **Problema para a IA e Analytics**:
  - Para calcular a lista de compras de 1 semana para 15.000 refeições, o sistema precisaria carregar milhares de strings, executar expressões regulares (`regex`) em Python para cada item e somar manualmente na memória da aplicação.
  - Impossível rodar consultas SQL agregadas como `SELECT insumo_id, SUM(quantidade) GROUP BY insumo_id`.
  - Inconsistência de grafia ("azeite de oliva", "óleo vegetal", "azeite") corrompe o agrupamento de compras.
  - Não há distinção entre **Peso Bruto (PB)** (o que se compra no mercado com casca/osso) e **Peso Líquido (PL)** (o que o aluno consome pronto no prato).
* **Solução Proposta**:
  - Criar a entidade canônica `Insumo` (tabela de itens de almoxarifado/dispensa com custo unitário, unidade padrão de medida e Fator de Correção).
  - Criar a tabela intermediária `ComponenteIngrediente` representando a **Ficha Técnica de Preparação (FTP)**, com chaves estrangeiras, quantidades líquidas e brutas precisas por porção.

---

### Gargalo 2: Dependência de Agregação em Tempo Real sobre `LogAcessoBandejao`
* **Situação Atual**: Os dados de adesão histórica residem exclusivamente em `LogAcessoBandejao`, com uma linha para cada passagem física de catraca. Em uma universidade de médio porte, acumulam-se entre 80.000 e 250.000 registros mensais (mais de 2 a 3 milhões por ano).
* **Problema para a IA e Analytics**:
  - Para calcular o número de pessoas que compareceram a uma combinação de cardápio nas últimas 12 ocorrências, o modelo teria que fazer `JOIN` entre `LogAcessoBandejao`, `CardapioRefeicao`, e 4 tabelas relacionais intermediárias M2M (`acompanhamentos`, `saladas`, `bebidas`, `sobremesas`), agrupando por data e turno.
  - Isso causa *full table scans*, estouro de memória no banco de dados e degrada as catracas em horário de pico operacional.
* **Solução Proposta**:
  - **Tabela de Rollup Diário / Data Mart Analítico (`MetricaConsumoRefeicao`)**: Uma tabela analítica pré-consolidada e indexada por `(data_refeicao, tipo_refeicao)`.
  - Alimentação automática por trigger ou tarefa agendada (Celery/Cron) executada no fechamento de cada turno, gravando: total de acessos, breakdown por categoria de aluno, desperdício em kg, clima do dia, e o hash composicional do cardápio servido.

---

### Gargalo 3: Ausência de Dimensão Temporal Universitária (Calendário Acadêmico)
* **Situação Atual**: As datas são gravadas puramente no calendário gregoriano comum (`DateField`).
* **Problema para a IA e Analytics**:
  - Em um Restaurante Universitário, o comportamento de presença em uma terça-feira de abril (pleno semestre letivo com 2.500 almoços) é drasticamente diferente de uma terça-feira de julho (recesso/férias, com 350 almoços) ou de uma terça-feira de semana de provas finais (3.100 almoços).
  - Sem esses atributos, o modelo de Machine Learning sofre com *omitted-variable bias*, associando erroneamente a queda de consumo ao prato servido (ex: assumindo falsamente que "Frango Xadrez" tem baixa preferência porque coincidiu com um feriado municipal ou semana de paralisação).
* **Solução Proposta**:
  - Criar a tabela `CalendarioAcademico`, que categoriza todas as datas do ano letivo com flags binárias e categóricas:
    * `is_letivo` (se há aulas presenciais na instituição);
    * `semana_do_semestre` (1 a 18);
    * `is_semana_provas` (pico extraordinário de demanda);
    * `is_recesso` / `is_ferias`;
    * `is_emenda_feriado` (sexta ou segunda com ponte);
    * `temperatura_media` e `pluviosidade_mm` (dias chuvosos aumentam a retenção de alunos no campus).

---

### Gargalo 4: Fragmentação Semântica e Falta de Agrupamento Canônico dos Pratos
* **Situação Atual**: Cada `ComponenteCardapio` é uma entidade isolada. "Filé de Frango Grelhado", "Frango com Ervas" e "Peito de Frango Acebolado" são chaves completamente distintas.
* **Problema para a IA e Analytics**:
  - Falta de dados para itens novos (*cold start problem*). Se o nutricionista cadastra uma variação de frango com tempero novo, o histórico daquele ID específico é nulo (0 amostras passadas).
* **Solução Proposta**:
  - Adicionar taxonomia hierárquica em `ComponenteCardapio`:
    * `categoria_proteica` (Bovina, Aves, Suína, Pescado, Ovos, Leguminosa/Soja, Outras);
    * `metodo_cocao` (Grelhado, Assado, Frito, Cozido/Ensopado);
    * `indice_popularidade_base` (nota média histórica agregada por categoria proteica para transferência de aprendizado).

---

## 3. Nova Modelagem de Dados Otimizada (Schemas & Diagrama ER)

### 3.1. Diagrama Entidade-Relacionamento Proposto

```mermaid
erDiagram
    CalendarioAcademico ||--o{ MetricaConsumoRefeicao : "contextualiza"
    CardapioRefeicao ||--o{ MetricaConsumoRefeicao : "gera historico"
    CardapioRefeicao ||--|{ ComponenteCardapio : "composto por"
    ComponenteCardapio ||--|{ ComponenteIngrediente : "possui FTP"
    Insumo ||--|{ ComponenteIngrediente : "insumo utilizado"
    CardapioRefeicao ||--o{ PrevisaoDemandaRefeicao : "recebe predicao"
    PrevisaoDemandaRefeicao ||--|{ ItemOrdemCompra : "detalha compras"
    Insumo ||--|{ ItemOrdemCompra : "precificado em"

    Insumo {
        int id PK
        string codigo_sku
        string nome
        string unidade_base
        decimal fator_correcao
        decimal custo_unitario
        decimal estoque_atual
        decimal estoque_minimo
    }

    ComponenteIngrediente {
        int id PK
        int componente_id FK
        int insumo_id FK
        decimal qtd_liquida_porcao
        decimal qtd_bruta_porcao
        string unidade_medida
    }

    CalendarioAcademico {
        date data PK
        boolean is_letivo
        int semana_semestre
        boolean is_semana_provas
        boolean is_recesso
        boolean is_feriado
        boolean is_emenda_feriado
    }

    MetricaConsumoRefeicao {
        int id PK
        date data_refeicao FK
        string tipo_refeicao
        int cardapio_id FK
        int total_checkins_reais
        decimal total_calorias_reais
        decimal total_desperdicio_kg
        string hash_cardapio
    }

    PrevisaoDemandaRefeicao {
        int id PK
        date data_refeicao
        string tipo_refeicao
        int presencas_previstas_p50
        int presencas_previstas_p85
        decimal nivel_confianca
        string versao_modelo_ml
    }

    ItemOrdemCompra {
        int id PK
        int previsao_id FK
        int insumo_id FK
        decimal quantidade_liquida_total
        decimal quantidade_bruta_total
        decimal quantidade_comprar_final
        decimal custo_estimado_total
    }
```

---

### 3.2. Código Django Models Proposto (`core/models_ai.py`)

Abaixo estão as novas entidades a serem integradas ao ecossistema Django:

```python
from decimal import Decimal
from django.db import models
from django.core.validators import MinValueValidator
from core.constants import TipoRefeicao, TipoComponenteCardapio
from core.models import ComponenteCardapio, CardapioRefeicao


class Insumo(models.Model):
    """
    Representa a matéria-prima adquirida junto aos fornecedores institucionais.
    Contém os coeficientes fundamentais de engenharia de alimentos e estoque.
    """
    codigo_sku = models.CharField(max_length=40, unique=True, db_index=True)
    nome = models.CharField(max_length=150, unique=True, db_index=True)
    categoria = models.CharField(
        max_length=50,
        choices=[
            ("CARNES_AVES", "Carnes e Aves"),
            ("HORTIFRUTI", "Hortifrúti e Verduras"),
            ("GRAOS_CEREAIS", "Grãos, Arroz e Cereais"),
            ("LATICINIOS_OLEOS", "Laticínios e Óleos"),
            ("TEMPEROS_SECOS", "Temperos e Condimentos"),
            ("BEBIDAS_BASES", "Polpas e Bebidas"),
        ],
        db_index=True,
    )
    unidade_base = models.CharField(
        max_length=10,
        choices=[("KG", "Quilograma"), ("L", "Litro"), ("UN", "Unidade")],
        default="KG",
    )
    fator_correcao = models.DecimalField(
        max_digits=5,
        decimal_places=3,
        default=Decimal("1.000"),
        validators=[MinValueValidator(Decimal("1.000"))],
        help_text="FC = Peso Bruto / Peso Líquido. Ex: Batata descascada FC=1.200 (20% de perda em cascas).",
    )
    fator_coccao = models.DecimalField(
        max_digits=5,
        decimal_places=3,
        default=Decimal("1.000"),
        help_text="FCoc = Peso Cozido / Peso Líquido Cru. Carnes encolhem (~0.75), arroz expande (~2.50).",
    )
    custo_unitario = models.DecimalField(
        max_digits=10, decimal_places=4, default=Decimal("0.0000"), help_text="Custo por Unidade Base em R$"
    )
    estoque_atual = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
    estoque_minimo = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
    lead_time_dias = models.PositiveSmallIntegerField(
        default=3, help_text="Prazo médio de entrega do fornecedor em dias úteis."
    )
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Insumo de Almoxarifado"
        verbose_name_plural = "Insumos de Almoxarifado"
        ordering = ["nome"]

    def __str__(self) -> str:
        return f"{self.nome} ({self.codigo_sku}) - {self.estoque_atual} {self.unidade_base}"


class ComponenteIngrediente(models.Model):
    """
    Ficha Técnica de Preparação (FTP): Vincula cada prato (ComponenteCardapio)
    aos seus insumos constituintes com porções unitárias estritas por comensal.
    """
    componente = models.ForeignKey(
        ComponenteCardapio, on_delete=models.CASCADE, related_name="itens_ficha_tecnica"
    )
    insumo = models.ForeignKey(
        Insumo, on_delete=models.PROTECT, related_name="utilizado_em_componentes"
    )
    quantidade_liquida_porcao = models.DecimalField(
        max_digits=8,
        decimal_places=4,
        help_text="Quantidade líquida pronta/limpa consumida por 1 porção (em KG ou L). Ex: 0.0600 kg de arroz cru.",
    )
    quantidade_bruta_porcao = models.DecimalField(
        max_digits=8,
        decimal_places=4,
        help_text="Qtd líquida * FC do insumo. Calculada automaticamente no save().",
    )

    class Meta:
        verbose_name = "Item da Ficha Técnica"
        verbose_name_plural = "Itens da Ficha Técnica"
        constraints = [
            models.UniqueConstraint(fields=["componente", "insumo"], name="unique_componente_insumo_ftp")
        ]

    def save(self, *args, **kwargs):
        self.quantidade_bruta_porcao = round(
            self.quantidade_liquida_porcao * self.insumo.fator_correcao, 4
        )
        super().save(*args, **kwargs)


class CalendarioAcademico(models.Model):
    """
    Dimensão Temporal Universitária: Alimenta o modelo de Machine Learning com
    as variáveis exógenas mais correlacionadas com a presença no Restaurante Universitário.
    """
    data = models.DateField(primary_key=True)
    is_letivo = models.BooleanField(default=True, db_index=True)
    semana_semestre = models.PositiveSmallIntegerField(
        default=1, help_text="Semana do período letivo (1 a 18). Férias = 0."
    )
    is_semana_provas = models.BooleanField(default=False, db_index=True)
    is_recesso = models.BooleanField(default=False)
    is_feriado = models.BooleanField(default=False)
    is_emenda_feriado = models.BooleanField(default=False, help_text="Ponte de feriado (ex: sexta após quinta feriado)")
    descricao_evento = models.CharField(max_length=150, blank=True, default="")

    class Meta:
        verbose_name = "Calendário Acadêmico Analítico"
        verbose_name_plural = "Calendários Acadêmicos Analíticos"
        ordering = ["data"]


class MetricaConsumoRefeicao(models.Model):
    """
    Data Mart / Tabela Analítica de Rollup Diário:
    Armazena o consolidado fechado de cada turno. Elimina a necessidade
    de scanear milhões de linhas em LogAcessoBandejao para inferência da IA.
    """
    data_refeicao = models.DateField(db_index=True)
    tipo_refeicao = models.CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True)
    cardapio = models.ForeignKey(
        CardapioRefeicao, on_delete=models.SET_NULL, null=True, related_name="metricas_fechadas"
    )
    hash_cardapio = models.CharField(
        max_length=64, db_index=True, help_text="SHA-256 da composição ordenada dos pratos do cardápio."
    )
    categoria_proteina_principal = models.CharField(max_length=50, db_index=True)
    total_checkins = models.PositiveIntegerField(help_text="Volume total de acessos confirmados na catraca.")
    total_bolsistas = models.PositiveIntegerField(default=0)
    total_pagantes = models.PositiveIntegerField(default=0)
    desperdicio_total_kg = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0.00"), help_text="Sobras de pratos limpos + panelas em kg"
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Métrica Consolidada de Refeição"
        verbose_name_plural = "Métricas Consolidadas de Refeições"
        constraints = [
            models.UniqueConstraint(fields=["data_refeicao", "tipo_refeicao"], name="unique_metrica_data_turno")
        ]
        indexes = [
            models.Index(fields=["hash_cardapio", "tipo_refeicao"], name="idx_metrica_hash_turno"),
            models.Index(fields=["categoria_proteina_principal", "tipo_refeicao"], name="idx_metrica_prot_turno"),
        ]
```

---

## 4. Arquitetura da Inteligência Artificial

A solução de IA é decomposta em **três módulos sequenciais**:

```
+---------------------------------------------------------------------------------------------------------+
|                                    PIPELINE ANALÍTICO E PRESCRITIVO                                     |
+------------------------------+------------------------------+-------------------------------------------+
| Módulo 1: Predição Demanda   | Módulo 2: Otimizador Menu    | Módulo 3: Motor de Compras e Suprimentos  |
| (Check-in Forecasting)       | (Constrained Prescriptive)   | (Procurement & Bill of Materials)         |
+------------------------------+------------------------------+-------------------------------------------+
| Entradas:                    | Entradas:                    | Entradas:                                 |
| - Dia da semana / Mês        | - Frequência de histórico    | - N comensais previstos (P85)             |
| - Calendário acadêmico       | - Histórico de aceitação     | - Fichas Técnicas (FTP)                   |
| - Prato / Proteína candidata | - Restrições nutricionais    | - Fator Correção (FC) dos Insumos         |
| - Check-in histórico similar | - Orçamento máx por refeição | - Estoque disponível em dispensa          |
|                              |                              |                                           |
| Saída:                       | Saída:                       | Saída:                                    |
| Volume de comensais esperado | Grade de cardápio semanal    | Ordem de Compra por Insumo (KG/L/Un)      |
| P50 (Médio) e P85 (Margem)   | otimizada e sem monotonia    | com Custo Financeiro Estimado             |
+------------------------------+------------------------------+-------------------------------------------+
```

---

### 4.1. Módulo 1: Previsão de Demanda de Check-ins (Forecasting Engine)

#### Algoritmo Recomendado
- **LightGBM / XGBoost Regressor com Regressão Quantílica (`quantile loss`)**:
  - Em serviços de alimentação pública, o custo do desabastecimento (comida faltar para estudantes) é muito maior do que o custo de uma pequena sobra reaproveitável.
  - Portanto, a IA treina dois modelos paralelos:
    1. **Previsão $P_{50}$ (Mediana)**: Estima o consumo mais provável para fins de preparo operacional na cozinha.
    2. **Previsão $P_{85}$ (Percentil 85)**: Estima um teto de segurança estatístico para dimensionamento da compra de perecíveis.

#### Engenharia de Atributos (Feature Matrix $X$)
Para cada refeição a prever, o vetor de features $X_i$ é estruturado com:
1. **Features Temporais e Calendário**:
   - `dia_semana_encoded`: One-hot ou seno/cosseno de segunda a domingo;
   - `mes_encoded`: 1 a 12;
   - `dia_do_mes`: 1 a 31;
   - `semana_semestre`: 1 a 18 (vindo de `CalendarioAcademico`);
   - `is_semana_provas`: binário $\{0, 1\}$;
   - `is_letivo`: binário $\{0, 1\}$;
   - `is_emenda_feriado`: binário $\{0, 1\}$.
2. **Features do Cardápio Avaliado**:
   - `categoria_proteina`: Categórica (Carne Bovina, Frango, Suíno, Peixe, Ovos);
   - `proteina_principal_id`: Identificador do prato;
   - `guarnicao_id`: Identificador da guarnição;
   - `calorias_planejadas`: Total calórico previsto.
3. **Features Históricas Cruzadas (Cross-Referenced Historical Lags)**:
   - `media_historica_mesmo_cardapio_ultimos_6m`: Média de check-ins reais registrados em `MetricaConsumoRefeicao` quando este mesmo prato foi servido no mesmo turno;
   - `media_mesmo_dia_semana_ultimas_4sem`: Média móvel dos últimos 4 turnos idênticos (ex: média das últimas 4 terças-feiras de almoço);
   - `checkin_mesma_data_ano_anterior`: Presença no mesmo dia correspondente do ano anterior (sazonalidade anual).

#### Formulação do Modelo em Python

```python
import lightgbm as lgb
import numpy as np
import pandas as pd


class DemandForecaster:
    """
    Motor de Previsão de Presença no Bandejão com base no histórico
    de pratos, dia da semana e calendário universitário.
    """
    def __init__(self):
        # Modelo P50 para operação da cozinha
        self.model_p50 = lgb.LGBMRegressor(
            objective="quantile",
            alpha=0.50,
            n_estimators=300,
            learning_rate=0.03,
            max_depth=6,
            num_leaves=31,
            random_state=42,
        )
        # Modelo P85 para teto seguro de compras de insumos
        self.model_p85 = lgb.LGBMRegressor(
            objective="quantile",
            alpha=0.85,
            n_estimators=300,
            learning_rate=0.03,
            max_depth=6,
            num_leaves=31,
            random_state=42,
        )

    def fit(self, X_train: pd.DataFrame, y_train: pd.Series):
        categorical_features = ["dia_semana", "tipo_refeicao", "categoria_proteica"]
        self.model_p50.fit(X_train, y_train, categorical_feature=categorical_features)
        self.model_p85.fit(X_train, y_train, categorical_feature=categorical_features)

    def predict(self, X_eval: pd.DataFrame) -> dict:
        pred_p50 = np.round(self.model_p50.predict(X_eval)).astype(int)
        pred_p85 = np.round(self.model_p85.predict(X_eval)).astype(int)
        return {
            "comensais_previstos_p50": pred_p50[0],
            "comensais_previstos_p85": pred_p85[0],
        }
```

---

### 4.2. Módulo 2: Otimizador e Sugestão de Cardápio (Prescriptive Engine)

Para evitar que a IA apenas sugira pratos hiperpopulares repetitivamente (ex: Strogonoff de Carne todos os dias), a seleção é formulada como um **Problema de Programação Linear Inteira Mista (MILP)** resolvido com **Google OR-Tools** ou **PuLP**.

#### Restrições do Sistema
1. **Unicidade por Categoria**:
   - Exatamente 1 proteína principal por refeição: $\sum_{p \in \text{Proteínas}} x_{p, d} = 1$.
   - Exatamente 1 opção vegana: $\sum_{v \in \text{Veganos}} x_{v, d} = 1$.
   - Exatamente 1 guarnição: $\sum_{g \in \text{Guarnições}} x_{g, d} = 1$.
   - Entre 2 e 3 acompanhamentos: $2 \le \sum_{a \in \text{Acomp}} x_{a, d} \le 3$.
   - Entre 2 e 3 saladas: $2 \le \sum_{s \in \text{Saladas}} x_{s, d} \le 3$.
2. **Restrições de Monotonia (Cooldown)**:
   - Uma mesma proteína animal não pode ser repetida em um intervalo inferior a 4 dias úteis:
     $$\sum_{t=0}^{3} x_{p, d-t} \le 1, \quad \forall p \in \text{Proteínas}$$
   - Não permitir dois dias consecutivos com o mesmo método de cocção (ex: dois dias seguidos de fritura).
3. **Diretrizes Nutricionais do PNAE/FNDE para Almoço Universitário**:
   - Total calórico diário deve estar situado estritamente entre 1.000 kcal e 1.400 kcal:
     $$1.000 \le \text{Calorias}(d) \le 1.400$$
4. **Restrição Orçamentária**:
   - Custo total per capita por refeição não pode exceder o teto contratual do restaurante (ex: máximo R$ 8,50 por estudante).

#### Função Objetivo
$$\max Z = \sum_{d=1}^{7} \left( w_1 \cdot \text{AceitabilidadeHistórica}(Cardapio_d) - w_2 \cdot \text{CustoTotal}(Cardapio_d) - w_3 \cdot \text{PenalidadeMonotonia} \right)$$

---

### 4.3. Módulo 3: Motor de Cálculo de Compras e Suprimentos (Procurement & Bill of Materials)

Uma vez que o número previsto de comensais $N$ ($P_{85}$) e o cardápio estão definidos, o cálculo de compras converte porções individuais de pratos em pedidos industriais de fornecedores.

#### Fórmulas de Engenharia de Alimentos Aplicadas

$$\text{Fator de Correção (FC)} = \frac{\text{Peso Bruto (PB)}}{\text{Peso Líquido (PL)}}$$

$$\text{Peso Bruto por Porção (PBP)} = \text{Peso Líquido por Porção (PLP)} \times \text{FC}$$

$$\text{Demanda Bruta Total do Insumo } i = \sum_{c \in \text{Componentes}} \left( N_{\text{previsto}} \times \text{PBP}_{i, c} \right)$$

$$\text{Ordem de Compra Final } i = \max\left( 0, \;\; \left( \text{Demanda Bruta}_i \times (1 + \text{MargemSegurança}) \right) + \text{EstoqueMínimo}_i - \text{EstoqueAtual}_i \right)$$

Onde:
- $\text{MargemSegurança}$: Fator percentual de tolerância operacional contra imprevistos ou quebras (geralmente entre 3% e 5%, configurável no sistema);
- $\text{EstoqueAtual}_i$: Quantidade física já armazenada no almoxarifado/câmara fria;
- $\text{EstoqueMínimo}_i$: Nível crítico de segurança para não interromper os dias seguintes.

---

## 5. Exemplo Prático de Ponta a Ponta (End-to-End Walkthrough)

### 5.1. Cenário
- **Data da Refeição**: 03/11/2026 (Terça-feira).
- **Turno**: Almoço.
- **Contexto Acadêmico**: Semana 11 do 2º semestre letivo, período normal de aulas, sem feriados próximos.
- **Cardápio Sugerido pela IA**:
  - Proteína Principal: *Strogonoff de Frango* (Código COMP-042)
  - Opção Vegana: *Strogonoff de Grão de Bico e Cogumelos* (Código COMP-088)
  - Guarnição: *Batata Palha Artesanal* (Código COMP-015)
  - Acompanhamentos: *Arroz Branco*, *Arroz Integral*, *Feijão Carioca*
  - Saladas: *Alface Americana*, *Tomate em Fatias*
  - Sobremesa: *Laranja Pera*

---

### 5.2. Previsão da Demanda pela IA (Módulo 1)
1. O modelo consulta a tabela `MetricaConsumoRefeicao` para terças-feiras de almoço servindo Strogonoff de Frango no mesmo período acadêmico.
2. Identifica as últimas 3 ocorrências:
   - Terça-feira (Semana 10, semestre anterior): 2.180 check-ins;
   - Terça-feira (Semana 12, ano anterior): 2.210 check-ins;
   - Quinta-feira (Semana 9, semestre atual): 2.150 check-ins.
3. O modelo processa as variáveis exógenas e emite:
   - **$P_{50}$ (Previsão Operacional de Cozinha)**: **2.185 estudantes**;
   - **$P_{85}$ (Previsão Segura para Compras)**: **2.270 estudantes**.

---

### 5.3. Explosão de Ficha Técnica e Cálculo da Ordem de Compra (Módulo 3)

Tomando como exemplo o insumo **Peito de Frango Desossado (INS-101)** para o prato *Strogonoff de Frango*:
- **Público Estimado que consome Proteína Animal**: 88% do total = $2.270 \times 0.88 = 1.998 \text{ estudantes}$ (12% optam pela opção vegana de grão de bico com base no histórico).
- **Peso Líquido por Porção (PLP)**: 120 g ($0,120 \text{ kg}$).
- **Fator de Correção do Frango (FC)**: 1,080 (aparas de gordura e perda no corte).
- **Peso Bruto por Porção (PBP)**: $0,120 \times 1,080 = 0,1296 \text{ kg}$.
- **Demanda Bruta Total**: $1.998 \times 0,1296 \text{ kg} = 258,94 \text{ kg}$.
- **Margem de Segurança (4%)**: $258,94 \times 1,04 = 269,30 \text{ kg}$.
- **Estoque Atual na Câmara Fría**: $45,00 \text{ kg}$.
- **Estoque Mínimo de Segurança**: $30,00 \text{ kg}$.
- **Cálculo da Ordem de Compra**:
  $$\text{Qtd a Comprar} = 269,30 + 30,00 - 45,00 = \mathbf{254,30 \text{ kg}}$$
- Se a embalagem comercial do fornecedor for caixa de 20 kg:
  $$\text{Caixas Comerciais} = \lceil 254,30 / 20 \rceil = \mathbf{13 \text{ caixas}} \; (260 \text{ kg})$$

---

## 6. Roteiro Passo a Passo de Implementação (Roadmap)

```mermaid
timeline
    title Cronograma de Implementação da IA de Cardápios & Compras
    Fase 1 : Normalização da Base de Dados : Migrações Django : Seed de Insumos e Fichas Técnicas
    Fase 2 : Construção do Data Mart : Migração de Logs Históricos : Agendamento do Rollup Noturno
    Fase 3 : Treinamento do Modelo ML : Validação Cruzada Walk-Forward : Integração do Algoritmo LightGBM
    Fase 4 : Motor Prescritivo MILP : Formulação das Restrições OR-Tools : Otimizador de Monotonia
    Fase 5 : Painel Web do Administrador : Visualizador da Lista de Compras : Exportação em PDF/Excel
```

---

### Fase 1: Normalização da Base de Dados e Fichas Técnicas
- [x] Criar app Django `compras_ia` ou acoplar a `core`.
- [x] Implementar os modelos `Insumo`, `ComponenteIngrediente` e `CalendarioAcademico`.
- [x] Executar script de migração para converter as strings textuais atuais do campo `ComponenteCardapio.ingredientes` em registros relacionais estruturados em `ComponenteIngrediente`.
- [x] Cadastrar valores de referência de Fator de Correção (FC) e Fator de Cocção (FCoc) para todos os insumos básicos da tabela TACO/IBGE.

### Fase 2: Data Mart Analítico & Rollup de Catracas
- [x] Criar a tabela `MetricaConsumoRefeicao`.
- [x] Implementar script de backfill retroativo: ler a tabela `LogAcessoBandejao` desde a criação do sistema e consolidar os turnos históricos passados na nova tabela analítica.
- [x] Configurar job diário assíncrono (ou sinal Django `post_save` ao fechar o turno) para atualizar as métricas consolidadas instantaneamente.

### Fase 3: Treinamento e Validação do Modelo de Previsão
- [x] Criar pipeline de treino com scikit-learn e LightGBM utilizando divisão temporal (*Time-Series Split / Walk-Forward Validation*) para evitar *data leakage*.
- [x] Avaliar métricas de erro: WAPE (*Weighted Absolute Percentage Error*), MAE e MAPE.
- [x] Salvar artefato do modelo serializado (`.joblib` ou `.onnx`) com versionamento estruturado.

### Fase 4: Otimizador de Cardápio com Google OR-Tools / HiGHS MILP
- [x] Implementar o serviço `MenuOptimizationSolver` que recebe o horizonte de planejamento (7 ou 30 dias) e aplica o solver MILP.
- [x] Criar tela no painel administrativo onde o nutricionista clica em **"Sugerir Cardápio com IA"**, podendo revisar, editar ou aprovar a grade sugerida.

### Fase 5: Módulo de Compras & Gestão de Suprimentos
- [ ] Desenvolver visualizador de lista de compras semanal/mensal agrupado por fornecedor/categoria de insumo.
- [ ] Permitir inserção rápida de conferência do estoque físico antes da geração do pedido final.
- [ ] Exportação automática da ordem de compras em PDF e planilha Excel padronizada para envio aos fornecedores licitados.

---

## 7. MLOps, Governança e Manutenção Contínua

### 7.1. Retreino e Prevenção de Data Drift
- **Frequência de Retreino**: O modelo de previsão de demanda deve ser retreinado automaticamente no primeiro domingo de cada mês, incorporando as semanas recém-concluídas.
- **Detecção de Concept Drift**: Se o WAPE dos últimos 14 dias ultrapassar 7%, um alerta administrativo é emitido recomendando inspeção visual (ex: alteração no preço da passagem de ônibus da cidade, mudança de horário de aulas ou início de obras no campus).

### 7.2. Fallback Determinístico de Segurança (Fail-Safe)
Caso o serviço de Machine Learning esteja indisponível por qualquer falha de infraestrutura:
- O sistema reverte imediatamente para uma **heurística determinística**:
  $$\text{Demanda Prevista} = \text{Média Móvel dos Últimos 3 Turnos Idênticos} \times \text{Fator Letivo}$$
- O restaurante jamais fica paralisado por indisponibilidade do modelo estatístico.

---
*Documento elaborado para a equipe de Engenharia de Software e Nutrição do Restaurante Universitário Bandex.*
