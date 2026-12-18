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


---

## 10. DETALHAMENTO PROFUNDO POR MÓDULO (PARA ROTEIRO DE SLIDES)

### 10.1. Módulo de Portaria & Catraca — Fluxo Completo Passo a Passo
1. **Abertura de Turno e Controle de Estado (`ConfiguracaoOperacional`):**
   - O sistema mantém um registro singleton de configuração operacional com os campos de turno ativo (`CAFE`, `ALMOCO`, `JANTAR` ou fechado), flag de pausa de entradas e flag de bloqueio de emergência.
   - Quando um turno é iniciado no Painel Live, a Portaria sincroniza automaticamente via polling/API (`/api/v1/portaria/status/`), exibindo o turno vigente e bloqueando qualquer tentativa fora do horário/turno aberto.
   - Caso o operador pause as entradas, a catraca exibe aviso visual imediato de **Entradas Pausadas** sem encerrar o turno.
2. **Validação de Matrícula / QR Code (`/api/v1/portaria/validar/`):**
   - Aceita digitação manual da matrícula ou leitura óptica de QR Code (que embute a matrícula do estudante).
   - **Debounce de 3 segundos:** impede que duas leituras seguidas do mesmo crachá dentro de 3 segundos gerem cobrança duplicada ou erro falso.
   - **Verificação de Elegibilidade:** apenas estudantes com `status_elegibilidade == ATIVO` são liberados; estudantes `TRANCADO`, `INATIVO` ou `SUSPENSO` recebem bloqueio imediato com código de decisão específico.
   - **Regra Financeira por Categoria:**
     - `BOLSISTA` / `ISENTO`: tarifa zero, liberação direta sem tocar no saldo.
     - `PAGANTE` (`GERAL`): verifica `estudante.saldo >= tarifa_turno`; se insuficiente, bloqueia com mensagem clara de saldo insuficiente e valor faltante.
   - **Regra de Unicidade e Troca (2ª Refeição):**
     - Verifica se o estudante já possui `LogAcessoBandejao` liberado (e não estornado) no mesmo dia e turno.
     - Se já entrou no turno, aplica a regra de bloqueio de duplicidade ou registra como **Refeição Troca** (2º almoço / 2º jantar) conforme configuração do dia.
   - **Atomicidade (`transaction.atomic` + `select_for_update`):** o saldo do estudante é travado no banco durante o débito, garantindo que duas catracas simultâneas nunca deixem o saldo negativo.
3. **Estorno de Acesso na Catraca (`/api/v1/portaria/estornar/`):**
   - Se o operador liberar ou bipar um aluno por engano, pode acionar o estorno diretamente no histórico recente da portaria.
   - Cria um registro imutável em `EstornoAcesso` vinculado ao `LogAcessoBandejao` original.
   - Se houve débito financeiro, gera automaticamente uma `TransacaoFinanceira` do tipo `ESTORNO` devolvendo o valor exato ao saldo do estudante.

---

### 10.2. Módulo Central de Créditos — Fluxo Completo Passo a Passo
1. **Busca Progressiva de Estudantes (`/api/v1/central/busca/`):**
   - Conforme o atendente digita dígitos da matrícula ou letras do nome, a API retorna os candidatos compatíveis em tempo real.
   - Quando resta apenas 1 estudante ou o atendente seleciona um item, a interface exibe o cartão completo do aluno: foto/iniciais, matrícula, nome, categoria, elegibilidade, saldo atual, botões de **Cartão QR**, **Editar** e **Extrato**.
2. **Recarga de Créditos (`/api/v1/central/recarga/`):**
   - Valida valor positivo, trava o registro do `Estudante` com `select_for_update()`, soma ao `saldo`, gera `codigo_documento` único e grava `TransacaoFinanceira(tipo='RECARGA', saldo_anterior=..., saldo_posterior=...)`.
   - Oferece impressão imediata de **Recibo Térmico** (`/central/recibo/<transacao_id>/`) formatado para bobina de 80mm.
3. **Estorno Financeiro (`/api/v1/central/estorno/`):**
   - Permite reverter uma recarga ou lançamento incorreto mediante justificativa obrigatória.
   - Registra `transacao_origem` e cria uma nova transação imutável de estorno, mantendo trilha contábil 100% rastreável.
4. **Fechamento de Caixa do Operador (`/central/fechamento/`):**
   - Consolida todas as transações do operador no dia/turno: total recarregado, total estornado e saldo líquido em caixa.
5. **Importação em Lote de Estudantes (`/central/importar/`):**
   - **Etapa 1 (Upload & Preview):** lê arquivos `.csv` ou `.xlsx` (via `openpyxl`), valida colunas obrigatórias (`matricula`, `nome_completo`, `categoria`, `status_elegibilidade`), identifica quantos alunos serão criados e quantos serão atualizados, e lista eventuais linhas inválidas.
   - **Etapa 2 (Confirmação Atômica):** executa `bulk_create` / `update` dentro de `transaction.atomic()`, exibindo resumo final da operação.
6. **Ações em Lote (`/central/acoes-lote/`):**
   - Permite selecionar múltiplos estudantes e aplicar alteração de elegibilidade (ex.: `ATIVO` -> `TRANCADO`) de uma só vez.

---

### 10.3. Módulo de Cardápios & Nutrição — Fluxo Completo Passo a Passo
1. **Estrutura de um Cardápio (`CardapioRefeicao`):**
   - Chave única por `(data_refeicao, tipo_refeicao)` onde `tipo_refeicao` ∈ `{CAFE, ALMOCO, JANTAR}`.
   - Campos relacionais: `proteina_principal`, `proteina_secundaria`, `opcao_vegana`, `guarnicao`, além de relações ManyToMany para `acompanhamentos`, `saladas`, `bebidas` e `sobremesas`.
   - Propriedade calculada `calorias_totais`: soma automática das calorias (`valor_energetico_kcal`) de todos os componentes selecionados.
2. **Grade Semanal (`/cardapios/?visao=grade`):**
   - Exibe 7 colunas (Segunda a Domingo) com 3 cards por dia (Café, Almoço, Jantar).
   - Cards vazios possuem link direto `+ Planejar` que já pré-preenche `?data=YYYY-MM-DD&turno=...` na tela de cadastro.
   - Navegação rápida `← Semana Anterior` / `Próxima Semana →` e modal **Clonar Semana** (`POST /cardapios/duplicar-semana/`).
3. **Catálogo e Editor de Ficha Técnica (`/cardapios/componentes/`):**
   - Cada `ComponenteCardapio` possui `nome`, `tipo` (`PROTEINA`, `VEGANO`, `GUARNICAO`, `ACOMPANHAMENTO`, `SALADA`, `BEBIDA`, `SOBREMESA`), `valor_energetico_kcal`, `categoria_proteica`, `metodo_cocao` e `ativo`.
   - O `ComponenteIngredienteFormSet` permite vincular N insumos do estoque (`Insumo`) com `quantidade_liquida_porcao` e `fator_correcao` (FC = Peso Bruto / Peso Líquido).
4. **Otimizador Inteligente (MILP) (`/cardapios/otimizador-ia/`):**
   - Utiliza programação linear inteira mista (**PuLP**) para montar cardápios de 7 ou 30 dias automaticamente.
   - Respeita restrições nutricionais (faixa calórica), variedade (evita repetir a mesma proteína em dias consecutivos) e custo estimado.
5. **Artes para Instagram (`/cardapios/instagram/`):**
   - Renderiza imagens estilizadas com **Pillow** contendo os pratos do dia (Almoço/Jantar) prontas para publicação.

---

### 10.4. Módulo de Estoque & Almoxarifado — Fluxo Completo Passo a Passo
1. **Hierarquia de Armazenamento (`AlmoxarifadoLocal` -> `LoteInsumo` -> `MovimentacaoEstoque`):**
   - Locais físicos cadastrados (ex.: Despensa Seca Central, Câmara Frigorífica de Congelados, Câmara de Resfriados e Laticínios, Área Climatizada de Hortifrúti, DML).
   - Cada `LoteInsumo` pertence a um `Insumo`, um `AlmoxarifadoLocal` e um `Fornecedor`, possuindo `numero_lote`, `data_validade`, `quantidade_inicial`, `quantidade_atual`, `custo_unitario_aquisicao` e `status` (`ATIVO`, `QUARENTENA`, `VENCIDO`, `ESGOTADO`, `REJEITADO`).
2. **Motor FEFO (`StockEngineService.debitar_insumo_fefo`):**
   - Ao dar baixa de um insumo para produção ou perda, o motor ordena os lotes `ATIVO` com `quantidade_atual > 0` por `data_validade ASC` (o que vence primeiro sai primeiro).
   - Consome sequencialmente os lotes até atingir a quantidade solicitada, atualizando `LoteInsumo.quantidade_atual`, `Insumo.estoque_atual` e gravando uma `MovimentacaoEstoque` para cada lote tocado.
3. **Saneamento Sanitário (`obter_resumo_kpis_almoxarifado`):**
   - Separa `capital_util_reais` (lotes `ATIVO` com `data_validade >= hoje`) de `capital_vencido_reais` (lotes expirados).
   - Calcula `total_insumos_abaixo_minimo_util` e `total_insumos_sem_saldo_util` usando apenas saldo não vencido.
4. **Entrada de Nota Fiscal (`/estoque/entradas/nova/`):**
   - Registra múltiplos itens de uma NF-e em uma única transação atômica, criando os respectivos `LoteInsumo`, atualizando o `estoque_atual` e o custo médio ponderado (PMP) do `Insumo`.
5. **Requisições da Cozinha (`/estoque/requisicoes/`):**
   - A nutricionista ou almoxarife gera uma `RequisicaoProducao` a partir de um `CardapioRefeicao` e da projeção de comensais.
   - O sistema explode as fichas técnicas (`ComponenteIngrediente`) multiplicando pelo número de comensais e pelo fator de correção.
   - Na tela de detalhe, exibe o diagnóstico de cobertura por insumo e permite:
     - **Dispensar (FEFO)**;
     - **Imprimir Romaneio A4** (`/estoque/requisicoes/<pk>/romaneio/`);
     - **Cancelar Requisição** (liberando o cardápio para nova geração).
6. **Inventário Físico (`/estoque/inventario/`):**
   - Impede abertura de dois inventários simultâneos no mesmo local.
   - Carrega os lotes ativos do local para contagem física, calcula divergências (sobra ou quebra) e permite **Aprovar** (gerando ajustes no Livro-Razão) ou **Cancelar**.
7. **Transferência, Quarentena e Livro-Razão CSV:**
   - `LoteTransferirView`: move saldo parcial ou total de um lote entre locais físicos mantendo rastreabilidade.
   - `LoteQuarentenaView`: alterna o lote entre `ATIVO` e `QUARENTENA`.
   - `MovimentacoesGlobalListView`: exibe o Livro-Razão paginado com filtros por tipo/texto e exportação CSV protegida contra Formula Injection.

---

### 10.5. Módulo de Inteligência Artificial & Previsão de Demanda
1. **Data Mart Analítico (`MetricaConsumoRefeicao` & `CalendarioAcademico`):**
   - Consolida por `(data_refeicao, tipo_refeicao)` o total de pagantes, bolsistas, check-ins e `desperdicio_total_kg`.
   - Cruza com o `CalendarioAcademico` (dia letivo, feriado, recesso, emenda, semana de provas) para capturar sazonalidade universitária.
2. **Modelo LightGBM (`DemandForecastingService`):**
   - Gera previsões **P50** (mediana esperada) e **P85** (margem de segurança para compras e produção).
   - Antes de carregar o modelo em memória, valida a integridade criptográfica **SHA-256** dos arquivos em `core/ai_models/`.
3. **Painel de Saúde da IA (`/administracao/ia-saude/`):**
   - Exibe versão do modelo, total de amostras de treino e registros no Data Mart.
   - Permite à equipe de nutrição/cozinha atualizar o **desperdício real em kg** dos últimos 14 turnos e solicitar retreinamento com proteção por lock no cache.

---

## 11. SUGESTÃO DE ESTRUTURA DE SLIDES PARA APRESENTAÇÃO

- **Slide 1 — Capa:** Bandex: Plataforma Integrada de Gestão para Restaurantes Universitários.
- **Slide 2 — O Problema:** Filas na catraca, controle manual de créditos, desperdício de alimentos, lotes vencidos no estoque e falta de previsibilidade.
- **Slide 3 — A Solução (Visão Geral):** 6 módulos integrados em uma única aplicação web responsiva com tema claro/escuro e controle de acesso por perfil.
- **Slide 4 — Portaria & Catraca:** Validação em tempo real (QR/Matrícula), debounce de 3s, regras de elegibilidade, troca de refeição e estorno imutável.
- **Slide 5 — Central de Créditos:** Busca progressiva, recarga instantânea, recibo térmico, fechamento de caixa e importação em lote (CSV/XLSX).
- **Slide 6 — Cardápios & Nutrição:** Grade semanal, clonagem de semanas, fichas técnicas com fator de correção, artes Instagram e otimizador MILP.
- **Slide 7 — Estoque Sanitário (FEFO):** Controle por lote e validade, separação de capital útil vs. vencido, requisições da cozinha, romaneio A4 e Livro-Razão CSV.
- **Slide 8 — Compras & Inteligência Artificial:** Previsão de demanda com LightGBM (P50/P85), calendário acadêmico, painel de saúde da IA e cálculo automático de compras.
- **Slide 9 — Governança, Auditoria & Segurança:** Modelos imutáveis (`ImmutableLedgerModel`), `AuditEvent`, rate limiting no login, 180 testes automatizados e CI/CD no GitHub Actions.
- **Slide 10 — Próximos Passos & Resultados:** Operação pronta para produção (Docker / PostgreSQL / Render) com rastreabilidade ponta a ponta.
