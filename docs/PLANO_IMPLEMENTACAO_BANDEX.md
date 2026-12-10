# PLANO DE IMPLEMENTAÇÃO DE ENGENHARIA E ARQUITETURA DE SOFTWARE: SISTEMA BANDEX

> **Identificador do Projeto:** `BANDEX-CORE-SPEC-v1.0`  
> **Ambiente Alvo:** Django 6.1+ (Python 3.12+) | Arquitetura Modular Monolítica Orientada a Serviços com Tempo Real (SSE/BroadcastChannel)  
> **Objetivo do Documento:** Especificação técnica exaustiva, determinística e auto-contida para geração automatizada ou manual de código-fonte (Zero-Ambiguity Prompt Specification para LLMs/Engenheiros).

---

## SUMÁRIO

1. [Visão Geral da Arquitetura e Stack Tecnológica](#1-visão-geral-da-arquitetura-e-stack-tecnológica)
2. [Estrutura de Diretórios e Módulos do Projeto](#2-estrutura-de-diretórios-e-módulos-do-projeto)
3. [Modelagem de Dados Completa (ORM, Índices e Constraints)](#3-modelagem-de-dados-completa-orm-índices-e-constraints)
4. [Máquina de Estados e Motor de Regras de Negócio da Catraca](#4-máquina-de-estados-e-motor-de-regras-de-negócio-da-catraca)
5. [Módulo 1: Entrada no Bandejão (Dual-Screen: Operador + Monitor do Estudante)](#5-módulo-1-entrada-no-bandejão-dual-screen-operador--monitor-do-estudante)
6. [Módulo 2: Central de Créditos e Manutenção do Perfil](#6-módulo-2-central-de-créditos-e-manutenção-do-perfil)
7. [Módulo 3: Administração, Tempo Real, Cardápios e Auditoria Analítica](#7-módulo-3-administração-tempo-real-cardápios-e-auditoria-analítica)
8. [Especificação de Rotas, Endpoints e Contratos JSON](#8-especificação-de-rotas-endpoints-e-contratos-json)
9. [Segurança, Controle de Acesso (RBAC) e Concorrência](#9-segurança-controle-de-acesso-rbac-e-concorrência)
10. [Plano de Execução Passo a Passo e Suite de Testes Automatizados](#10-plano-de-execução-passo-a-passo-e-suite-de-testes-automatizados)

---

## 1. VISÃO GERAL DA ARQUITETURA E STACK TECNOLÓGICA

O **Bandex** é um sistema crítico de controle de acesso físico/lógico, bilhetagem eletrônica estudantil, gestão nutricional e auditoria em tempo real para Restaurantes Universitários (Bandejão).

### 1.1. Stack Tecnológica Definida
* **Backend Framework:** Django 6.1.2+ (já inicializado na raiz do repositório em `bandex/`).
* **Banco de Dados:**
  * Desenvolvimento/Homologação Local: **SQLite 3** configurado com `PRAGMA journal_mode=WAL;` (Write-Ahead Logging) e `PRAGMA synchronous=NORMAL;` e `ATOMIC_REQUESTS = True` para suportar leituras simultâneas e bloqueio transacional seguro sem *database locked*.
  * Produção: **PostgreSQL 16+** com `select_for_update(nowait=False)` em transações financeiras e de catraca.
* **Comunicação Dual-Screen (Módulo 1 - Ponto de Entrada):**
  * **Camada Primária (Zero Latência Local):** API nativa do navegador `BroadcastChannel('bandex_gate_<ponto_id>')`. Como a Tela 1 (Operador) e a Tela 2 (Monitor do Estudante) rodam no mesmo computador com duas saídas de vídeo (janelas separadas do mesmo navegador), o `BroadcastChannel` garante sincronização em `< 2ms` mesmo se houver oscilação de rede.
  * **Camada Secundária (Fallback / Multi-Dispositivo):** Server-Sent Events (SSE) ou Polling Rápido (`/api/v1/portaria/stream/<ponto_id>/`) caso o monitor do estudante esteja em um Raspberry Pi / Thin Client separado na catraca.
* **Comunicação em Tempo Real na Administração (Módulo 3):**
  * **HTMX 2.0 + Server-Sent Events (SSE) / Polling Inteligente** para atualização ao vivo de contadores, gráficos (Chart.js) e feed de entradas da catraca sem necessidade de infraestrutura complexa de Redis/Celery para o MVP, mantendo compatibilidade total com ASGI/WSGI.
* **Frontend & UI:**
  * **TailwindCSS (via CDN local/estático ou CLI)** + **Alpine.js** (para reatividade imediata na captura de Webcam, leitura de QR Code/Leitor Óptico USB HID e modais) + **Chart.js** (para gráficos analíticos).
  * Design minimalista, alto contraste, acessibilidade visual de longa distância (para o monitor da catraca) e operação 100% *keyboard-first* no terminal do operador.

### 1.2. Diagrama de Arquitetura do Sistema

```mermaid
flowchart TB
    subgraph Kiosk["Ponto de Entrada N (Computador Dual-Screen)"]
        Scanner["Leitor QR Code (USB HID / Câmera)"] --> TelaOp["Tela 1: Operador\n(/portaria/operador/<ponto_id>/)"]
        TelaOp -- "BroadcastChannel API (<2ms)" --> TelaEst["Tela 2: Monitor do Estudante\n(/portaria/visor/<ponto_id>/)"]
    end

    subgraph Central["Central de Créditos (Guichê)"]
        Webcam["Webcam HTML5 Canvas"] --> TelaCred["Terminal de Cadastro e Recarga\n(/central/)"]
    end

    subgraph AdminPanel["Administração e BI"]
        TelaAdmin["Dashboard Real-Time, Cardápios e Logs\n(/administracao/)"]
    end

    TelaOp -- "POST /api/v1/portaria/validar/" --> GateEngine["GateAccessService\n(Transação Atômica ACID)"]
    TelaCred -- "CRUD Estudante + Recarga (Doc ID)" --> CreditService["Credit & Profile Service"]
    TelaAdmin -- "Controle de Turno + Cardápio + BI" --> AdminService["Menu, Shift & Analytics Service"]

    GateEngine --> DB[("Banco de Dados Relacional\n(Estudantes, Transações, Logs, Cardápios)")]
    CreditService --> DB
    AdminService --> DB
    DB -. "Eventos em Tempo Real" .-> TelaAdmin
    DB -. "Fallback SSE" .-> TelaEst
```

---

## 2. ESTRUTURA DE DIRETÓRIOS E MÓDULOS DO PROJETO

O projeto Django `bandex` deve ser organizado com uma aplicação central coesa chamada `core` (ou subdividida logicamente em pacotes de domínio dentro de `core/`) para evitar dependências circulares entre modelos fortemente acoplados (`Estudante`, `Cardapio`, `LogAcessoBandejao`, `TransacaoFinanceira`).

```text
Bandex/
├── manage.py
├── requirements.txt
├── bandex/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── core/
│   ├── __init__.py
│   ├── admin.py                  # Registro no Django Admin nativo para auditoria de banco
│   ├── apps.py
│   ├── constants.py              # Preços (1.45, 0.70), Enums de Status, Códigos de Negativa
│   ├── models.py                 # Todos os modelos ORM detalhados na Seção 3
│   ├── validators.py             # Validador estrito de matrícula (1-11 dígitos ASCII)
│   ├── forms.py                  # Formulários de Cadastro, Recarga, Cardápio e Filtros de Log
│   ├── urls.py                   # Rotas de Views e Endpoints de API JSON
│   ├── permissions.py            # Decorators e Mixins para Operador, Caixa e Administrador
│   ├── services/
│   │   ├── __init__.py
│   │   ├── gate_service.py       # Motor de regras de entrada, trocas de refeição e débito
│   │   ├── credit_service.py     # Motor de recarga com Documento e extrato financeiro
│   │   ├── menu_service.py       # Cálculo energético de cardápio e histórico de itens
│   │   └── analytics_service.py  # Agregações em tempo real e exportação de logs gigantes
│   ├── views/
│   │   ├── __init__.py
│   │   ├── auth_views.py         # Login/Logout e seleção de módulo
│   │   ├── gate_views.py         # Views do Módulo 1 (Operador, Monitor do Aluno, API Validação)
│   │   ├── central_views.py      # Views do Módulo 2 (Cadastro Webcam, Edição, Recarga)
│   │   └── admin_views.py        # Views do Módulo 3 (Dashboard Live, Turnos, Cardápio, Dossiê Aluno, Log Gigante)
│   ├── management/
│   │   └── commands/
│   │       └── seed_bandex.py    # Comando para popular dados de teste, pontos de entrada e cardápios
│   └── tests/
│       ├── __init__.py
│       ├── test_matricula.py     # Testes de preservação de zeros à esquerda ("1" != "00000000001")
│       ├── test_gate_rules.py    # Testes exaustivos de trocas (2 almoços, 2 jantas, bolsistas, saldo)
│       ├── test_credits.py       # Testes de recarga e obrigatoriedade de código de documento
│       └── test_menu_kcal.py     # Testes de cálculo calórico com média (proteína + vegano)/2 e snapshot
├── static/
│   ├── css/
│   │   └── bandex.css            # Estilos utilitários e animações de feedback da catraca
│   ├── js/
│   │   ├── gate_operator.js      # Leitura QR, atalhos de teclado e envio BroadcastChannel
│   │   ├── gate_monitor.js       # Receptor BroadcastChannel + SSE e máquina visual da catraca
│   │   ├── webcam_capture.js     # Captura de vídeo WebRTC, corte 3x4/1x1 e conversão Base64
│   │   └── admin_realtime.js     # Atualização de gráficos e tabela de monitoramento ao vivo
│   └── sounds/
│       ├── beep_success.mp3      # Áudio sintetizado (ou Web Audio API) para entrada liberada
│       └── beep_error.mp3        # Áudio grave para acesso bloqueado
├── media/
│   └── estudantes/
│       └── fotos/                # Armazenamento das fotos capturadas via webcam
└── templates/
    ├── base.html
    ├── auth/
    │   └── login.html
    ├── portaria/
    │   ├── seletor_ponto.html
    │   ├── operador.html         # Tela 1: Operador da Catraca
    │   └── monitor_estudante.html# Tela 2: Segunda tela virada para o estudante
    ├── central/
    │   ├── index.html            # Hub de busca rápida por matrícula, recarga e perfil
    │   ├── form_estudante.html   # Cadastro/Edição com Webcam integrada
    │   └── recibo_recarga.html   # Modal/Comprovante da transação com código de documento
    └── administracao/
        ├── dashboard_live.html   # Painel em tempo real + Controle de abertura/fechamento de refeições
        ├── cardapios_list.html   # Gestão de cardápios e banco histórico de componentes
        ├── cardapio_form.html    # Montador de cardápio com cálculo de Kcal ao vivo
        ├── analise_alunos.html   # Busca e dossiê individual aluno a aluno
        ├── dossie_aluno.html     # Histórico detalhado de entradas, trocas e calorias do aluno
        └── super_log.html        # Log Gigante de Auditoria e Análise de Dados com exportação CSV
```

---

## 3. MODELAGEM DE DADOS COMPLETA (ORM, ÍNDICES E CONSTRAINTS)

Abaixo está a definição exata de todos os modelos que devem residir em `core/models.py` e `core/constants.py`.

### 3.1. Constantes e Enumerações (`core/constants.py`)

```python
from decimal import Decimal
from django.db import models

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
```

### 3.2. Regra Crítica da Matrícula (`1` != `00000000001`)

A matrícula **JAMAIS** deve ser armazenada como tipo numérico (`IntegerField` ou `BigIntegerField`) e **JAMAIS** deve sofrer `.lstrip('0')` ou `int(matricula)`.
* **Tipo no Banco de Dados:** `CharField(max_length=11, unique=True, db_index=True)`.
* **Validação Estrita (`core/validators.py`):**
  ```python
  import re
  from django.core.exceptions import ValidationError

  REGEX_MATRICULA = re.compile(r"^[0-9]{1,11}$")

  def validar_matricula_estrita(valor: str) -> None:
      if not isinstance(valor, str):
          raise ValidationError("A matrícula deve ser uma string exata.")
      if not REGEX_MATRICULA.match(valor):
          raise ValidationError(
              "A matrícula deve conter exclusivamente de 1 a 11 dígitos numéricos ASCII (0-9), preservando zeros à esquerda."
          )
  ```
* Portanto, `"1"`, `"01"`, `"001"` e `"00000000001"` são **4 registros completamente distintos** no banco de dados e no QR Code.

### 3.3. Diagrama Entidade-Relacionamento (ERD)

```mermaid
erDiagram
    Estudante ||--o{ TransacaoFinanceira : "possui recargas/débitos"
    Estudante ||--o{ LogAcessoBandejao : "gera tentativas/entradas"
    PontoDeEntrada ||--o{ LogAcessoBandejao : "registra em"
    CardapioRefeicao ||--o{ ItemCardapioRefeicao : "composto por"
    ComponenteCardapio ||--o{ ItemCardapioRefeicao : "referenciado em"
    CardapioRefeicao ||--o{ LogAcessoBandejao : "consumido quando liberado"

    Estudante {
        bigint id PK
        varchar(11) matricula UK "1 a 11 dígitos exatos ('1' != '00000000001')"
        varchar(200) nome_completo
        varchar(40) pronome
        varchar(255) foto
        varchar(20) categoria "GERAL | BOLSISTA | ALOJADO"
        varchar(20) status_elegibilidade "ATIVO | TRANCADO | FORMADO | ..."
        varchar(255) motivo_inelegibilidade
        decimal(10_2) saldo
        boolean permite_dois_almocos_por_janta
        boolean permite_duas_jantas_por_almoco
    }

    TransacaoFinanceira {
        bigint id PK
        bigint estudante_id FK
        varchar(20) tipo "RECARGA | DEBITO_REFEICAO | ESTORNO"
        decimal(10_2) valor
        decimal(10_2) saldo_anterior
        decimal(10_2) saldo_posterior
        varchar(120) codigo_documento "Obrigatório em RECARGA"
        bigint operador_id FK
        datetime criado_em
    }

    ConfiguracaoOperacional {
        int id PK "Singleton (id=1)"
        boolean cafe_aberto
        boolean almoco_aberto
        boolean jantar_aberto
        boolean bloqueio_emergencia_global
        varchar(20) turno_ativo_atual "NONE | CAFE | ALMOCO | JANTAR"
    }

    ComponenteCardapio {
        bigint id PK
        varchar(120) nome UK
        varchar(30) tipo "PROTEINA | VEGANO | GUARNICAO | ACOMPANHAMENTO | SALADA | BEBIDA | FRUTA"
        decimal(7_2) valor_energetico_kcal
        boolean ativo
    }

    CardapioRefeicao {
        bigint id PK
        date data_refeicao
        varchar(20) tipo_refeicao "CAFE | ALMOCO | JANTAR"
        decimal(8_2) calorias_totais_calculadas
        json snapshot_estruturado
    }

    LogAcessoBandejao {
        bigint id PK
        datetime data_hora
        date data_referencia
        varchar(11) matricula_lida
        bigint estudante_id FK "Nullable se matrícula não existir"
        bigint ponto_entrada_id FK
        varchar(20) tipo_refeicao "CAFE | ALMOCO | JANTAR | FECHADO"
        boolean acesso_liberado
        varchar(60) codigo_decisao
        varchar(255) mensagem_decisao
        int numero_entrada_no_turno "0 se negado, 1 ou 2 se liberado"
        boolean foi_refeicao_troca
        varchar(30) tipo_troca "NENHUMA | DOIS_ALMOCOS_POR_JANTA | DUAS_JANTAS_POR_ALMOCO"
        decimal(10_2) valor_debitado
        decimal(10_2) saldo_antes
        decimal(10_2) saldo_depois
        bigint cardapio_id FK "Nullable se negado ou sem cardápio"
        decimal(8_2) calorias_contabilizadas "0 se negado"
        json snapshot_cardapio_consumido "Null se negado"
    }
```

### 3.4. Especificação dos Modelos Django (`core/models.py`)

#### 3.4.1. `Estudante`
* `id`: `BigAutoField(primary_key=True)`
* `matricula`: `CharField(max_length=11, unique=True, db_index=True, validators=[validar_matricula_estrita])`
* `nome_completo`: `CharField(max_length=200, db_index=True)`
* `pronome`: `CharField(max_length=40, help_text="Ex: Ele/Dele, Ela/Dela, Elu/Delu")`
* `foto`: `ImageField(upload_to='estudantes/fotos/', null=True, blank=True)`
* `categoria`: `CharField(max_length=20, choices=CategoriaEstudante.choices, default=CategoriaEstudante.GERAL, db_index=True)`
* `status_elegibilidade`: `CharField(max_length=20, choices=StatusElegibilidade.choices, default=StatusElegibilidade.ATIVO, db_index=True)`
* `motivo_inelegibilidade`: `CharField(max_length=255, blank=True, default="", help_text="Detalhamento caso trancou, formou ou perdeu benefício")`
* `saldo`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`
* `permite_dois_almocos_por_janta`: `BooleanField(default=False)`
* `permite_duas_jantas_por_almoco`: `BooleanField(default=False)`
* `criado_em`: `DateTimeField(auto_now_add=True)`
* `atualizado_em`: `DateTimeField(auto_now=True)`

**Regras Embutidas no `save()` e Propriedades de `Estudante`:**
1. **Regra de Bolsistas e Alojados:**
   * Se `self.categoria in (CategoriaEstudante.BOLSISTA, CategoriaEstudante.ALOJADO)`:
     * O método `save()` força automaticamente `self.permite_dois_almocos_por_janta = True` e `self.permite_duas_jantas_por_almoco = True` (conforme requisito: *"sempre tem a autorização de poder levar dois almoços em troca da janta do mesmo dia ou duas jantas em troca do almoço do dia seguinte"*).
2. **Propriedade `is_isento`:** Retorna `True` se `categoria in ('BOLSISTA', 'ALOJADO')`, senão `False`.
3. **Propriedade `is_elegivel`:** Retorna `True` somente se `status_elegibilidade == StatusElegibilidade.ATIVO`.

#### 3.4.2. `TransacaoFinanceira`
* `id`: `BigAutoField(primary_key=True)`
* `estudante`: `ForeignKey(Estudante, on_delete=models.PROTECT, related_name='transacoes')`
* `tipo`: `CharField(max_length=20, choices=[('RECARGA', 'Recarga de Créditos'), ('DEBITO_REFEICAO', 'Débito de Refeição'), ('AJUSTE_ESTORNO', 'Ajuste / Estorno')])`
* `valor`: `DecimalField(max_digits=10, decimal_places=2)`
* `saldo_anterior`: `DecimalField(max_digits=10, decimal_places=2)`
* `saldo_posterior`: `DecimalField(max_digits=10, decimal_places=2)`
* `codigo_documento`: `CharField(max_length=120, db_index=True, blank=True, help_text="Código do documento/comprovante inserido pelo funcionário na recarga")`
* `operador`: `ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)`
* `log_acesso_origem`: `OneToOneField('LogAcessoBandejao', on_delete=models.SET_NULL, null=True, blank=True, related_name='transacao_financeira')`
* `criado_em`: `DateTimeField(auto_now_add=True, db_index=True)`

#### 3.4.3. `PontoDeEntrada`
Representa cada catraca/computador de entrada do bandejão.
* `id`: `BigAutoField(primary_key=True)`
* `codigo`: `SlugField(max_length=30, unique=True, help_text="Ex: catraca-01, portaria-norte")`
* `nome`: `CharField(max_length=100, help_text="Ex: Catraca 01 - Entrada Principal")`
* `ativo`: `BooleanField(default=True)`
* `ultimo_evento_id`: `BigIntegerField(default=0)`
* `ultimo_evento_payload`: `JSONField(default=dict, blank=True)`
* `ultimo_evento_em`: `DateTimeField(null=True, blank=True)`

#### 3.4.4. `ConfiguracaoOperacional` (Singleton de Controle de Turnos)
Controlado em tempo real pelo Módulo 3 (Administração).
* `id`: `PositiveSmallIntegerField(primary_key=True, default=1)`
* `cafe_aberto`: `BooleanField(default=False)`
* `almoco_aberto`: `BooleanField(default=False)`
* `jantar_aberto`: `BooleanField(default=False)`
* `bloqueio_emergencia`: `BooleanField(default=False, help_text="Se True, bloqueia imediatamente todas as catracas independente dos turnos")`
* `atualizado_em`: `DateTimeField(auto_now=True)`
* `atualizado_por`: `ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)`

**Regra de Negócio do Turno Ativo:**
* Apenas **uma** refeição pode estar aberta por vez na operação da catraca (ou nenhuma, quando fechado). Quando o administrador aciona "Abrir Almoço", o serviço fecha automaticamente Café e Jantar (ou permite alternância explícita com trava para evitar ambiguidade de tarifação R$ 0,70 vs R$ 1,45).
* Método `get_refeicao_ativa() -> Optional[str]`:
  * Se `bloqueio_emergencia` for `True`: retorna `None`.
  * Se `cafe_aberto`: retorna `TipoRefeicao.CAFE`.
  * Se `almoco_aberto`: retorna `TipoRefeicao.ALMOCO`.
  * Se `jantar_aberto`: retorna `TipoRefeicao.JANTAR`.
  * Caso contrário: retorna `None`.

#### 3.4.5. `ComponenteCardapio` (Histórico de Componentes para Reutilização)
Banco histórico de itens culinários com seus valores energéticos para facilitar a montagem de cardápios futuros.
* `id`: `BigAutoField(primary_key=True)`
* `nome`: `CharField(max_length=120)`
* `tipo`: `CharField(max_length=30, choices=TipoComponenteCardapio.choices, db_index=True)`
* `valor_energetico_kcal`: `DecimalField(max_digits=7, decimal_places=2, help_text="Calorias (kcal) por porção padrão servida")`
* `vezes_utilizado`: `PositiveIntegerField(default=0)`
* `ultima_utilizacao`: `DateField(null=True, blank=True)`
* `ativo`: `BooleanField(default=True)`
* Constraint: `UniqueConstraint(fields=['nome', 'tipo'], name='unique_componente_por_tipo')`

#### 3.4.6. `CardapioRefeicao` e `ItemCardapioRefeicao`
Representa o cardápio de uma data e refeição específica.
* `data_refeicao`: `DateField(db_index=True)`
* `tipo_refeicao`: `CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True)`
* `proteina_principal`: `ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_proteina', limit_choices_to={'tipo': 'PROTEINA'})`
* `opcao_vegana`: `ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_vegano', limit_choices_to={'tipo': 'VEGANO'})`
* `guarnicao`: `ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_guarnicao', limit_choices_to={'tipo': 'GUARNICAO'})`
* `bebida`: `ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_bebida', limit_choices_to={'tipo': 'BEBIDA'})`
* `fruta`: `ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_fruta', limit_choices_to={'tipo': 'FRUTA'})`
* `acompanhamentos`: `ManyToManyField(ComponenteCardapio, related_name='cardapios_acompanhamentos', blank=True)` (Suporta $N$ acompanhamentos)
* `saladas`: `ManyToManyField(ComponenteCardapio, related_name='cardapios_saladas', blank=True)` (Suporta $N$ saladas)
* `calorias_totais`: `DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))`
* `criado_em`: `DateTimeField(auto_now_add=True)`
* Constraint: `UniqueConstraint(fields=['data_refeicao', 'tipo_refeicao'], name='unique_cardapio_data_turno')`

**Fórmula Exata de Cálculo Energético do Cardápio:**
Como o cardápio possui simultaneamente a opção de Proteína Principal e a Opção Vegana, mas o estudante consome apenas uma delas e o sistema não discrimina qual das duas foi escolhida no prato, o valor energético total da refeição ($E_{\text{total}}$) é calculado obrigatoriamente por:

$$E_{\text{total}} = \frac{E_{\text{proteína}} + E_{\text{vegano}}}{2} + E_{\text{guarnição}} + \sum_{i=1}^{n_{\text{acomp}}} E_{\text{acomp}, i} + \sum_{j=1}^{n_{\text{salada}}} E_{\text{salada}, j} + E_{\text{bebida}} + E_{\text{fruta}}$$

#### 3.4.7. `LogAcessoBandejao` (O "Log Gigante" Imutável de Auditoria e Consumo)
Registra **absolutamente todas as leituras de QR Code** (tanto entradas liberadas quanto tentativas negadas).
* `id`: `BigAutoField(primary_key=True)`
* `data_hora`: `DateTimeField(default=timezone.now, db_index=True)`
* `data_referencia`: `DateField(db_index=True, help_text="Data local da operação para agregação diária rápida")`
* `matricula_lida`: `CharField(max_length=30, db_index=True, help_text="String exata lida pelo scanner")`
* `estudante`: `ForeignKey(Estudante, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_acesso')`
* `nome_estudante_snapshot`: `CharField(max_length=200, blank=True, default="")`
* `categoria_estudante_snapshot`: `CharField(max_length=20, blank=True, default="")`
* `ponto_entrada`: `ForeignKey(PontoDeEntrada, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs')`
* `operador`: `ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)`
* `tipo_refeicao`: `CharField(max_length=20, db_index=True, help_text="CAFE, ALMOCO, JANTAR ou FECHADO")`
* `acesso_liberado`: `BooleanField(db_index=True)`
* `codigo_decisao`: `CharField(max_length=60, choices=MotivoDecisaoAcesso.choices, db_index=True)`
* `mensagem_decisao`: `CharField(max_length=255)`
* `numero_entrada_no_turno`: `PositiveSmallIntegerField(default=0, help_text="1 para refeição normal, 2 para refeição extra de troca, 0 se negado")`
* `foi_refeicao_troca`: `BooleanField(default=False, db_index=True, help_text="True se esta entrada consumiu uma troca (2º almoço ou 2º jantar)")`
* `tipo_troca`: `CharField(max_length=40, default='NENHUMA', choices=[('NENHUMA', 'Nenhuma'), ('DOIS_ALMOCOS_SEM_JANTA_HOJE', '2º Almoço (Bloqueia Jantar de Hoje)'), ('DUAS_JANTAS_SEM_ALMOCO_AMANHA', '2º Jantar (Bloqueia Almoço de Amanhã)')])`
* `valor_debitado`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`
* `saldo_anterior_snapshot`: `DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)`
* `saldo_posterior_snapshot`: `DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)`
* `cardapio`: `ForeignKey(CardapioRefeicao, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_consumo')`
* `calorias_consumidas`: `DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'), help_text="Zero se acesso_liberado=False ou se não havia cardápio cadastrado")`
* `cardapio_snapshot`: `JSONField(null=True, blank=True, help_text="Snapshot completo dos itens e kcal comidos SOMENTE se acesso_liberado=True e cardápio existir")`

**Índices Compostos de Alta Performance (`Meta.indexes`):**
```python
indexes = [
    models.Index(fields=["estudante", "data_referencia", "tipo_refeicao", "acesso_liberado"], name="idx_log_est_data_ref_lib"),
    models.Index(fields=["data_referencia", "tipo_refeicao", "acesso_liberado"], name="idx_log_data_turno_lib"),
    models.Index(fields=["-data_hora"], name="idx_log_data_hora_desc"),
]
```

---

## 4. MÁQUINA DE ESTADOS E MOTOR DE REGRAS DE NEGÓCIO DA CATRACA

Esta seção especifica o algoritmo determinístico que deve ser implementado em `core/services/gate_service.py` dentro de uma transação atômica (`@transaction.atomic`).

### 4.1. Regras Fundamentais de Contabilização, Trocas e Tarifação

1. **Contabilização por Passagem Efetiva:**
   * Ter permissão para levar 2 almoços ou 2 jantares **não** debita nem contabiliza 2 refeições na primeira passagem.
   * Se o estudante passar na catraca **1 vez** no almoço, é contabilizada **1 entrada** (1º almoço), 1 débito (R$ 1,45 para pagante) e 1 consumo de cardápio. Ele **continua podendo jantar normalmente** naquele dia.
   * Somente se ele passar na catraca uma **2ª vez** no mesmo turno de almoço é que a 2ª entrada é registrada como `foi_refeicao_troca = True` (`DOIS_ALMOCOS_SEM_JANTA_HOJE`), realizando o 2º débito (R$ 1,45 para pagante), somando novamente o cardápio da segunda refeição retirada e **bloqueando automaticamente o seu Jantar no mesmo dia ($D$)**.
   * Analogamente, no Jantar: se passar **1 vez**, contabiliza **1 entrada** (1º jantar). Se passar uma **2ª vez** no jantar (tendo permissão), registra a 2ª entrada como `foi_refeicao_troca = True` (`DUAS_JANTAS_SEM_ALMOCO_AMANHA`), realiza o 2º débito e **bloqueia automaticamente o seu Almoço no dia seguinte ($D + 1$)**.

2. **Regra de Tarifação e Isenção:**
   * **Estudante `GERAL`:**
     * Café da Manhã: **R$ 0,70** por entrada liberada.
     * Almoço: **R$ 1,45** por entrada liberada (se pegar 2 almoços pasando 2 vezes, paga R$ 1,45 na primeira passagem e R$ 1,45 na segunda passagem).
     * Jantar: **R$ 1,45** por entrada liberada (se pegar 2 jantares passando 2 vezes, paga R$ 1,45 na primeira passagem e R$ 1,45 na segunda passagem).
   * **Estudante `BOLSISTA` ou `ALOJADO`:**
     * Valor debitado: **R$ 0,00** (não precisa ter saldo em conta).
     * Limites de acesso: **Exatamente os mesmos limites físicos** (1 Café, 1 Almoço e 1 Jantar, com permissão nativa sempre ativa para trocar o jantar de hoje pelo 2º almoço de hoje, ou trocar o almoço de amanhã pelo 2º jantar de hoje).

3. **Regra de Vinculação de Cardápio e Calorias:**
   * **Não é obrigatório** existir um `CardapioRefeicao` cadastrado para a data/turno para que a catraca funcione e libere a entrada.
   * **Se `acesso_liberado == True` E existir `CardapioRefeicao` para $(D, \text{turno})$:**
     * O registro em `LogAcessoBandejao` grava `cardapio = cardapio_atual`, `calorias_consumidas = cardapio_atual.calorias_totais` e `cardapio_snapshot = cardapio_atual.gerar_snapshot_json()`.
   * **Se `acesso_liberado == False` (estudante barrado por qualquer motivo):**
     * O sistema **obrigatoriamente** grava o `LogAcessoBandejao` com `acesso_liberado = False`, `cardapio = None`, `calorias_consumidas = Decimal('0.00')` e `cardapio_snapshot = None` (cumprindo estritamente: *"se não entrou no bandejão só guarde que não entrou e não some o cardápio da refeição no perfil do usuário"*).

### 4.2. Fluxograma Completo de Decisão da Catraca

```mermaid
flowchart TD
    Start(["Leitura do QR Code (matrícula)"]) --> CheckTurno{"Existe turno aberto\ne sem bloqueio global?"}
    CheckTurno -- "Não" --> DenyClosed["NEGAR: NEGADO_REFEICAO_FECHADA\nGravar Log (sem cardápio/kcal)"]

    CheckTurno -- "Sim (CAFE | ALMOCO | JANTAR)" --> ValidateRegex{"Matrícula obedece\n^[0-9]{1,11}$ exato?"}
    ValidateRegex -- "Não" --> DenyFormat["NEGAR: NEGADO_MATRICULA_FORMATO_INVALIDO\nGravar Log (sem cardápio/kcal)"]

    ValidateRegex -- "Sim" --> LookupStudent{"Busca exata Estudante\nselect_for_update()"}
    LookupStudent -- "Não encontrado" --> DenyNotFound["NEGAR: NEGADO_MATRICULA_NAO_ENCONTRADA\nGravar Log (sem cardápio/kcal)"]

    LookupStudent -- "Encontrado" --> CheckElegivel{"status_elegibilidade\n== ATIVO?"}
    CheckElegivel -- "Não" --> DenyInelegivel["NEGAR: NEGADO_INELEGIVEL\nGravar Log (sem cardápio/kcal)"]

    CheckElegivel -- "Sim" --> BranchShift{"Qual é o turno ativo?"}

    %% Ramo CAFE
    BranchShift -- "CAFE" --> CountCafe["Contar entradas liberadas\nem (Hoje, CAFE)"]
    CountCafe --> CheckCafeCount{"Contagem == 0?"}
    CheckCafeCount -- "Não (>= 1)" --> DenyCafeLimit["NEGAR: NEGADO_LIMITE_CAFE_ATINGIDO"]
    CheckCafeCount -- "Sim (0)" --> CheckBalance["Verificar Saldo / Isenção"]

    %% Ramo ALMOCO
    BranchShift -- "ALMOCO" --> CheckYesterdayDinner["Contar entradas liberadas\nem (Ontem, JANTAR)"]
    CheckYesterdayDinner --> HadDoubleDinnerYesterday{"Entradas Ontem JANTAR >= 2?"}
    HadDoubleDinnerYesterday -- "Sim" --> DenyBlockedByYesterday["NEGAR: NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM"]
    HadDoubleDinnerYesterday -- "Não" --> CountLunchToday["Contar entradas liberadas\nem (Hoje, ALMOCO)"]
    CountLunchToday --> CheckLunchCount{"Quantos almoços hoje?"}
    CheckLunchCount -- "0" --> CheckBalance
    CheckLunchCount -- "1" --> CheckPermLunch{"permite_dois_almocos_por_janta\n(ou Bolsista/Alojado)?"}
    CheckPermLunch -- "Não" --> DenyLunchNoSwap["NEGAR: NEGADO_LIMITE_ALMOCO_SEM_PERMISSAO_TROCA"]
    CheckPermLunch -- "Sim" --> MarkSwapLunch["Marcar como 2ª Entrada\n(Troca pelo Jantar de Hoje)"] --> CheckBalance
    CheckLunchCount -- ">= 2" --> DenyLunchMax["NEGAR: NEGADO_LIMITE_ALMOCO_MAXIMO_ATINGIDO"]

    %% Ramo JANTAR
    BranchShift -- "JANTAR" --> CountLunchForDinner["Contar entradas liberadas\nem (Hoje, ALMOCO)"]
    CountLunchForDinner --> HadDoubleLunchToday{"Entradas Hoje ALMOCO >= 2?"}
    HadDoubleLunchToday -- "Sim" --> DenyDinnerBlockedByLunch["NEGAR: NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE"]
    HadDoubleLunchToday -- "Não" --> CountDinnerToday["Contar entradas liberadas\nem (Hoje, JANTAR)"]
    CountDinnerToday --> CheckDinnerCount{"Quantos jantares hoje?"}
    CheckDinnerCount -- "0" --> CheckBalance
    CheckDinnerCount -- "1" --> CheckPermDinner{"permite_duas_jantas_por_almoco\n(ou Bolsista/Alojado)?"}
    CheckPermDinner -- "Não" --> DenyDinnerNoSwap["NEGAR: NEGADO_LIMITE_JANTA_SEM_PERMISSAO_TROCA"]
    CheckPermDinner -- "Sim" --> MarkSwapDinner["Marcar como 2ª Entrada\n(Troca pelo Almoço de Amanhã)"] --> CheckBalance
    CheckDinnerCount -- ">= 2" --> DenyDinnerMax["NEGAR: NEGADO_LIMITE_JANTA_MAXIMO_ATINGIDO"]

    %% Verificação de Saldo e Efetivação
    CheckBalance --> IsExempt{"Categoria é\nBOLSISTA ou ALOJADO?"}
    IsExempt -- "Sim (Custo R$ 0,00)" --> ApproveAccess["LIBERAR ACESSO\nVincular Cardápio/Kcal se existir\nGravar LogAcessoBandejao"]
    IsExempt -- "Não (GERAL)" --> HasFunds{"estudante.saldo >=\npreço do turno?"}
    HasFunds -- "Não" --> DenyBalance["NEGAR: NEGADO_SALDO_INSUFICIENTE\nGravar Log (sem cardápio/kcal)"]
    HasFunds -- "Sim" --> DebitStudent["Debitar R$ 0,70 ou R$ 1,45\nCriar TransacaoFinanceira\nLIBERAR ACESSO + Gravar Cardápio/Kcal"]
```

### 4.3. Implementação de Referência do `GateAccessService` (`core/services/gate_service.py`)

```python
from datetime import timedelta
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from core.constants import (
    PRECO_CAFE, PRECO_ALMOCO, PRECO_JANTAR,
    TipoRefeicao, StatusElegibilidade, MotivoDecisaoAcesso
)
from core.models import (
    Estudante, PontoDeEntrada, ConfiguracaoOperacional,
    CardapioRefeicao, LogAcessoBandejao, TransacaoFinanceira
)
from core.validators import REGEX_MATRICULA

class GateAccessService:
    @staticmethod
    def obter_preco_refeicao(tipo_refeicao: str) -> Decimal:
        if tipo_refeicao == TipoRefeicao.CAFE:
            return PRECO_CAFE
        return PRECO_ALMOCO if tipo_refeicao == TipoRefeicao.ALMOCO else PRECO_JANTAR

    @classmethod
    @transaction.atomic
    def processar_leitura_catraca(cls, matricula_raw: str, ponto_entrada_id: int, operador=None) -> dict:
        agora = timezone.localtime(timezone.now())
        hoje = agora.date()
        ontem = hoje - timedelta(days=1)

        ponto = PontoDeEntrada.objects.select_for_update().get(pk=ponto_entrada_id)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        refeicao_ativa = config.get_refeicao_ativa()

        # 1. Verifica se há refeição aberta
        if not refeicao_ativa:
            return cls._registrar_resultado(
                ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                matricula_lida=str(matricula_raw or ""), estudante=None,
                tipo_refeicao="FECHADO", liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_REFEICAO_FECHADA,
                mensagem="O Bandejão está fechado ou bloqueado pela administração neste momento."
            )

        # 2. Valida formato estrito da matrícula (1 a 11 dígitos ASCII, preservando zeros à esquerda)
        if not isinstance(matricula_raw, str) or not REGEX_MATRICULA.match(matricula_raw):
            return cls._registrar_resultado(
                ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                matricula_lida=str(matricula_raw or "")[:30], estudante=None,
                tipo_refeicao=refeicao_ativa, liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_MATRICULA_FORMATO_INVALIDO,
                mensagem="QR Code inválido: a matrícula deve ter de 1 a 11 dígitos numéricos exatos."
            )

        # 3. Busca exata do estudante com lock de linha (previne duplo clique simultâneo em 2 catracas)
        estudante = Estudante.objects.select_for_update().filter(matricula=matricula_raw).first()
        if not estudante:
            return cls._registrar_resultado(
                ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                matricula_lida=matricula_raw, estudante=None,
                tipo_refeicao=refeicao_ativa, liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_MATRICULA_NAO_ENCONTRADA,
                mensagem=f"Matrícula '{matricula_raw}' não cadastrada no sistema."
            )

        # 4. Verifica elegibilidade cadastral (Ativo vs Trancado/Formado/Suspenso)
        if not estudante.is_elegivel:
            detalhe = f" ({estudante.motivo_inelegibilidade})" if estudante.motivo_inelegibilidade else ""
            return cls._registrar_resultado(
                ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                matricula_lida=matricula_raw, estudante=estudante,
                tipo_refeicao=refeicao_ativa, liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_INELEGIVEL,
                mensagem=f"Acesso Bloqueado: {estudante.get_status_elegibilidade_display()}{detalhe}."
            )

        # 5. Regras de limite e troca por turno
        numero_entrada_turno = 1
        foi_troca = False
        tipo_troca = "NENHUMA"
        codigo_sucesso = MotivoDecisaoAcesso.LIBERADO_REGULAR
        msg_sucesso = f"Acesso Liberado — Bom {TipoRefeicao(refeicao_ativa).label}!"

        if refeicao_ativa == TipoRefeicao.CAFE:
            qtd_cafe_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante, data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.CAFE, acesso_liberado=True
            ).count()
            if qtd_cafe_hoje >= 1:
                return cls._registrar_resultado(
                    ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                    matricula_lida=matricula_raw, estudante=estudante,
                    tipo_refeicao=refeicao_ativa, liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_CAFE_ATINGIDO,
                    mensagem="Estudante já utilizou o direito ao Café da Manhã hoje."
                )

        elif refeicao_ativa == TipoRefeicao.ALMOCO:
            # Verifica se pegou 2 jantares ontem (bloqueia o almoço de hoje)
            qtd_janta_ontem = LogAcessoBandejao.objects.filter(
                estudante=estudante, data_referencia=ontem,
                tipo_refeicao=TipoRefeicao.JANTAR, acesso_liberado=True
            ).count()
            if qtd_janta_ontem >= 2:
                return cls._registrar_resultado(
                    ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                    matricula_lida=matricula_raw, estudante=estudante,
                    tipo_refeicao=refeicao_ativa, liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM,
                    mensagem="Almoço bloqueado hoje: estudante retirou 2 jantares ontem em troca deste almoço."
                )

            qtd_almoco_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante, data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.ALMOCO, acesso_liberado=True
            ).count()

            if qtd_almoco_hoje == 1:
                pode_trocar_almoco = estudante.is_isento or estudante.permite_dois_almocos_por_janta
                if not pode_trocar_almoco:
                    return cls._registrar_resultado(
                        ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                        matricula_lida=matricula_raw, estudante=estudante,
                        tipo_refeicao=refeicao_ativa, liberado=False,
                        codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_SEM_PERMISSAO_TROCA,
                        mensagem="Estudante já almoçou hoje e não possui autorização para retirar 2 almoços."
                    )
                numero_entrada_turno = 2
                foi_troca = True
                tipo_troca = "DOIS_ALMOCOS_SEM_JANTA_HOJE"
                codigo_sucesso = MotivoDecisaoAcesso.LIBERADO_TROCA_2_ALMOCOS
                msg_sucesso = "2º Almoço Liberado (Troca ativada: sem direito ao Jantar de hoje)."
            elif qtd_almoco_hoje >= 2:
                return cls._registrar_resultado(
                    ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                    matricula_lida=matricula_raw, estudante=estudante,
                    tipo_refeicao=refeicao_ativa, liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_MAXIMO_ATINGIDO,
                    mensagem="Limite máximo atingido: estudante já retirou 2 almoços hoje."
                )

        elif refeicao_ativa == TipoRefeicao.JANTAR:
            # Verifica se pegou 2 almoços hoje (bloqueia o jantar de hoje)
            qtd_almoco_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante, data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.ALMOCO, acesso_liberado=True
            ).count()
            if qtd_almoco_hoje >= 2:
                return cls._registrar_resultado(
                    ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                    matricula_lida=matricula_raw, estudante=estudante,
                    tipo_refeicao=refeicao_ativa, liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE,
                    mensagem="Jantar bloqueado hoje: estudante retirou 2 almoços hoje em troca deste jantar."
                )

            qtd_janta_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante, data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.JANTAR, acesso_liberado=True
            ).count()

            if qtd_janta_hoje == 1:
                pode_trocar_janta = estudante.is_isento or estudante.permite_duas_jantas_por_almoco
                if not pode_trocar_janta:
                    return cls._registrar_resultado(
                        ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                        matricula_lida=matricula_raw, estudante=estudante,
                        tipo_refeicao=refeicao_ativa, liberado=False,
                        codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_JANTA_SEM_PERMISSAO_TROCA,
                        mensagem="Estudante já jantou hoje e não possui autorização para retirar 2 jantares."
                    )
                numero_entrada_turno = 2
                foi_troca = True
                tipo_troca = "DUAS_JANTAS_SEM_ALMOCO_AMANHA"
                codigo_sucesso = MotivoDecisaoAcesso.LIBERADO_TROCA_2_JANTARES
                msg_sucesso = "2º Jantar Liberado (Troca ativada: sem direito ao Almoço de amanhã)."
            elif qtd_janta_hoje >= 2:
                return cls._registrar_resultado(
                    ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                    matricula_lida=matricula_raw, estudante=estudante,
                    tipo_refeicao=refeicao_ativa, liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_JANTA_MAXIMO_ATINGIDO,
                    mensagem="Limite máximo atingido: estudante já retirou 2 jantares hoje."
                )

        # 6. Verificação financeira e cobrança
        preco_turno = cls.obter_preco_refeicao(refeicao_ativa)
        valor_a_debitar = Decimal("0.00") if estudante.is_isento else preco_turno

        if not estudante.is_isento and estudante.saldo < valor_a_debitar:
            return cls._registrar_resultado(
                ponto=ponto, operador=operador, agora=agora, hoje=hoje,
                matricula_lida=matricula_raw, estudante=estudante,
                tipo_refeicao=refeicao_ativa, liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE,
                mensagem=f"Saldo Insuficiente: possui R$ {estudante.saldo:.2f}, necessário R$ {valor_a_debitar:.2f}."
            )

        # 7. Efetiva débito se pagante
        saldo_antes = estudante.saldo
        if valor_a_debitar > Decimal("0.00"):
            estudante.saldo = saldo_antes - valor_a_debitar
            estudante.save(update_fields=["saldo", "atualizado_em"])
        saldo_depois = estudante.saldo

        # 8. Busca Cardápio Opcional do Turno (SOMENTE para acesso liberado)
        cardapio = CardapioRefeicao.objects.filter(
            data_refeicao=hoje, tipo_refeicao=refeicao_ativa
        ).first()

        return cls._registrar_resultado(
            ponto=ponto, operador=operador, agora=agora, hoje=hoje,
            matricula_lida=matricula_raw, estudante=estudante,
            tipo_refeicao=refeicao_ativa, liberado=True,
            codigo=codigo_sucesso, mensagem=msg_sucesso,
            numero_entrada_turno=numero_entrada_turno,
            foi_troca=foi_troca, tipo_troca=tipo_troca,
            valor_debitado=valor_a_debitar,
            saldo_antes=saldo_antes, saldo_depois=saldo_depois,
            cardapio=cardapio
        )
```

---

## 5. MÓDULO 1: ENTRADA NO BANDEJÃO (DUAL-SCREEN: OPERADOR + MONITOR DO ESTUDANTE)

### 5.1. Arquitetura Dual-Screen de Múltiplos Pontos de Entrada
Cada ponto físico de entrada (ex: `Catraca 1`, `Catraca 2`, `Catraca 3`) possui um registro em `PontoDeEntrada`.
No computador do funcionário naquele ponto:
1. O operador abre a **Tela 1 (Operador)** em `/portaria/operador/<codigo_ponto>/` no monitor principal.
2. Na Tela 1, há um botão **"Abrir Segunda Tela (Monitor do Estudante)"**, que executa `window.open('/portaria/visor/<codigo_ponto>/', 'MonitorEstudante_<codigo_ponto>', 'popup,width=1280,height=720')`. O funcionário arrasta essa janela para o 2º monitor virado para a fila da catraca e pressiona `F11` (Tela Cheia).
3. Ambas as janelas se inscrevem no canal `const channel = new BroadcastChannel('bandex_ponto_<codigo_ponto>');` **e** a Tela 2 também escuta o endpoint de fallback `/api/v1/portaria/ultimo-evento/<codigo_ponto>/` a cada 800ms caso os monitores estejam em sessões isoladas.

### 5.2. Especificação da Interface da Tela 1 — Operador (`/portaria/operador/<codigo_ponto>/`)
Interface minimalista, escura (`bg-slate-950 text-white`), focada em operação contínua sem uso de mouse:
* **Barra Superior:**
  * Indicador do Ponto de Entrada (ex: `CATRACA 01`).
  * Indicador em Tempo Real do Turno Ativo (`CAFÉ DA MANHÃ - R$ 0,70`, `ALMOÇO - R$ 1,45`, `JANTAR - R$ 1,45` ou `FECHADO / BLOQUEADO` em vermelho).
  * Status de Conexão com a 2ª Tela (`Monitor do Estudante: CONECTADO` via ping/pong no `BroadcastChannel`).
* **Campo de Leitura Principal (Sempre em Foco):**
  * Um `<input id="qr-input" type="text" maxlength="11" inputmode="numeric" autofocus autocomplete="off">`.
  * Leitores de QR Code USB funcionam como teclado HID (digitam os dígitos da matrícula rapidamente e enviam `Enter`).
  * Um listener global `document.addEventListener('keydown', ...)` garante que mesmo se o operador clicar fora do input, qualquer dígito `0-9` foca automaticamente o `#qr-input`.
  * Botão opcional para alternar leitura via Webcam local (usando biblioteca `Html5Qrcode` caso o leitor físico falhe).
* **Painel de Resultado Instantâneo do Operador:**
  * Foto grande do estudante (`240x240px`), Nome Completo, Pronome entre parênteses, Matrícula exata em fonte monoespaçada (`font-mono text-2xl`), Categoria (`GERAL`, `BOLSISTA`, `ALOJADO`) e Status da Matrícula (`ATIVO` ou motivo de bloqueio).
  * Badge Gigante: **`LIBERAR CATRACA`** (Verde Esmeralda `#10B981`) ou **`ACESSO IMPEDIDO`** (Vermelho Carmesim `#EF4444`).
  * Detalhes Financeiros e de Refeição: Saldo Anterior, Valor Debitado (`R$ 1,45` / `R$ 0,70` / `ISENTO`), Saldo Atual, e se esta entrada é `1ª Refeição do Turno` ou `2ª Refeição (Troca Ativada)`.
* **Lista Lateral Compacta:** Últimas 8 leituras daquela catraca específica com horário (`HH:MM:SS`), matrícula e ícone de sucesso/erro.

### 5.3. Especificação da Interface da Tela 2 — Monitor do Estudante (`/portaria/visor/<codigo_ponto>/`)
Interface **ultra-minimalista**, zero botões, zero menus de navegação, fontes gigantes para leitura a 2 metros de distância antes da catraca:
* **Estado 1: Aguardando Leitura (Idle State)**
  * Fundo neutro escuro (`#0F172A`).
  * Turno atual em destaque no topo (ex: `ALMOÇO ABERTO`) e resumo conciso do cardápio do dia se cadastrado (`Calorias da refeição: 845 kcal`).
  * Mensagem central pulsante suave: **"APROXIME O QR CODE DO SEU CARTÃO"**.
* **Estado 2: Acesso Liberado (Duração: 4,5 segundos antes de voltar ao Idle ou até o próximo QR Code)**
  * Fundo **Verde Vibrante (`#059669`)** em tela inteira.
  * Emissão sonora de *Beep* agudo de confirmação (Web Audio API: `880Hz` por `180ms`).
  * Foto do estudante, Nome Completo e Pronome.
  * Título gigante (`text-6xl font-black`): **`ACESSO LIBERADO`**.
  * Subtítulo claro:
    * Se 1ª entrada: `"1ª Entrada no Almoço registrada"`
    * Se 2ª entrada (troca): `"2º ALMOÇO LIBERADO (TROCA PELO JANTAR DE HOJE)"` ou `"2º JANTAR LIBERADO (TROCA PELO ALMOÇO DE AMANHÃ)"`.
  * Rodapé com Saldo Atualizado (ex: `Debitado: R$ 1,45 | Saldo Restante: R$ 12,80` ou `Categoria: Bolsista / Alojado (Isento)`).
* **Estado 3: Acesso Impedido (Duração: 5,0 segundos antes de voltar ao Idle ou até o próximo QR Code)**
  * Fundo **Vermelho Intenso (`#DC2626`)** em tela inteira.
  * Emissão sonora de *Beep* duplo grave de bloqueio (Web Audio API: `220Hz` duas vezes).
  * Foto do estudante (se encontrado), Nome e Matrícula lida.
  * Título gigante (`text-6xl font-black`): **`ACESSO BLOQUEADO`**.
  * Caixa de destaque com o **Motivo Exato**:
    * Ex: `"SALDO INSUFICIENTE (Saldo atual: R$ 0,50 — Necessário: R$ 1,45)"`
    * Ex: `"MATRÍCULA TRANCADA / NÃO ELEGÍVEL AO BENEFÍCIO"`
    * Ex: `"VOCÊ JÁ RETIROU 2 JANTARES ONTEM (ALMOÇO DE HOJE BLOQUEADO)"`
    * Ex: `"VOCÊ JÁ ALMOÇOU HOJE (SEM AUTORIZAÇÃO PARA 2 ALMOÇOS)"`

---

## 6. MÓDULO 2: CENTRAL DE CRÉDITOS E MANUTENÇÃO DO PERFIL

O Módulo 2 (`/central/`) é operado pelos funcionários do guichê de atendimento estudantil e financeiro.

### 6.1. Cadastro e Manutenção Completa do Perfil do Estudante
Formulário reativo com validação estrita tanto no frontend quanto no backend (`core/services/credit_service.py`):

1. **Captura de Foto via Webcam em Tempo Real (`static/js/webcam_capture.js`):**
   * Utiliza `navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 640, facingMode: "user" } })`.
   * Exibe o preview ao vivo em um `<video>` com guia de enquadramento facial.
   * Botão **"Capturar Foto (Espaço)"** congela o frame em um `<canvas width="400" height="400">`, converte para `image/jpeg` (qualidade `0.85`) em string Base64 e preenche o campo oculto `foto_base64`.
   * No backend, um utilitário converte `foto_base64` em `ContentFile(decoded_bytes, name=f"estudante_{matricula}_{timestamp}.jpg")` e salva no campo `ImageField` `foto`.
2. **Campos Obrigatórios e Regras do Perfil:**
   * **Matrícula:** `CharField` de 1 a 11 dígitos (`pattern="^[0-9]{1,11}$"`). Exibe aviso explícito na interface: *"Zeros à esquerda são significativos: `1` é diferente de `00000000001`"*.
   * **Nome Completo:** Texto completo do estudante.
   * **Pronome:** Seletor rápido (`Ele/Dele`, `Ela/Dela`, `Elu/Delu`) ou preenchimento livre.
   * **Categoria de Vínculo:**
     * `GERAL` (Paga R$ 0,70 no café e R$ 1,45 no almoço/jantar).
     * `BOLSISTA` (Isento de pagamento; 1 acesso por turno; trocas de 2 almoços ou 2 jantares automaticamente habilitadas).
     * `ALOJADO` (Isento de pagamento; 1 acesso por turno; trocas de 2 almoços ou 2 jantares automaticamente habilitadas).
   * **Autorizações de Troca de Refeição:**
     * Checkbox 1: `Pode levar 2 almoços trocando pelo jantar do mesmo dia` (`permite_dois_almocos_por_janta`).
     * Checkbox 2: `Pode levar 2 jantares trocando pelo almoço do dia seguinte` (`permite_duas_jantas_por_almoco`).
     * **Comportamento Dinâmico na UI e no Backend:** Quando o operador seleciona `BOLSISTA` ou `ALOJADO`, ambos os checkboxes são marcados automaticamente e travados como ativos (`checked + readonly`), refletindo a regra de negócio de que bolsistas e alojados sempre possuem essa autorização. Para estudantes `GERAL`, o operador pode marcar um, ambos ou nenhum individualmente.
   * **Elegibilidade / Validade da Matrícula (`status_elegibilidade` + `motivo_inelegibilidade`):**
     * Seletor com opções:
       * `ATIVO` — Matrícula válida e elegível ao bandejão.
       * `TRANCADO` — Estudante trancou o curso.
       * `FORMADO` — Estudante concluiu o curso / não estuda mais na instituição.
       * `DESLIGADO` — Vínculo encerrado / jubilado.
       * `SUSPENSO` — Suspensão disciplinar ou cadastral do benefício.
       * `INVALIDA` — Matrícula cancelada ou inválida.
     * Campo de texto `motivo_inelegibilidade` para observação detalhada caso o status seja diferente de `ATIVO`.
   * **Gerador de Cartão com QR Code para Impressão:**
     * Ao salvar ou visualizar o perfil do estudante, a Central disponibiliza um botão **"Imprimir Cartão QR Code"**, que renderiza em SVG/Canvas o QR Code contendo **exatamente a string literal da matrícula** (preservando zeros à esquerda, sem espaços ou quebras) junto com Nome, Pronome e Matrícula.

### 6.2. Consulta de Saldo e Adição de Créditos com Código de Documento
Na tela principal da Central (`/central/`):
1. **Busca Instantânea por Matrícula:**
   * O funcionário digita ou lê o QR Code da matrícula (ex: `00000000001`).
   * O sistema exibe imediatamente o cartão do estudante, saldo atual em destaque (`R$ XX,XX`), categoria, status de elegibilidade e as últimas 10 transações financeiras.
2. **Operação de Adição de Saldo (`CreditService.adicionar_saldo`):**
   * Campos do formulário de recarga:
     * `matricula`: String exata da matrícula do estudante.
     * `valor_recarga`: Decimal positivo (`> 0.00`, ex: `R$ 14,50`, com botões de atalho rápido: `+ R$ 1,45 (1 Refeição)`, `+ R$ 7,25 (5 Refeições)`, `+ R$ 14,50 (10 Refeições)`, `+ R$ 29,00 (20 Refeições)`).
     * `codigo_documento`: **Campo obrigatório (`CharField` não vazio)** onde o funcionário insere o identificador do documento comprobatório (ex: número da GRU, comprovante PIX/Caixa, recibo de tesouraria `DOC-2026-99812`).
   * **Validação Atômica:**
     * Se `codigo_documento.strip() == ""` ou `valor_recarga <= 0`, a transação é rejeitada com erro `400 Bad Request`.
     * Dentro de `transaction.atomic()`, o registro do `Estudante` é bloqueado via `select_for_update()`, o saldo é incrementado e um registro imutável em `TransacaoFinanceira` é criado com `tipo='RECARGA'`, `valor`, `saldo_anterior`, `saldo_posterior`, `codigo_documento` e `operador`.

---

## 7. MÓDULO 3: ADMINISTRAÇÃO, TEMPO REAL, CARDÁPIOS E AUDITORIA ANALÍTICA

O Módulo 3 (`/administracao/`) é o centro de comando e inteligência de dados do Bandex, subdividido em 4 grandes áreas operacionais.

### 7.1. Submódulo 3.1: Controle de Turnos e Painel em Tempo Real (`/administracao/`)

1. **Chaveamento de Abertura e Fechamento de Refeições:**
   * Painel de controle no topo com 4 botões de estado imediato:
     * **ABRIR CAFÉ DA MANHÃ (R$ 0,70)**
     * **ABRIR ALMOÇO (R$ 1,45)**
     * **ABRIR JANTAR (R$ 1,45)**
     * **FECHAR TODAS AS REFEIÇÕES / BLOQUEAR ACESSO**
   * Além de um interruptor crítico: **BLOQUEIO TOTAL DE EMERGÊNCIA DAS CATRACAS** (para situações de segurança ou queda operacional na cozinha).
   * Qualquer alteração atualiza `ConfiguracaoOperacional` instantaneamente e reflete imediatamente em todas as catracas abertas no Módulo 1.

2. **Monitoramento em Tempo Real (Live Dashboard):**
   * Atualiza automaticamente a cada 2 segundos via endpoint `/api/v1/administracao/live-metrics/`:
     * **KPIs do Dia / Turno Atual:**
       * Total de Entradas Liberadas hoje (subdividido em Café, Almoço e Jantar).
       * Total de Tentativas Bloqueadas hoje (e top motivos de bloqueio).
       * Distribuição por Categoria: Quantos `GERAL`, `BOLSISTA` e `ALOJADO` entraram no turno.
       * Quantidade de **Refeições de Troca** retiradas hoje (quantos 2ºs almoços e quantos 2ºs jantares foram concedidos).
       * Arrecadação Financeira do Dia (Total debitado nas catracas vs Total recarregado na Central).
       * Total de Calorias Servidas no Turno.
     * **Gráficos em Tempo Real (Chart.js):**
       * Gráfico de Linha/Barras: Fluxo de entradas por faixa de 15 minutos (identificação de horário de pico na fila).
       * Gráfico de Rosca: Proporção Geral vs Bolsista vs Alojado e 1ª Refeição vs 2ª Refeição (Troca).
     * **Live Ticker das Catracas:** Tabela com as últimas 25 leituras ocorrendo ao vivo em todos os pontos de entrada com badge colorido de decisão.

### 7.2. Submódulo 3.2: Gestão de Cardápios, Histórico de Componentes e Cálculo Energético (`/administracao/cardapios/`)

1. **Catálogo e Histórico de Componentes (`ComponenteCardapio`):**
   * Permite cadastrar e reutilizar itens históricos classificados nos 7 tipos obrigatórios:
     1. **Proteína Principal (`PROTEINA`)** — ex: *Frango Grelhado Acebolado (280 kcal)*
     2. **Opção Vegana (`VEGANO`)** — ex: *Grão-de-Bico ao Curry com Tofu (240 kcal)*
     3. **Guarnição (`GUARNICAO`)** — ex: *Farofa de Cenoura com Passas (150 kcal)*
     4. **Acompanhamento (`ACOMPANHAMENTO`)** — ex: *Arroz Branco (160 kcal)*, *Arroz Integral (150 kcal)*, *Feijão Preto (130 kcal)*
     5. **Salada (`SALADA`)** — ex: *Alface e Tomate (25 kcal)*, *Beterraba Cozida (45 kcal)*
     6. **Bebida (`BEBIDA`)** — ex: *Refresco de Goiaba 200ml (90 kcal)*
     7. **Fruta (`FRUTA`)** — ex: *Laranja Pera (65 kcal)*
   * Exibe o histórico de cada componente: quantas vezes já foi servido, última data em que compôs um cardápio e botão para inserção rápida na montagem de novos cardápios.

2. **Montador de Cardápio da Refeição (`CardapioRefeicao`):**
   * Seleção de `Data` e `Turno` (`CAFE`, `ALMOCO`, `JANTAR`).
   * Seleção de:
     * 1 Proteína Principal + 1 Opção Vegana;
     * 1 Guarnição;
     * $N$ Acompanhamentos (seleção múltipla com busca e criação rápida inline);
     * $N$ Saladas (seleção múltipla com busca e criação rápida inline);
     * 1 Bebida;
     * 1 Fruta.
   * **Calculadora Calórica em Tempo Real (Frontend + Backend):**
     * Conforme os itens são selecionados, o sistema exibe a memória de cálculo explícita:
       * $\text{Média Proteica} = \frac{\text{Kcal Proteína} + \text{Kcal Vegano}}{2}$
       * $\text{Soma dos demais itens} = \text{Guarnição} + \sum \text{Acompanhamentos} + \sum \text{Saladas} + \text{Bebida} + \text{Fruta}$
       * $\text{Valor Energético Total da Refeição} = \text{Média Proteica} + \text{Soma dos demais itens}$

### 7.3. Submódulo 3.3: Análise Detalhada Aluno a Aluno (`/administracao/alunos/` e `/administracao/alunos/<id>/`)
* Busca avançada por matrícula exata, nome, categoria (`GERAL`, `BOLSISTA`, `ALOJADO`) ou status de elegibilidade.
* **Tela de Dossiê Individual do Estudante:**
  * Cabeçalho completo do perfil (Foto, Matrícula exata com zeros preservados, Pronome, Categoria, Status de Elegibilidade, Permissões de Troca, Saldo Atual).
  * **Métricas Individuais Acumuladas:**
    * Total de entradas liberadas (Café, Almoço, Jantar).
    * Total de tentativas barradas e motivos.
    * Quantas vezes utilizou a troca de **2 Almoços sem Jantar** e quantas vezes utilizou **2 Jantares sem Almoço no dia seguinte**.
    * Total energético consumido no período ($\sum \text{kcal}$ apenas das refeições em que efetivamente entrou) e média de kcal por refeição.
  * **Linha do Tempo / Log Individual Completo:**
    * Tabela cronológica mostrando cada leitura do estudante: Data, Horário exato (`HH:MM:SS`), Ponto de Entrada, Refeição, Status (`LIBERADO` ou `BLOQUEADO`), se foi Refeição de Troca (`1ª Refeição` vs `2ª Refeição - Troca`), Valor Debitado, Calorias Contabilizadas e botão para expandir o **Cardápio Consumido naquela entrada** (ou indicação `"Não entrou no bandejão — Cardápio não contabilizado"` quando bloqueado).

### 7.4. Submódulo 3.4: O "Log Gigante" para Análise de Dados (`/administracao/super-log/`)
Interface de auditoria massiva projetada para suportar centenas de milhares de registros com paginação eficiente no banco (`cursor/offset indexado`) e exportação analítica:
* **Filtros Combináveis:**
  * Intervalo de datas e horários (`data_inicio`, `data_fim`, `hora_inicio`, `hora_fim`).
  * Matrícula exata (`1` vs `00000000001`).
  * Tipo de Refeição (`CAFE`, `ALMOCO`, `JANTAR`, `FECHADO`).
  * Resultado (`LIBERADO`, `BLOQUEADO` ou todos).
  * Código específico da decisão (todos os `MotivoDecisaoAcesso`).
  * Filtro exclusivo de Trocas (`Apenas 2º Almoço`, `Apenas 2º Jantar`, `Todas as Trocas`).
  * Categoria do estudante (`GERAL`, `BOLSISTA`, `ALOJADO`).
  * Ponto de Entrada específico.
* **Colunas da Tabela Analítica:**
  * `ID Log` | `Data` | `Hora (HH:MM:SS.mmm)` | `Ponto de Entrada` | `Matrícula Exata` | `Estudante` | `Categoria` | `Refeição` | `Resultado` | `Entrada Nº (1ª/2ª)` | `Troca Realizada?` | `Código/Motivo` | `Debitado (R$)` | `Saldo Após (R$)` | `Kcal Contabilizadas` | `Resumo do Cardápio`.
* **Exportação de Dados (`StreamingHttpResponse` CSV/JSON):**
  * Botão **"Exportar Dataset Completo (CSV UTF-8)"** utilizando generator Python (`yield`) com `iterator(chunk_size=2000)` para exportar logs gigantes para Excel, Pandas ou PowerBI sem estourar a memória RAM do servidor.

---

## 8. ESPECIFICAÇÃO DE ROTAS, ENDPOINTS E CONTRATOS JSON

Todas as rotas devem ser declaradas em `core/urls.py` e incluídas no `bandex/urls.py`.

### 8.1. Mapa de URLs Completo

| Módulo | Método | Rota (URL Pattern) | View / Função | Descrição |
| :--- | :--- | :--- | :--- | :--- |
| **Geral** | `GET` | `/` | `HomePortalView` | Tela inicial para seleção rápida dos 3 Módulos (Portaria, Central, Administração) |
| **Módulo 1 (Portaria)** | `GET` | `/portaria/` | `SelecionarPontoEntradaView` | Lista os Pontos de Entrada ativos e links para Tela 1 e Tela 2 |
| **Módulo 1 (Portaria)** | `GET` | `/portaria/operador/<slug:codigo_ponto>/` | `OperadorCatracaView` | **Tela 1:** Interface do funcionário operador da catraca |
| **Módulo 1 (Portaria)** | `GET` | `/portaria/visor/<slug:codigo_ponto>/` | `MonitorEstudanteView` | **Tela 2:** Interface virada para o estudante antes da catraca |
| **Módulo 1 (API)** | `POST` | `/api/v1/portaria/validar/` | `ValidarEntradaAPIView` | Recebe a matrícula do QR Code, executa o motor de regras e retorna JSON completo |
| **Módulo 1 (API)** | `GET` | `/api/v1/portaria/estado/<slug:codigo_ponto>/` | `EstadoPontoAPIView` | Retorna o estado atual do turno e o último evento lido naquele ponto (fallback 2ª tela) |
| **Módulo 2 (Central)** | `GET` | `/central/` | `CentralCreditosHubView` | Painel de busca por matrícula, consulta de saldo, recarga e listagem |
| **Módulo 2 (Central)** | `GET/POST` | `/central/estudante/novo/` | `EstudanteCreateView` | Cadastro completo de estudante com captura de foto por Webcam |
| **Módulo 2 (Central)** | `GET/POST` | `/central/estudante/<int:pk>/editar/` | `EstudanteUpdateView` | Manutenção de perfil, alteração de elegibilidade, pronomes, trocas e webcam |
| **Módulo 2 (Central)** | `GET` | `/central/estudante/<int:pk>/cartao-qr/` | `CartaoQRCodeView` | Gera cartão imprimível com QR Code fiel à string da matrícula |
| **Módulo 2 (API)** | `POST` | `/api/v1/central/recarga/` | `AdicionarSaldoAPIView` | Adiciona saldo pela matrícula exigindo `codigo_documento` |
| **Módulo 2 (API)** | `GET` | `/api/v1/central/consulta/<str:matricula>/` | `ConsultarEstudanteAPIView` | Busca estudante pela matrícula exata (`1` != `00000000001`) |
| **Módulo 3 (Admin)** | `GET` | `/administracao/` | `AdminDashboardLiveView` | Painel em tempo real + controles de abrir/fechar Café, Almoço e Jantar |
| **Módulo 3 (API)** | `POST` | `/api/v1/administracao/turno/` | `AlterarStatusTurnoAPIView` | Abre/fecha Café, Almoço, Jantar ou aciona Bloqueio Total |
| **Módulo 3 (API)** | `GET` | `/api/v1/administracao/live-metrics/` | `LiveMetricsAPIView` | JSON com contadores em tempo real, gráficos e últimas entradas |
| **Módulo 3 (Admin)** | `GET/POST` | `/administracao/cardapios/` | `CardapioListCreateView` | Gestão de cardápios e histórico de componentes energéticos |
| **Módulo 3 (Admin)** | `POST` | `/administracao/componentes/novo/` | `ComponenteCreateView` | Cadastra novo item no banco histórico de componentes com kcal |
| **Módulo 3 (Admin)** | `GET` | `/administracao/alunos/` | `AnaliseAlunosListView` | Busca e listagem analítica de estudantes |
| **Módulo 3 (Admin)** | `GET` | `/administracao/alunos/<int:pk>/` | `DossieAlunoDetailView` | Análise detalhada aluno a aluno (logs, trocas, horários, calorias e cardápios) |
| **Módulo 3 (Admin)** | `GET` | `/administracao/super-log/` | `SuperLogAuditoriaView` | O "Log Gigante" com filtros avançados para análise de dados |
| **Módulo 3 (Admin)** | `GET` | `/administracao/super-log/exportar-csv/` | `ExportarSuperLogCSVView` | Exportação streaming em CSV de todo o log filtrado |

### 8.2. Contrato JSON de Validação da Catraca (`POST /api/v1/portaria/validar/`)

**Payload de Requisição:**
```json
{
  "matricula": "00000000001",
  "ponto_codigo": "catraca-01"
}
```

**Payload de Resposta (HTTP 200 OK — tanto para liberado quanto para bloqueado, facilitando a renderização nas duas telas):**
```json
{
  "evento_id": 94821,
  "timestamp": "2026-10-28T12:15:04-03:00",
  "horario_formatado": "12:15:04",
  "data_formatada": "28/10/2026",
  "ponto_entrada": {
    "codigo": "catraca-01",
    "nome": "Catraca 01 - Principal"
  },
  "turno_refeicao": {
    "codigo": "ALMOCO",
    "nome": "Almoço",
    "preco_base": "1.45"
  },
  "acesso_liberado": true,
  "codigo_decisao": "LIBERADO_TROCA_2_ALMOCOS",
  "titulo_curto": "ACESSO LIBERADO (2º ALMOÇO - TROCA)",
  "mensagem": "2º Almoço Liberado (Troca ativada: sem direito ao Jantar de hoje).",
  "numero_entrada_no_turno": 2,
  "foi_refeicao_troca": true,
  "tipo_troca": "DOIS_ALMOCOS_SEM_JANTA_HOJE",
  "financeiro": {
    "isento": false,
    "valor_debitado": "1.45",
    "saldo_anterior": "10.00",
    "saldo_atual": "8.55"
  },
  "estudante": {
    "id": 42,
    "matricula": "00000000001",
    "nome_completo": "Maria Clara Souza",
    "pronome": "Ela/Dela",
    "categoria": "GERAL",
    "categoria_display": "Geral (Pagante)",
    "status_elegibilidade": "ATIVO",
    "status_elegibilidade_display": "Matrícula Ativa / Elegível",
    "foto_url": "/media/estudantes/fotos/estudante_00000000001.jpg",
    "permite_dois_almocos_por_janta": true,
    "permite_duas_jantas_por_almoco": false
  },
  "nutricional": {
    "cardapio_presente": true,
    "calorias_contabilizadas": "865.50",
    "resumo_cardapio": "Proteína: Frango Grelhado (260 kcal) / Vegano: Quibe de Soja (220 kcal) | Guarnição: Purê de Abóbora | Acomp.: Arroz Branco, Feijão Carioca | Saladas: Alface, Cenoura Ralada | Bebida: Suco de Caju | Fruta: Maçã"
  }
}
```

---

## 9. SEGURANÇA, CONTROLE DE ACESSO (RBAC) E CONCORRÊNCIA

### 9.1. Perfis de Acesso (Grupos ou Permissões Simplificadas)
O sistema suporta separação por grupos do Django (`django.contrib.auth.models.Group`), além de permitir acesso direto facilitado em modo de demonstração/homologação:
1. **Grupo `OPERADOR_CATRACA`:** Acesso ao Módulo 1 (`/portaria/` e endpoints de validação da catraca).
2. **Grupo `OPERADOR_CENTRAL`:** Acesso ao Módulo 2 (`/central/` — cadastro de estudantes, webcam, consulta e adição de saldo com documento).
3. **Grupo `ADMINISTRADOR_BANDEX` (ou `is_superuser`):** Acesso total aos Módulos 1, 2 e 3 (`/administracao/`, abertura/fechamento de refeições, cardápios, análise individual e super log).

### 9.2. Prevenção de Condições de Corrida (Race Conditions) e Dupla Leitura Acidental
1. **Debounce Inteligente de Leitura Física (Anti-Passback de 2 Segundos):**
   * Leitores de QR Code podem ler o mesmo cartão duas vezes em `300ms` se o estudante demorar a puxar a mão.
   * Se o mesmo `Estudante` tiver tido um acesso liberado há **menos de 3 segundos** na mesma catraca, o `GateAccessService` retorna um aviso idempotente (`LEITURA_DUPLICADA_IGNORADA`) sem cobrar uma segunda refeição nem acionar acidentalmente a troca do 2º almoço/jantar, a menos que o operador confirme explicitamente **"Registrar 2ª Retirada (Marmita/Troca)"** ou aguarde a janela de 3 segundos.
2. **Isolamento Transacional no Banco de Dados:**
   * Todas as operações de validação de entrada (`processar_leitura_catraca`) e recarga (`adicionar_saldo`) utilizam `@transaction.atomic` combinado com `Estudante.objects.select_for_update()`.
   * Para SQLite em ambiente local, adicionar um listener no signal `connection_created` em `core/apps.py` para ativar `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;`.

---

## 10. PLANO DE EXECUÇÃO PASSO A PASSO E SUITE DE TESTES AUTOMATIZADOS

Quando uma IA ou desenvolvedor for implementar este documento no repositório `Bandex`, deve seguir rigorosamente a ordem abaixo:

### Fase 1: Configuração Base do Projeto (`bandex/settings.py`)
1. Adicionar `'core'` em `INSTALLED_APPS`.
2. Configurar `LANGUAGE_CODE = 'pt-br'` e `TIME_ZONE = 'America/Sao_Paulo'`.
3. Configurar `MEDIA_URL = '/media/'` e `MEDIA_ROOT = BASE_DIR / 'media'`.
4. Configurar `STATICFILES_DIRS = [BASE_DIR / 'static']`.
5. Configurar `Pillow` e `qrcode[pil]` no `requirements.txt` e instalar no `.venv`.

### Fase 2: Modelos, Validador de Matrícula e Migrações
1. Criar `core/constants.py` e `core/validators.py`.
2. Criar `core/models.py` com todos os 7 modelos (`Estudante`, `TransacaoFinanceira`, `PontoDeEntrada`, `ConfiguracaoOperacional`, `ComponenteCardapio`, `CardapioRefeicao`, `LogAcessoBandejao`).
3. Executar `python manage.py makemigrations core` e `python manage.py migrate`.

### Fase 3: Camada de Serviços (`core/services/`)
1. Implementar `core/services/gate_service.py` com toda a árvore de decisão do Módulo 1.
2. Implementar `core/services/credit_service.py` com cadastro de perfil, decodificação de foto da Webcam e adição de saldo vinculada ao código do documento.
3. Implementar `core/services/menu_service.py` com o cálculo energético usando a média aritmética entre Proteína e Vegano somada aos demais componentes.
4. Implementar `core/services/analytics_service.py` para alimentar o painel em tempo real, o dossiê aluno a aluno e o Log Gigante.

### Fase 4: Views, APIs e Templates dos 3 Módulos
1. Construir templates do **Módulo 1** (`operador.html` e `monitor_estudante.html`) e o script de sincronização `BroadcastChannel` + `SSE/Polling` + síntese sonora Web Audio API.
2. Construir templates do **Módulo 2** (`central/index.html`, `form_estudante.html`, `cartao_qr.html`) com captura de Webcam ao vivo via HTML5 `<video>`/`<canvas>`.
3. Construir templates do **Módulo 3** (`dashboard_live.html`, `cardapios_list.html`, `analise_alunos.html`, `dossie_aluno.html`, `super_log.html`) com Chart.js e exportação CSV.

### Fase 5: Comando de Seed Inicial (`python manage.py seed_bandex`)
Criar o comando `core/management/commands/seed_bandex.py` que popula automaticamente:
* 3 Pontos de Entrada (`Catraca 01 - Principal`, `Catraca 02 - Lateral`, `Catraca 03 - Acessibilidade`).
* Configuração Operacional inicial (ex: Almoço Aberto).
* Banco histórico de 25 `ComponenteCardapio` (Proteínas, Veganos, Guarnições, Acompanhamentos, Saladas, Bebidas, Frutas) com valores calóricos reais.
* Cardápios montados para Hoje (Café, Almoço e Jantar).
* Casos de teste de estudantes cobrindo todas as variações:
  * Matrícula `"1"` (Estudante Geral com saldo R$ 20,00) **e** Matrícula `"00000000001"` (Estudante Bolsista) para provar imediatamente a distinção `1 != 00000000001`.
  * Estudante Geral com permissão de 2 almoços.
  * Estudante Geral com permissão de 2 jantares.
  * Estudante Alojado.
  * Estudante Geral sem saldo (`R$ 0,50`).
  * Estudante com matrícula `TRANCADO` e estudante `FORMADO`.

### Fase 6: Suite Obrigatória de Testes Automatizados (`python manage.py test`)
O código só será considerado concluído quando passar em 100% dos seguintes testes unitários e de integração:

1. **`test_distincao_matricula_zeros_esquerda`:**
   * Cadastra estudante A com matrícula `"1"` e estudante B com matrícula `"00000000001"`.
   * Valida que ambos coexistem no banco sem colisão e que a leitura de `"1"` na catraca debita exclusivamente do estudante A, enquanto `"00000000001"` acessa exclusivamente o estudante B.
2. **`test_tarifacao_estudante_geral_vs_isento`:**
   * Verifica débito de `R$ 0,70` no Café e `R$ 1,45` no Almoço/Jantar para `GERAL`.
   * Verifica débito `R$ 0,00` para `BOLSISTA` e `ALOJADO` mesmo com saldo `R$ 0,00`.
3. **`test_fluxo_dois_almocos_bloqueia_janta_mesmo_dia`:**
   * Estudante com permissão passa 1 vez no almoço -> Contabiliza 1 entrada; à noite tenta jantar -> **LIBERADO** (pois só pegou 1 almoço).
   * No dia seguinte, estudante passa 2 vezes no almoço -> Contabiliza 2 entradas (2 débitos de R$ 1,45 se Geral); à noite tenta jantar no mesmo dia -> **BLOQUEADO** com código `NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE`.
4. **`test_fluxo_duas_jantas_bloqueia_almoco_dia_seguinte`:**
   * Estudante com permissão passa 2 vezes no jantar no dia $D$ -> Contabiliza 2 entradas; no dia $D+1$ tenta almoçar -> **BLOQUEADO** com código `NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM`; no dia $D+1$ à noite tenta jantar -> **LIBERADO**.
5. **`test_bolsista_e_alojado_limites_e_trocas_nativas`:**
   * Verifica que `BOLSISTA` e `ALOJADO` sempre têm as flags de troca ativas, mas são barrados na 3ª tentativa de almoço/jantar ou 2ª tentativa de café.
6. **`test_inelegibilidade_bloqueia_catraca`:**
   * Estudante com saldo `R$ 50,00`, mas `status_elegibilidade = 'TRANCADO'` ou `'FORMADO'`, é barrado imediatamente com `NEGADO_INELEGIVEL` e seu saldo permanece intacto em `R$ 50,00`.
7. **`test_recarga_exige_codigo_documento`:**
   * Tenta adicionar R$ 10,00 sem `codigo_documento` -> Levanta `ValidationError`.
   * Adiciona R$ 10,00 com `codigo_documento="GRU-2026-001"` -> Saldo aumenta em R$ 10,00 e `TransacaoFinanceira` persiste o código do documento.
8. **`test_calculo_calorico_cardapio_e_nao_contabilizacao_em_bloqueio`:**
   * Cria cardápio com Proteína (`300 kcal`), Vegano (`200 kcal`), Guarnição (`100 kcal`), 2 Acompanhamentos (`150 + 120 kcal`), 2 Saladas (`20 + 30 kcal`), Bebida (`80 kcal`), Fruta (`50 kcal`).
   * Verifica se `calorias_totais` é exatamente $\frac{300+200}{2} + 100 + 150 + 120 + 20 + 30 + 80 + 50 = 250 + 550 = 800.00\text{ kcal}$.
   * Verifica que quando o estudante tem entrada **liberada**, o log soma `800.00 kcal` e salva o snapshot do cardápio no perfil/histórico dele.
   * Verifica que quando o estudante tem entrada **negada** (ex: sem saldo), o log é gravado como não entrou (`acesso_liberado=False`), mas `calorias_consumidas == 0` e `cardapio == None`.
   * Verifica que se o cardápio do dia for deletado/inexistente, a catraca continua liberando o acesso normalmente com `calorias_consumidas == 0`.
