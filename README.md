# 🍽️ Bandex — ERP de Gestão para Restaurante Universitário

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1%2B-092E20?style=flat-square&logo=django&logoColor=white)
![LightGBM](https://img.shields.io/badge/ML-LightGBM%20Quantile-2E8B57?style=flat-square)
![HiGHS](https://img.shields.io/badge/Otimiza%C3%A7%C3%A3o-MILP%20%2F%20HiGHS-4B0082?style=flat-square)
![Tests](https://img.shields.io/badge/Testes-141%2B%20passing-10B981?style=flat-square)

O **Bandex** é uma plataforma integrada de gestão operacional, nutricional, financeira e de suprimentos para Restaurantes Universitários (RUs). O sistema conecta **a catraca na portaria**, **a central de créditos dos estudantes**, **o planejamento de cardápios com Inteligência Artificial**, **o almoxarifado com controle FEFO** e **a auditoria administrativa em tempo real**.

---

## ✨ Principais Módulos

### 1. 🚪 Portaria — Catraca Dual-Screen (`/portaria/`)
- **Tela do Operador** (`/portaria/operador/<ponto>/`) e **Monitor do Estudante** (`/portaria/visor/<ponto>/`) sincronizados em tempo real.
- Validação instantânea por matrícula/QR Code com prevenção de leituras duplicadas e liberação manual de repetição pelo operador.
- Regras completas de elegibilidade (Geral, Bolsista, Alojado), conferência de saldo e flexibilidade de trocas (2 almoços sem janta / 2 jantas sem almoço).
- Bloqueio emergencial e controle centralizado de turnos (Café, Almoço e Jantar).

### 2. 💳 Central de Créditos & Estudantes (`/central/`)
- Cadastro e manutenção completa de estudantes, incluindo captura de foto via webcam.
- Recarga de créditos com trilha financeira imutável (`TransacaoFinanceira`).
- Emissão de **Cartão com QR Code** pronto para impressão (`/central/estudante/<id>/cartao-qr/`).

### 3. 🥗 Cardápios, Nutrição, IA & Instagram (`/cardapios/`)
- Hub dedicado para montagem de cardápios com cálculo automático de calorias (kcal) e catálogo de componentes culinários com Fichas Técnicas de Preparo (FTP).
- **Previsão de Demanda (Machine Learning)**: modelo `LightGBM Quantile Regressor` (`P50` operacional e `P85` teto de segurança) usando calendário acadêmico, histórico de consumo e categoria de proteína.
- **Otimizador Prescritivo de Cardápios (MILP)**: geração semanal otimizada via `SciPy` / `HiGHS` equilibrando custo, variedade proteica, metas nutricionais e estoque (`/cardapios/otimizador-ia/`).
- **Gerador de Artes para o Instagram**: exportação automática de imagens `1080x1350` (PNG individual ou `.zip` semanal) prontas para publicação (`/cardapios/instagram/`).

### 4. 📦 Estoque & Almoxarifado FEFO (`/estoque/`)
- Controle por **lotes com validade** e múltiplos locais de armazenamento (Despensa Seca, Câmara Fria, Congelados, Hortifrúti, DML).
- **Motor FEFO (*First Expired, First Out*)**: baixas priorizam automaticamente os lotes mais próximos do vencimento.
- **Entrada de NF-e** com cálculo automático de **Custo Médio Ponderado (CMP)**.
- **Requisições de Produção**: explosão automática de ingredientes a partir das Fichas Técnicas dos cardápios planejados, com validação de saldo antes da baixa.
- **Livro-Razão Imutável (`MovimentacaoEstoque`)**, registro de avarias/perdas justificadas e **Inventário às Cegas** com apuração financeira de divergências.

### 5. 📊 Administração, Compras & Governança (`/administracao/`)
- Dashboard ao vivo com métricas de fluxo, receita, presença e controle operacional de turnos.
- **Módulo de Compras e Suprimentos** (`/administracao/compras/`): explosão de necessidades via FTP, conferência de estoque disponível e exportação em **Excel (`.xlsx`)** e **PDF**.
- Dossiê completo por estudante, **Super Log de Auditoria** com exportação CSV, gestão de funcionários com RBAC e cadastro de catracas/pontos de entrada.

---

## 🛠️ Stack Tecnológica

- **Backend**: Python 3.12+, Django 6.1+, SQLite (padrão local, compatível com PostgreSQL via ORM Django).
- **Frontend**: Django Templates, Tailwind CSS, Alpine.js (Tema Claro Minimalista na operação e Dual-Theme Claro/Escuro na gestão).
- **Ciência de Dados & Otimização**: `numpy`, `pandas`, `scikit-learn`, `lightgbm` (boosters nativos `.txt` com SHA-256), `scipy` (HiGHS).
- **Relatórios & Mídia**: `Pillow`, `qrcode`, `openpyxl`, `reportlab`.

---

## 📁 Estrutura do Projeto

```text
Bandex/
├── bandex/                         # Configurações do projeto Django (settings, urls, asgi/wsgi)
├── core/
│   ├── ai_models/                  # Artefatos do modelo preditivo de demanda (LightGBM)
│   ├── management/commands/        # Comandos CLI (seed, estoque, IA, Instagram, carga massiva)
│   ├── migrations/                 # Migrações do banco de dados
│   ├── services/                   # Camada de serviços (catraca, créditos, FEFO, IA, compras)
│   ├── tests/                      # Suíte de testes unitários, integração e E2E (121 testes)
│   ├── views/                      # Views organizadas por domínio (portal, portaria, central, estoque, admin)
│   ├── constants.py                # Enums, preços e regras de domínio
│   ├── forms.py                    # Formulários Django
│   ├── models.py                   # Modelos de dados
│   ├── permissions.py              # Controle de acesso baseado em perfil (RBAC)
│   └── urls.py                     # Rotas web e APIs JSON
├── docs/                           # Manuais, pitch de apresentação e especificações técnicas
├── static/                         # Scripts JS (catraca, monitor, webcam, tema) e assets
├── templates/                      # Templates HTML por módulo
├── manage.py
└── requirements.txt
```

---

## 🚀 Como Executar Localmente

### 1. Clonar o repositório e criar o ambiente virtual

**Windows (PowerShell):**
```powershell
git clone https://github.com/PedroPinMag/Bandex.git
cd Bandex
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
git clone https://github.com/PedroPinMag/Bandex.git
cd Bandex
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Aplicar migrações e popular dados iniciais

```bash
python manage.py migrate
python manage.py seed_bandex
python manage.py popular_fase1_insumos_e_fichas
python manage.py seed_estoque_fase1
```

### 3. Iniciar o servidor de desenvolvimento

```bash
python manage.py runserver
```

Acesse [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

---

## 🔐 Credenciais e Bootstrap em Produção

Não existem senhas padrão fixas no código-fonte. Em produção (ou para criar o superusuário inicial), configure `DJANGO_SUPERUSER_USERNAME` e `DJANGO_SUPERUSER_PASSWORD` e execute:

```bash
python manage.py bootstrap_admin
```

Para desenvolvimento local, `python manage.py seed_bandex` lê variáveis `DJANGO_SEED_*` (ou cria os perfis sem senhas fracas em produção).

---

## ⚙️ Comandos de Gerenciamento (`manage.py`)

| Comando | Descrição |
| :--- | :--- |
| `python manage.py seed_bandex` | Popula usuários RBAC, catracas, turnos, componentes culinários, cardápios e estudantes de exemplo. |
| `python manage.py popular_fase1_insumos_e_fichas` | Cadastra insumos base e Fichas Técnicas de Preparo (FTP). |
| `python manage.py seed_estoque_fase1` | Cria locais de almoxarifado, fornecedores e lotes iniciais FEFO. |
| `python manage.py lotear_database` | Gera massa sintética de alta densidade (~10.000 estudantes e 4 meses de histórico de acessos/transações). Aceita `--alunos`, `--meses`, `--limpar-anteriores`. |
| `python manage.py consolidar_data_mart` | Consolida os logs de acesso no Data Mart analítico (`MetricaConsumoRefeicao`). |
| `python manage.py treinar_modelo_demanda` | Treina e valida (Walk-Forward) os modelos LightGBM P50/P85 salvando em `core/ai_models/`. |
| `python manage.py gerar_cardapio_instagram` | Gera as 7 imagens PNG (1080x1350) do cardápio semanal em `cardapios_instagram/`. |

---

## 🔧 Variáveis de Ambiente

Para implantação fora do ambiente de desenvolvimento local, configure as variáveis abaixo (em `bandex/settings.py`):

| Variável | Padrão Local | Descrição |
| :--- | :--- | :--- |
| `DJANGO_SECRET_KEY` | chave insegura de dev | Chave secreta criptográfica do Django (mínimo 32 caracteres aleatórios em produção). |
| `DJANGO_DEBUG` | `True` | Ativa/desativa modo de depuração (`True`/`False`). |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost,testserver` | Lista explícita de hosts permitidos separados por vírgula (obrigatória em produção, sem `*`). |
| `DATABASE_URL` | SQLite local | String de conexão PostgreSQL em produção (ex: Render Postgres). |

### Deploy no Render
O repositório já inclui `Dockerfile`, `docker-entrypoint.sh` e `render.yaml` com WhiteNoise, Gunicorn, PostgreSQL e healthcheck em `/healthz/` (`/readyz/` para probe de banco).

---

## 🧪 Testes Automatizados

Execute toda a suíte de testes (141+ testes cobrindo catraca, créditos, cardápios, IA, compras, Instagram, segurança e estoque FEFO):

```bash
python manage.py test
```

---

## 📚 Documentação Complementar

A pasta [`docs/`](docs/) contém materiais detalhados sobre o projeto:

- [Apresentação Executiva do Projeto Bandex](docs/APRESENTACAO_PROJETO_BANDEX_ERP.md)
- [Manual de Estoque e Cardápio](docs/MANUAL_ESTOQUE_E_CARDAPIO.md)
- [Plano de Implementação Core](docs/PLANO_IMPLEMENTACAO_BANDEX.md)
- [Plano de IA de Cardápios e Compras](docs/PLANO_IA_CARDAPIO_E_COMPRAS.md)
- [Projeto de Refactor de Cardápios e Sistema de Estoque](docs/PROJETO_REFACTOR_CARDAPIO_E_SISTEMA_ESTOQUE.md)
- [Plano de Tema Claro Minimalista](docs/PLANO_TEMA_CLARO_MINIMALISTA.md)
