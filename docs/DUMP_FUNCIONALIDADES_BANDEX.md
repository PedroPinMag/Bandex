# DUMP EXPLICATIVO COMPLETO — SISTEMA BANDEX (RESTAURANTE UNIVERSITÁRIO)

> Documento técnico-funcional completo explicando em profundidade como funciona cada módulo, regra de negócio, fluxo operacional, cálculo financeiro, controle sanitário, inteligência artificial, segurança e arquitetura do **Bandex**.

---

## 1. VISÃO GERAL E PROPÓSITO DO SISTEMA

O **Bandex** é uma plataforma web corporativa projetada para gerenciar integralmente a operação de um **Restaurante Universitário (RU)** de ponta a ponta. Em um restaurante universitário real, o maior desafio não é apenas registrar quem entra, mas conectar em tempo real:
1. **O fluxo físico de alunos na catraca** (portaria), que precisa responder em milissegundos sem gerar filas;
2. **A carteira financeira de cada estudante** (central de créditos), com recargas presenciais, estornos auditáveis e controle de caixa;
3. **O planejamento nutricional** (cardápios), que define o que será servido em cada turno (Café da Manhã, Almoço e Jantar), calcula calorias e explode a necessidade de ingredientes;
4. **O almoxarifado e estoque sanitário**, que precisa controlar lotes com data de validade, impedir que alimentos vencidos sejam servidos ou contabilizados como saldo útil, e atender às requisições da cozinha;
5. **O setor de compras**, que precisa saber exatamente quanto comprar cruzando previsão de público (Inteligência Artificial) com estoque útil disponível;
6. **A governança e auditoria**, que precisa enxergar tudo ao vivo, impedir fraudes ou alterações retroativas em registros financeiros/sanitários e gerar relatórios oficiais.

O Bandex resolve esses seis mundos dentro de uma única aplicação Django modularizada, com interface responsiva em **Tailwind CSS** e **Alpine.js**, tema claro/escuro universal persistente, gráficos interativos em **Chart.js**, otimização matemática via **PuLP (MILP)** e previsão de demanda com **LightGBM**.

---

## 2. ARQUITETURA, SEGURANÇA E GOVERNANÇA DE DADOS

### 2.1. Imutabilidade Contábil e Sanitária (`ImmutableLedgerModel`)
Em sistemas financeiros e de controle de estoque, um dos riscos mais graves é a alteração ou exclusão silenciosa de registros históricos (por exemplo, apagar um débito de refeição, alterar o valor de uma recarga antiga ou excluir uma baixa de estoque vencido).
Para eliminar esse risco na raiz, o Bandex implementa uma classe base abstrata chamada `ImmutableLedgerModel`:
- Toda tabela crítica de movimentação herda dessa classe: `LogAcessoBandejao` (passagens na catraca), `TransacaoFinanceira` (recargas, débitos e estornos), `MovimentacaoEstoque` (entradas, saídas, transferências, perdas e ajustes), `EstornoAcesso` (estornos de passagem) e `AuditEvent` (trilha administrativa).
- Se qualquer código ou usuário tentar editar um registro já salvo (`pk` existente) ou chamar `.delete()`, o próprio modelo intercepta a operação e lança um `ValidationError` bloqueando a alteração.
- Correções nunca apagam o passado: toda reversão gera um **novo registro compensatório** (ex.: um estorno cria um `EstornoAcesso` e uma `TransacaoFinanceira` de crédito, preservando o log original intacto).

### 2.2. Controle de Acesso Baseado em Perfis (RBAC)
O sistema não trata todos os funcionários como administradores globais. Cada módulo é protegido por mixins de permissão específicos que validam o perfil do usuário autenticado antes de renderizar qualquer tela ou responder qualquer API:
- **Portaria (`PermissaoPortariaMixin`):** autoriza apenas a operação da catraca, consulta rápida de turno e estorno de passagem.
- **Central de Créditos (`PermissaoCentralMixin`):** autoriza recargas, estornos financeiros, consulta de extrato, emissão de recibo térmico, fechamento de caixa e cadastro/importação de estudantes.
- **Cardápios & Nutrição (`PermissaoCardapiosMixin`):** autoriza criação/edição de cardápios, clonagem de semanas, gestão de itens culinários, fichas técnicas, artes para Instagram e uso do otimizador IA.
- **Estoque & Almoxarifado (`PermissaoEstoqueMixin`):** autoriza entrada de NF-e, gestão de lotes, transferências, quarentena, requisições da cozinha, inventário físico, registro de avarias, livro-razão e o módulo de compras.
- **Administração (`PermissaoAdminMixin`):** autoriza o Painel Live, controle de abertura/pausa/encerramento de turnos, Super-Log de auditoria, dossiê de alunos em PDF, gestão de operadores, pontos de entrada, calendário acadêmico e painel de saúde da IA.

### 2.3. Segurança de Sessão, Login e Exportações
- **Rate Limiting no Login (`BandexLoginView`):** protege a rota `/login/` contra ataques de força bruta. O sistema contabiliza tentativas falhas por endereço IP no cache; ao atingir 10 falhas em uma janela de 5 minutos, bloqueia novas tentativas retornando HTTP 429 (*Too Many Requests*). Um login bem-sucedido limpa o contador.
- **Proteção contra Formula Injection em CSV:** todas as exportações CSV (como o Livro-Razão de Estoque) sanitizam células que começam com `=`, `+`, `-`, `@`, `\t` ou `\r`, evitando que planilhas abertas no Excel executem fórmulas maliciosas.
- **Atomicidade Transacional (`transaction.atomic` + `select_for_update`):** todas as operações que mexem em saldo financeiro de aluno ou saldo físico de lote/insumo travam a linha no banco de dados durante a transação, impedindo condições de corrida (*race conditions*) quando dois operadores agem ao mesmo tempo.

---

## 3. PORTAL INICIAL E CARDÁPIO PÚBLICO

### 3.1. Portal Operacional (`/`)
Ao fazer login, o colaborador cai no Portal Operacional. A tela funciona como uma central de despacho inteligente:
- **Banner de Status do RU:** mostra em tempo real se há um turno aberto no momento (Café da Manhã, Almoço ou Jantar), se as entradas estão pausadas ou se o refeitório está fechado, além de informar quantos pontos de entrada (catracas) estão ativos.
- **Cartões Modulares Dinâmicos:** exibe apenas os módulos que o usuário tem permissão para acessar, com indicadores resumidos para tomada rápida de decisão.

### 3.2. Cardápio Público da Semana (`/cardapio/` e `/api/v1/publico/cardapio-semana/`)
Estudantes e professores não precisam de senha para consultar o que será servido no RU:
- A página pública exibe a grade da semana organizada por dia e turno, mostrando proteína principal, proteína secundária, opção vegana, guarnição, acompanhamentos, saladas, bebidas, sobremesas e o total calórico estimado (kcal).
- A API pública correspondente utiliza **cache em memória (`LocMemCache`)** para responder rapidamente mesmo quando centenas de alunos acessam o cardápio simultaneamente antes do almoço.

---

## 4. PORTARIA & CATRACA (`/portaria/`)

O módulo de Portaria foi desenhado para velocidade máxima e zero ambiguidade operacional no horário de pico:

### 4.1. Sincronização de Turno e Ponto de Entrada
- O operador seleciona em qual catraca ou guichê físico está trabalhando (`PontoDeEntrada`).
- A tela sincroniza automaticamente com o estado do turno no servidor. Se o administrador abrir o Almoço, a portaria habilita a validação para Almoço; se pausar as entradas, a catraca bloqueia novas passagens imediatamente exibindo aviso claro; se o turno fechar, nenhuma passagem é aceita.

### 4.2. Fluxo de Validação de Acesso (`/api/v1/portaria/validar/`)
Quando o estudante aproxima o QR Code ou informa a matrícula:
1. **Debounce de 3 segundos:** se o mesmo código for lido duas vezes em menos de 3 segundos na mesma catraca, o sistema ignora a segunda leitura para evitar cobrança dupla por tremor do leitor.
2. **Identificação e Elegibilidade:** localiza o estudante pela matrícula. Se o cadastro estiver `TRANCADO`, `INATIVO` ou `SUSPENSO`, o acesso é negado e o motivo fica registrado no log.
3. **Regra Financeira por Categoria:**
   - **Bolsista / Isento:** passa sem débito financeiro (a interface não polui a tela com valores irrelevantes como `R$ 0,00`).
   - **Geral / Pagante:** verifica se o saldo atual cobre a tarifa do turno vigente. Se não cobrir, bloqueia a passagem informando o saldo insuficiente.
4. **Controle de Unicidade e Segunda Refeição (Troca):**
   - O sistema verifica se o estudante já teve acesso liberado (e não estornado) naquele mesmo dia e turno.
   - Impede dupla entrada indevida no mesmo turno e trata de forma explícita as regras de troca/segunda refeição quando aplicável.
5. **Registro Atômico:** em uma única transação atômica, debita o saldo (se pagante), cria a `TransacaoFinanceira` de débito e grava o `LogAcessoBandejao` com status liberado, ponto de entrada, operador e calorias do cardápio do turno.
6. **Atalhos de Teclado:** permite que o operador opere sem tirar as mãos do teclado ou do leitor.

### 4.3. Estorno Imutável de Passagem (`/api/v1/portaria/estornar/`)
Se um aluno passar o cartão errado ou houver erro na catraca, o operador pode estornar a passagem recém-registrada:
- O sistema cria um registro imutável em `EstornoAcesso` vinculado ao log original.
- Se houve cobrança financeira, devolve automaticamente o valor ao saldo do estudante por meio de uma `TransacaoFinanceira` de estorno.
- O log original permanece marcado como estornado para fins de auditoria.

---

## 5. CENTRAL DE CRÉDITOS & ATENDIMENTO (`/central/`)

A Central de Créditos concentra o relacionamento financeiro e cadastral com os estudantes:

### 5.1. Busca Progressiva e Painel do Estudante
- Conforme o atendente digita a matrícula ou o nome no campo de busca, a lista de estudantes é filtrada progressivamente em tempo real via `/api/v1/central/busca/`.
- Ao selecionar um estudante (ou quando resta apenas um resultado compatível), a interface exibe o painel completo do aluno: matrícula, nome, categoria (`PAGANTE`, `BOLSISTA`, etc.), status de elegibilidade, saldo atual e botões de ação rápida (**Cartão QR**, **Editar**, **Extrato**).

### 5.2. Recarga, Estorno Financeiro e Recibo Térmico
- **Recarga (`/api/v1/central/recarga/`):** valida o valor informado, trava o estudante no banco (`select_for_update`), soma ao saldo, gera código de documento único e grava a `TransacaoFinanceira`.
- **Recibo Térmico (`/central/recibo/<pk>/`):** gera comprovante enxuto formatado para impressoras térmicas de balcão (80mm) com data, hora, matrícula, valor recarregado, saldo anterior, saldo atual e operador.
- **Estorno Financeiro (`/api/v1/central/estorno/`):** permite reverter uma transação mediante justificativa obrigatória, gravando uma nova transação de estorno vinculada à original.
- **Extrato Individual:** exibe o histórico completo de recargas, débitos na catraca e estornos do estudante.
- **Fechamento de Caixa (`/central/fechamento/`):** consolida todas as movimentações financeiras realizadas pelo operador no dia, exibindo total recebido, total estornado e saldo líquido para conferência de turno.

### 5.3. Importação em Lote e Ações Massivas
- **Importação CSV/XLSX em 2 Etapas (`/central/importar/`):**
  - *Etapa 1 (Pré-visualização):* o atendente envia uma planilha `.csv` ou `.xlsx`. O sistema valida cabeçalhos, formatos de matrícula, categorias e elegibilidade, mostrando exatamente quantos alunos serão criados, quantos serão atualizados e quais linhas têm erro — sem gravar nada ainda.
  - *Etapa 2 (Confirmação):* após revisar o resumo, o atendente confirma e o sistema aplica tudo atomicamente.
- **Ações em Lote (`/central/acoes-lote/`):** permite selecionar múltiplos alunos e alterar o status de elegibilidade em massa (por exemplo, trancar ou reativar uma turma inteira).

---

## 6. CARDÁPIOS & NUTRIÇÃO (`/cardapios/`)

O módulo de Cardápios une planejamento nutricional, controle calórico, otimização matemática e comunicação visual:

### 6.1. Planejamento Semanal e Clonagem
- **Visão em Grade Semanal vs. Lista (`/cardapios/`):** o nutricionista pode alternar entre a lista paginada tradicional e a **Grade Semanal** (7 colunas de Segunda a Domingo, cada uma com os 3 turnos: Café, Almoço e Jantar).
- **Atalho Direto de Planejamento:** clicar em `+ Planejar` em um dia/turno vazio da grade abre a tela de cadastro já com a data e o turno preenchidos.
- **Clonagem de Semana (`MenuService.duplicar_semana`):** permite copiar todos os cardápios de uma semana inteira para outra semana de destino, escolhendo se deseja sobrescrever cardápios já existentes ou apenas preencher os vazios.

### 6.2. Montagem de Refeição e Cálculo Calórico ao Vivo
- Cada refeição (`CardapioRefeicao`) é composta por: proteína principal, proteína secundária, opção vegana, guarnição, acompanhamentos, saladas, bebidas e sobremesas.
- Conforme o nutricionista seleciona os pratos na tela de cadastro/edição, o sistema soma automaticamente as calorias (`valor_energetico_kcal`) de cada item e exibe o total calórico da refeição ao vivo.
- Também é possível salvar e reaproveitar **Refeições Pré-Programadas** para acelerar o planejamento de combinações recorrentes.

### 6.3. Catálogo de Itens Culinários & Fichas Técnicas (BOM)
- **Catálogo (`/cardapios/componentes/`):** lista paginada e filtrável por nome, categoria e status (`Ativo`/`Inativo`), com botão rápido para ativar ou desativar um prato sem perdê-lo do histórico.
- **Ficha Técnica Estruturada (`ComponenteIngredienteFormSet`):** ao criar ou editar um item culinário, o nutricionista vincula os insumos reais do estoque (`Insumo`), informando a **quantidade líquida por porção** e o **fator de correção (FC)** (relação entre peso bruto comprado e peso líquido aproveitado após descasque/limpeza). Essa ficha técnica é a base para explodir a demanda da cozinha e calcular compras.

### 6.4. Otimizador Inteligente (MILP), Artes Instagram e Calendário Acadêmico
- **Otimizador IA (MILP via PuLP) (`/cardapios/otimizador-ia/`):** resolve um problema de programação linear inteira mista para gerar automaticamente grades de 7 ou 30 dias. O algoritmo busca minimizar custo ou equilibrar variedade respeitando restrições de monotonia proteica (não repetir a mesma proteína em dias seguidos) e faixas calóricas nutricionais.
- **Artes para Instagram (`/cardapios/instagram/`):** gera automaticamente imagens gráficas (via Pillow) com o cardápio do dia formatadas para publicação nas redes sociais da universidade.
- **Calendário Acadêmico (`/administracao/calendario/`):** permite marcar dias letivos, feriados, recessos, emendas de feriado e semanas de provas (individualmente ou em lote por intervalo de datas). Essas marcações alimentam diretamente o modelo de previsão de demanda.

---

## 7. ESTOQUE & ALMOXARIFADO (`/estoque/`)

O módulo de Estoque foi reestruturado para garantir **segurança sanitária** e **rastreabilidade contábil absoluta**:

### 7.1. Cockpit Executivo e Saneamento Sanitário
- **Separação entre Capital Útil e Capital Vencido:** anteriormente, lotes vencidos continuavam somando no valor imobilizado e escondiam a falta real de insumos. Agora, `obter_resumo_kpis_almoxarifado()` separa:
  - `capital_util_reais`: valor apenas dos lotes `ATIVO` com `data_validade >= hoje`;
  - `capital_vencido_reais`: valor isolado dos lotes expirados;
  - `total_lotes_vencidos`, `total_insumos_abaixo_minimo_util`, `total_insumos_sem_saldo_util` e `total_requisicoes_pendentes`.
- **Saneamento Automático (`manage.py processar_lotes_vencidos`):** comando de manutenção com suporte a `--dry-run` (apenas simula e lista) e `--baixar-automatico` (gera baixas `SAIDA_VALIDADE` zerando lotes vencidos).

### 7.2. Catálogo, Lotes e Movimentações
- **Catálogo de Insumos (`/estoque/insumos/`):** visão paginada (20 por página) com busca por nome/SKU, filtro por categoria, saldo atual, estoque mínimo e link direto para os lotes do insumo.
- **Visão Global de Lotes (`/estoque/lotes/`):** lista paginada (25 por página) ordenada por data de validade (FEFO), com filtros de busca e status. Permite:
  - **Transferir Lote (`POST /estoque/lotes/<pk>/transferir/`):** move quantidade parcial ou total de um lote entre câmaras/locais físicos mantendo a rastreabilidade;
  - **Quarentena (`POST /estoque/lotes/<pk>/quarentena/`):** coloca um lote suspeito em quarentena (impedindo seu uso pela cozinha) ou o reativa após inspeção.
- **Entrada de Nota Fiscal (`/estoque/entradas/nova/`):** registra múltiplos itens de uma NF-e em uma única transação atômica, criando os `LoteInsumo`, atualizando o saldo do `Insumo` e recalculando o **Preço Médio Ponderado (PMP)**.
- **Perdas e Avarias (`/estoque/avarias/nova/`):** permite classificar a perda sanitária corretamente (`PERDA_AVARIA`, `SAIDA_VALIDADE` ou `SAIDA_DESCARTE_CONTAMINACAO`), debitando do lote selecionado ou automaticamente via FEFO.
- **Livro-Razão Global (`/estoque/movimentacoes/`):** histórico imutável paginado de todas as movimentações do almoxarifado com filtros por tipo/busca e **exportação CSV segura**.

### 7.3. Requisições da Cozinha, Romaneio e Inventário
- **Requisições da Cozinha (`/estoque/requisicoes/`):**
  - Gera requisições a partir de um `CardapioRefeicao` e da quantidade de comensais previstos.
  - Explode as fichas técnicas multiplicando por comensais e fator de correção.
  - Exibe diagnóstico de cobertura por insumo (quanto há em saldo válido vs. déficit).
  - **Dispensa FEFO:** ao dispensar, consome primeiro os lotes mais próximos do vencimento.
  - **Romaneio A4 (`/estoque/requisicoes/<pk>/romaneio/`):** gera folha de impressão limpa para o estoquista separar os itens fisicamente.
  - **Cancelamento Seguro:** permite cancelar requisições não dispensadas, liberando o cardápio para gerar uma nova requisição.
- **Auditoria & Inventário (`/estoque/inventario/`):**
  - Impede a abertura de dois inventários simultâneos no mesmo local (evitando erro 500 e conflito de contagem).
  - Pré-carrega os lotes ativos do local para contagem física, calcula divergências (sobras e quebras) e permite **Aprovar** (gerando ajustes contábeis no Livro-Razão) ou **Cancelar** o inventário sem travar o almoxarifado.

### 7.4. Compras & Suprimentos (`/administracao/compras/`)
- Acessível diretamente pela barra do Estoque (`PermissaoEstoqueMixin`).
- Cruza os cardápios planejados do período, a previsão de público da IA (P50/P85), as fichas técnicas e o **saldo útil vigente** (desconsiderando lotes vencidos) para calcular exatamente o que precisa ser comprado, com margem de segurança configurável e exportação para **Excel (.xlsx)** e **PDF**.

---

## 8. ADMINISTRAÇÃO, ANALYTICS & INTELIGÊNCIA ARTIFICIAL (`/administracao/`)

### 8.1. Painel Live (`/administracao/`)
- **Controle Dedicado de Turno:** ao iniciar um turno (Café, Almoço ou Jantar), a área de abertura se transforma em um painel exclusivo do turno ativo com apenas dois botões claros: **Pausar Entradas** e **Finalizar Turno**.
- **Métricas em Tempo Real (`/api/v1/administracao/live-metrics/`):**
  - Contadores de atendimentos por turno, por categoria de estudante e trocas (2ª refeição);
  - Arrecadação nas catracas, recargas na central e total de calorias servidas;
  - **Principais Motivos de Bloqueio Hoje**, **Curva Horária de Fluxo** (`TruncHour`) e **Tendência dos Últimos 7 Dias** (`MetricaConsumoRefeicao`).

### 8.2. Auditoria Global, Dossiê PDF e Saúde da IA
- **Super-Log (`/administracao/super-log/`):** consulta avançada de todas as passagens na catraca com exportação em streaming CSV.
- **Dossiê Completo do Aluno + PDF (`/administracao/alunos/<pk>/pdf/`):** reúne o histórico de acessos, calorias consumidas, total recarregado, total debitado, total estornado e gera um **PDF oficial via ReportLab**.
- **Saúde da IA & Desperdício (`/administracao/ia-saude/`):**
  - Exibe a versão do modelo LightGBM, total de amostras de treino e registros no Data Mart.
  - Permite que a equipe registre o **desperdício real em kg** dos últimos 14 turnos e solicite retreinamento com proteção por lock/cooldown no cache.
- **Previsão de Demanda (`DemandForecastingService`):** utiliza LightGBM para prever público P50 e P85 considerando dia da semana, tipo de refeição, cardápio e calendário acadêmico, validando a integridade **SHA-256** dos arquivos de modelo em disco antes de cada inferência.

---

## 9. QUALIDADE, TESTES E INFRAESTRUTURA

- **180 Testes Automatizados:** cobrem portaria, regras de catraca, créditos, estornos, importação em lote, cardápios, grade semanal, estoque FEFO, inventário, requisições, compras, analytics, PDF, auditoria imutável e deploy.
- **CI/CD no GitHub Actions (`.github/workflows/ci.yml`):** valida `manage.py check`, `makemigrations --check --dry-run` e toda a suíte `manage.py test` automaticamente a cada `push` ou `pull_request`.
- **Deploy em Produção:** preparado para **Docker**, **Render**, **PostgreSQL 16**, **Gunicorn** e **WhiteNoise**, com endpoints de saúde `/healthz/` e `/readyz/`.
