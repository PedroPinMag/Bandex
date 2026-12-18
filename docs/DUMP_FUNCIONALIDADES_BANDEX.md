# DUMP COMPLETO DE FUNCIONALIDADES — SISTEMA BANDEX (RESTAURANTE UNIVERSITÁRIO)

> Documento técnico e funcional detalhado para geração de apresentações, documentação executiva e material de treinamento.
> **Stack:** Django 6.1, Python 3.12+, Tailwind CSS, Alpine.js, Chart.js, LightGBM, PuLP (MILP), ReportLab, OpenPyXL, SQLite / PostgreSQL 16, Docker / Render.

---

## 1. VISÃO GERAL E PROPOSTA DE VALOR

O **Bandex** é um sistema completo de gestão operacional, financeira, nutricional, logística e analítica para **Restaurantes Universitários (RUs)**. Ele integra em uma única plataforma web:

1. **Controle de Acesso em Tempo Real (Portaria / Catraca):** validação instantânea por matrícula ou QR Code, com regras de elegibilidade, bloqueios, controle de turno único, segunda refeição/troca e estorno auditável.
2. **Gestão Financeira Estudantil (Central de Créditos):** recargas presenciais, estorno auditável, extrato individual, recibo térmico de caixa, fechamento de turno e importação em lote de estudantes via CSV/XLSX.
3. **Planejamento Nutricional & Cardápios:** grade semanal visual, clonagem de semanas, fichas técnicas com insumos (BOM), cálculo calórico automático, geração de artes para Instagram e otimizador matemático (MILP) com Inteligência Artificial.
4. **Almoxarifado & Estoque Sanitário:** controle rigoroso por **lote e data de validade (FEFO — First-Expired, First-Out)**, entrada de NF-e, requisições da cozinha com romaneio A4, registro de perdas/avarias, inventário físico, transferência entre câmaras, quarentena e Livro-Razão imutável.
5. **Compras & Suprimentos:** cálculo automático de necessidade de compras cruzando previsão de demanda (IA), fichas técnicas e saldo útil vigente em estoque, com exportação em Excel e PDF.
6. **Governança, Analytics & Inteligência Artificial:** painel ao vivo com curvas horárias e tendência de 7 dias, previsão de demanda com LightGBM, painel de saúde da IA com registro de desperdício real, dossiê completo do aluno em PDF e trilha de auditoria imutável.

---

## 2. ARQUITETURA, SEGURANÇA E GOVERNANÇA DE DADOS

### 2.1. Modelo de Dados e Imutabilidade Contábil (`ImmutableLedgerModel`)
Para garantir integridade fiscal, financeira e sanitária, as tabelas críticas de movimentação herdam de `ImmutableLedgerModel`:
- **`LogAcessoBandejao`**: registra cada tentativa de passagem na catraca (liberada ou bloqueada), motivo, turno, ponto de entrada, valor debitado e operador.
- **`TransacaoFinanceira`**: livro-razão financeiro de recargas, débitos de refeição e estornos, com `saldo_anterior` e `saldo_posterior`.
- **`MovimentacaoEstoque`**: livro-razão físico-financeiro de entradas por NF-e, saídas para produção (FEFO), perdas/avarias, validade, descarte por contaminação, transferências e ajustes de inventário.
- **`EstornoAcesso`**: registro imutável de estorno de passagem na catraca, vinculando o log original e o operador responsável.
- **`AuditEvent`**: trilha de auditoria administrativa para ações críticas de governança (ex.: alteração de tarifas, permissões, bloqueios).

**Regra de Imutabilidade:** qualquer tentativa de `save()` em registro já existente ou `delete()` nessas tabelas dispara `ValidationError` em nível de aplicação, impedindo adulteração retroativa de históricos.

### 2.2. Autenticação, Rate Limiting e Permissões (RBAC)
- **Login Protegido (`BandexLoginView`):** autenticação padrão Django com **Rate Limiting** por endereço IP (bloqueio HTTP 429 após 10 tentativas falhas em 5 minutos).
- **Segregação por Perfis/Mixins:**
  - `PermissaoPortariaMixin`: acesso à catraca, validação de acesso e estorno de passagem.
  - `PermissaoCentralMixin`: acesso à central de créditos, recargas, estornos financeiros, cadastro e importação em lote de alunos.
  - `PermissaoCardapiosMixin`: gestão de cardápios, itens culinários, fichas técnicas, calendário de artes e otimizador IA.
  - `PermissaoEstoqueMixin`: gestão de almoxarifado, lotes, NF-e, requisições, inventário, avarias e compras.
  - `PermissaoAdminMixin`: painel ao vivo, auditoria global (Super-Log), funcionários/permissões, pontos de entrada, calendário acadêmico e saúde da IA.
- **Tema Universal (Claro/Escuro):** alternância persistente via `localStorage` integrada na barra de navegação superior, aplicada de forma consistente em todos os módulos e gráficos.

---

## 3. PORTAL INICIAL E CARDÁPIO PÚBLICO

### 3.1. Portal Operacional (`/`)
- Exibe os módulos autorizados para o usuário logado com cartões de acesso rápido.
- **Contexto Operacional:** exibe o turno ativo no momento (Café, Almoço ou Jantar) ou indicação de refeitório fechado/bloqueado, além dos pontos de entrada ativos.

### 3.2. Cardápio Público da Semana (`/cardapio/` e `/api/v1/publico/cardapio-semana/`)
- Página pública (não exige login) para estudantes e comunidade acadêmica consultarem o cardápio semanal por dia e turno.
- **API JSON Cacheada:** endpoint público com cache em memória (`LocMemCache`) para suportar alto volume de acessos simultâneos em horários de pico sem sobrecarregar o banco de dados.

---

## 4. MÓDULO DE PORTARIA & CATRACA (`/portaria/`)

### 4.1. Operação em Tempo Real
- **Seleção de Ponto de Entrada:** operador escolhe a catraca/guichê ativo (ex.: Catraca Principal, Guichê Acessibilidade).
- **Sincronização Automática de Turno:** a interface sincroniza com o turno aberto no servidor (Café, Almoço ou Jantar) e exibe o status operacional (Aberto, Pausado ou Fechado).
- **Leitura por Matrícula ou QR Code:** busca instantânea com **debounce de 3 segundos** para evitar leituras duplicadas acidentais na catraca.
- **Atalhos de Teclado:** agilidade para operação contínua em horário de pico.

### 4.2. Regras de Validação de Acesso
1. **Verificação de Turno e Bloqueio Geral:** impede passagem se o turno estiver fechado, pausado ou em bloqueio de emergência.
2. **Elegibilidade do Estudante:** verifica se o aluno está `ATIVO/ELEGÍVEL` (bloqueia `TRANCADO`, `INATIVO`, `SUSPENSO`, etc.).
3. **Categoria e Tarifa:**
   - **Bolsista / Isento:** acesso gratuito sem débito financeiro (sem exibir valores desnecessários).
   - **Geral / Pagante:** verifica se há saldo suficiente e debita automaticamente a tarifa do turno em transação atômica (`select_for_update`), registrando `TransacaoFinanceira` e `LogAcessoBandejao`.
4. **Controle de Unicidade e Troca (2ª Refeição):**
   - Impede dupla passagem indevida no mesmo turno.
   - Trata regras configuradas de 2º almoço / 2º jantar (troca de refeição) com registro explícito no log.
5. **Estorno Imutável de Acesso:** caso ocorra erro operacional na catraca, o operador autorizado pode estornar a passagem, gerando um `EstornoAcesso` imutável e devolvendo o crédito ao aluno quando aplicável.

---

## 5. CENTRAL DE CRÉDITOS & ATENDIMENTO (`/central/`)

### 5.1. Busca Progressiva e Painel do Estudante
- **Busca Dinâmica por Matrícula/Nome:** conforme o atendente digita a matrícula, a lista filtra progressivamente os resultados até exibir o perfil completo do estudante selecionado.
- **Ações Rápidas:** exibição de Cartão Digital / QR Code do aluno, edição cadastral e visualização imediata de saldo e status de elegibilidade.

### 5.2. Operações Financeiras e Auditoria de Caixa
- **Recarga de Créditos:** lançamento instantâneo com geração de código de documento e registro imutável em `TransacaoFinanceira`.
- **Estorno Financeiro Auditável:** reversão controlada de lançamentos com justificativa obrigatória.
- **Extrato Individual & Recibo Térmico:** visualização do histórico de transações do aluno e emissão de recibo formatado para impressora térmica.
- **Fechamento de Caixa do Operador:** consolidação de valores recebidos e estornados no turno para conferência financeira.

### 5.3. Gestão em Lote de Estudantes
- **Importação CSV/XLSX em 2 Etapas:**
  1. Upload e **pré-visualização/validação** das linhas (identificando novos cadastros, atualizações e eventuais erros de formatação).
  2. Confirmação atômica da importação em lote.
- **Ações em Lote:** alteração massiva de status de elegibilidade (ex.: ativar ou trancar lote de matrículas) com registro em log.

---

## 6. CARDÁPIOS & NUTRIÇÃO (`/cardapios/`)

### 6.1. Planejamento e Grade Semanal
- **Alternador `[Grade Semanal | Lista]`:** visão em calendário de 7 dias (Segunda a Domingo) com os 3 turnos (Café, Almoço, Jantar) lado a lado.
- **Clonagem de Semana (`MenuService.duplicar_semana`):** permite copiar toda a grade de uma semana para outra data de destino, com opção de sobrescrever ou preservar cardápios já existentes.
- **Criação e Edição de Refeições:** seleção de proteína principal, proteína secundária, opção vegana, guarnição, acompanhamentos, saladas, bebidas e sobremesas, com **cálculo ao vivo de calorias totais (kcal)**.
- **Refeições Pré-Programadas:** modelos reutilizáveis para acelerar o planejamento de pratos recorrentes.

### 6.2. Catálogo de Itens Culinários & Fichas Técnicas (BOM)
- **Listagem Paginada e Filtrável (`/cardapios/componentes/`):** busca por nome/ingrediente, filtro por categoria e status (Ativo/Inativo), com toggle rápido de ativação.
- **Editor de Ficha Técnica (`ComponenteIngredienteFormSet`):** vincula múltiplos insumos do estoque a cada preparação culinária, definindo quantidade líquida por porção e fator de correção (FC).

### 6.3. Otimizador IA (MILP), Artes Instagram e Calendário Acadêmico
- **Otimizador Matemático (MILP via PuLP):** gera grades otimizadas de 7 ou 30 dias respeitando restrições de monotonia proteica, balanço calórico (PNAE) e projeção de demanda.
- **Gerador de Artes para Instagram (`/cardapios/instagram/`):** geração automática de imagens prontas para redes sociais com o cardápio do dia.
- **Calendário Acadêmico (`/administracao/calendario/`):** marcação individual ou em lote (por intervalo de datas) de dias letivos, feriados, recessos, emendas e semanas de provas.

---

## 7. ESTOQUE & ALMOXARIFADO (`/estoque/`)

### 7.1. Cockpit Executivo e Saneamento Sanitário
- **KPIs Sanitários Separados:**
  - **Capital Útil Vigente (R$):** considera apenas lotes `ATIVO` com `data_validade >= hoje`.
  - **Capital Vencido (R$):** isola lotes expirados (`data_validade < hoje` ou status `VENCIDO`) para que não mascarem a disponibilidade real.
  - **Alertas Críticos:** contagem de lotes vencendo nos próximos 7 dias, insumos abaixo do estoque mínimo útil, insumos sem saldo útil e requisições pendentes.
- **Comando Automático `processar_lotes_vencidos`:** suporta `--dry-run` (simulação) e `--baixar-automatico` (gera `SAIDA_VALIDADE` zerando lotes expirados).

### 7.2. Catálogo, Lotes e Operações de Almoxarifado
- **Catálogo Paginado (`/estoque/insumos/`):** busca por nome/SKU e filtro por categoria, com acesso direto aos lotes de cada insumo.
- **Visão Global de Lotes (`/estoque/lotes/`):** lotes ordenados por data de validade (FEFO), com ações de:
  - **Transferência entre Locais/Câmaras** (`StockEngineService.transferir_lote_local`).
  - **Quarentena / Reativação** para bloqueio sanitário preventivo.
- **Entrada de Nota Fiscal (NF-e):** lançamento de múltiplos itens com lote, local de alocação, quantidade, custo unitário, data de validade e cálculo de subtotal em tempo real.
- **Registro de Perdas e Avarias:** suporta classificação sanitária (`PERDA_AVARIA`, `SAIDA_VALIDADE`, `SAIDA_DESCARTE_CONTAMINACAO`) deduzindo do lote específico ou via FEFO.
- **Livro-Razão Global (`/estoque/movimentacoes/`):** histórico paginado de todas as movimentações com **exportação CSV protegida contra Formula Injection** (sanitização de prefixos `=`, `+`, `-`, `@`).

### 7.3. Requisições da Cozinha & Inventário Físico
- **Requisições da Cozinha (`/estoque/requisicoes/`):**
  - Explosão automática de demanda a partir do cardápio e do número de comensais previstos.
  - Diagnóstico de cobertura por insumo (Coberto vs. Déficit) e dispensa atômica via FEFO.
  - **Romaneio de Separação A4 (`/estoque/requisicoes/<pk>/romaneio/`):** folha de impressão para conferência física no almoxarifado.
  - **Cancelamento Auditável:** permite cancelar requisições não dispensadas, liberando o cardápio para nova geração.
- **Auditoria & Inventário (`/estoque/inventario/`):**
  - Proteção contra abertura de inventário duplicado no mesmo local.
  - Contagem física com conciliação de sobras e quebras.
  - **Cancelamento Seguro:** permite cancelar inventário aberto sem travar o local.

### 7.4. Compras & Suprimentos (`/administracao/compras/`)
- Integrado à navegação do Estoque (`PermissaoEstoqueMixin`).
- Cruza cardápios planejados, previsão de comensais (IA), fichas técnicas e **saldo útil vigente** (ignorando lotes vencidos) para calcular a ordem de compras com margem de segurança, exportável em **Excel (.xlsx)** e **PDF**.

---

## 8. ADMINISTRAÇÃO, ANALYTICS & INTELIGÊNCIA ARTIFICIAL (`/administracao/`)

### 8.1. Navegação Reorganizada
- Barra superior em linha única separando **Ações Principais** (`Painel Live`, `Auditoria`, `Alunos & Cotas`) do menu agrupado **`Sistema & Cadastros ▾`** (`Operadores & Permissões`, `Pontos de Entrada & Catracas`, `Calendário Acadêmico`, `Saúde da IA & Desperdício`).

### 8.2. Painel Live (`/administracao/`)
- **Controle de Turno Dedicado:** ao iniciar Café, Almoço ou Jantar, a área de abertura se transforma em um painel dedicado ao turno ativo com botões de **Pausar Entradas** e **Finalizar Turno**.
- **Métricas em Tempo Real (`/api/v1/administracao/live-metrics/`):**
  - Totais por turno, por categoria, trocas, arrecadação nas catracas, recargas na central e calorias servidas.
  - **Principais Motivos de Bloqueio Hoje**, **Curva Horária** (`TruncHour`) e **Tendência dos Últimos 7 Dias** (`MetricaConsumoRefeicao`).

### 8.3. Log de Auditoria Global (Super-Log), Dossiê PDF e Saúde da IA
- **Super-Log (`/administracao/super-log/`):** consulta avançada de acessos com exportação em streaming CSV.
- **Dossiê Completo do Aluno + PDF (`/administracao/alunos/<pk>/pdf/`):** consolida acessos, calorias, total recarregado/debitado/estornado e gera documento PDF oficial via `ReportLab`.
- **Saúde da IA & Desperdício (`/administracao/ia-saude/`):**
  - Exibe versão do modelo LightGBM, amostras de treino e registros no Data Mart.
  - Permite registrar o **desperdício real em kg** dos últimos 14 turnos e solicitar retreinamento com proteção por lock/cooldown no cache.
- **Previsão de Demanda (ML):** modelo LightGBM com verificação de integridade **SHA-256** dos artefatos em disco antes da inferência.

---

## 9. QUALIDADE, TESTES E ESTEIRA CI/CD

- **Suíte Automatizada:** **180 testes automatizados** cobrindo portaria, créditos, importação em lote, cardápios, grade semanal, estoque FEFO, inventário, requisições, analytics, PDF, auditoria imutável e deploy.
- **GitHub Actions (`.github/workflows/ci.yml`):** execução automática de `manage.py check`, `makemigrations --check --dry-run` e `manage.py test` a cada `push` ou `pull_request` na branch principal.
- **Pronto para Produção:** `Dockerfile`, `docker-entrypoint.sh`, `whitenoise`, `gunicorn`, `dj-database-url` e endpoints `/healthz/` e `/readyz/`.
