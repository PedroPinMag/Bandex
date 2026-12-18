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


---

## 10. APROFUNDAMENTO TÉCNICO E OPERACIONAL POR MÓDULO

### 10.1. Portaria & Catraca — Detalhamento de Regras, Casos de Borda e Experiência do Operador
A operação de portaria em um restaurante universitário enfrenta três problemas clássicos: **filas em horários de pico**, **leituras duplicadas acidentais** e **tentativas de fraude ou uso indevido de benefícios**. O Bandex trata cada um desses pontos com regras determinísticas no backend e feedback visual imediato no frontend:

1. **Sincronização de Turno e Bloqueio Operacional:**
   - O sistema trabalha com três turnos diários fixos: **Café da Manhã (`CAFE`)**, **Almoço (`ALMOCO`)** e **Jantar (`JANTAR`)**.
   - Apenas um turno pode estar ativo por vez. Quando o administrador abre o turno no Painel Live, o estado é persistido em `ConfiguracaoOperacional`.
   - A tela da Portaria consulta periodicamente o estado do turno. Se o turno for **pausado** pelo administrador (por exemplo, para reposição de bandejas ou limpeza), a interface da catraca bloqueia novas validações e exibe o alerta de **Entradas Pausadas**, sem perder o contexto do turno aberto.
   - Se o administrador acionar o **Bloqueio de Emergência**, todas as catracas param imediatamente de liberar passagens.

2. **Leitura de Matrícula / QR Code e Debounce de 3 Segundos:**
   - O leitor de código de barras/QR Code atua como um emulador de teclado, enviando a matrícula seguida de `Enter`.
   - Muitas vezes o estudante mantém o crachá ou celular posicionado por mais de 1 segundo sob o leitor, gerando dois envios seguidos. O frontend e a API aplicam um **debounce de 3 segundos** por matrícula na mesma catraca, evitando que a segunda leitura gere erro de "já entrou no turno" ou cobrança duplicada.
   - Além da leitura óptica, o operador pode digitar a matrícula manualmente e usar **atalhos de teclado** para agilizar o atendimento sem precisar usar o mouse.

3. **Árvore de Decisão na Validação (`/api/v1/portaria/validar/`):**
   - **Passo 1 — Turno:** verifica se há turno aberto e se as entradas não estão pausadas ou bloqueadas.
   - **Passo 2 — Cadastro:** busca o estudante pela matrícula exata. Se não existir, retorna bloqueio com mensagem clara.
   - **Passo 3 — Elegibilidade:** verifica o campo `status_elegibilidade`. Estudantes com matrícula `TRANCADO`, `INATIVO` ou `SUSPENSO` têm o acesso negado, e o motivo exato fica gravado no `LogAcessoBandejao`.
   - **Passo 4 — Unicidade e Segunda Refeição (Troca):** verifica se o estudante já possui um `LogAcessoBandejao` com `acesso_liberado=True` e `estorno__isnull=True` para a data e turno atuais. Caso já tenha entrado, o sistema aplica a regra de bloqueio de duplicidade ou registra como **2ª Refeição / Troca** conforme a política configurada.
   - **Passo 5 — Tarifa e Saldo:**
     - Se o estudante for **Bolsista / Isento**, o acesso é liberado com valor `0.00` sem alterar o saldo financeiro. A interface omite valores monetários redundantes para manter a tela limpa.
     - Se o estudante for **Geral / Pagante**, o sistema trava o registro do aluno no banco (`select_for_update`), verifica se `saldo >= tarifa_turno` e debita o valor atomicamente, criando uma `TransacaoFinanceira` do tipo `DEBITO_REFEICAO` e gravando o `LogAcessoBandejao`.

4. **Estorno Imutável na Catraca (`/api/v1/portaria/estornar/`):**
   - Caso o operador perceba que bipou o crachá errado ou liberou um aluno por engano, pode clicar em **Estornar** no histórico recente da própria tela da portaria.
   - O sistema nunca apaga o `LogAcessoBandejao` original. Em vez disso, cria um registro imutável em `EstornoAcesso` apontando para o log original, registra o operador responsável e a justificativa, e — se houve débito — devolve o valor exato ao saldo do estudante criando uma `TransacaoFinanceira` de estorno.

---

### 10.2. Central de Créditos — Fluxo Financeiro, Caixa e Gestão de Estudantes
A Central de Créditos é o ponto de atendimento presencial onde os estudantes carregam créditos, consultam extratos, resolvem pendências cadastrais e onde a equipe administrativa gerencia a base de alunos:

1. **Busca Progressiva e Cartão do Estudante:**
   - Ao digitar na barra de busca, a interface consulta `/api/v1/central/busca/` e filtra os estudantes em tempo real por matrícula ou nome.
   - Quando a busca retorna um único estudante (ou quando o atendente clica em um resultado), a tela exibe o painel completo do aluno: nome, matrícula, categoria, elegibilidade, saldo atual e botões de ação rápida para **Cartão QR** (exibição/impressão do QR Code individual), **Editar Cadastro** e **Extrato**.

2. **Recarga Presencial e Recibo Térmico:**
   - O atendente informa o valor da recarga. O backend valida que o valor é positivo, trava o estudante com `select_for_update()`, atualiza o saldo e grava uma `TransacaoFinanceira` (`tipo='RECARGA'`) com `saldo_anterior`, `saldo_posterior`, `codigo_documento` único e `operador`.
   - Imediatamente após a recarga, é possível abrir o **Recibo Térmico** (`/central/recibo/<pk>/`), formatado especificamente para impressoras térmicas de balcão (80mm), contendo os dados da universidade, matrícula, valor, saldo atualizado e identificação do caixa.

3. **Estorno Financeiro Auditável:**
   - Se uma recarga foi lançada com valor errado (por exemplo, R$ 50,00 em vez de R$ 5,00), o operador autorizado pode estornar a transação informando o motivo.
   - O sistema cria uma nova `TransacaoFinanceira` compensatória vinculada à transação original (`transacao_origem`), garantindo que o saldo seja corrigido sem apagar o histórico.

4. **Fechamento de Caixa do Operador (`/central/fechamento/`):**
   - Ao final do expediente, o atendente acessa a tela de fechamento de caixa para conferir o total de recargas recebidas, o total de estornos realizados e o saldo líquido que deve existir fisicamente no caixa.

5. **Importação em Lote (CSV/XLSX) em 2 Etapas (`/central/importar/`):**
   - No início de cada semestre letivo, a universidade precisa cadastrar ou atualizar centenas de calouros e bolsistas.
   - Na **Etapa 1**, o operador envia uma planilha `.csv` ou `.xlsx`. O `StudentBatchService` lê todas as linhas, valida os campos obrigatórios, verifica duplicidades e apresenta uma **pré-visualização** detalhada mostrando quantos alunos serão criados, quantos serão atualizados e quais linhas contêm erros de formatação.
   - Na **Etapa 2**, após conferir a pré-visualização, o operador confirma a importação e o sistema grava tudo dentro de uma transação atômica.

6. **Ações em Lote (`/central/acoes-lote/`):**
   - Permite selecionar múltiplos estudantes e alterar em massa o status de elegibilidade (por exemplo, trancar matrículas inativas ou reativar um grupo de bolsistas).

---

### 10.3. Cardápios & Nutrição — Planejamento, Fichas Técnicas, MILP e Artes
O módulo de Cardápios conecta a equipe de nutrição com a cozinha, o estoque e os estudantes:

1. **Grade Semanal e Clonagem de Semanas:**
   - A tela principal (`/cardapios/`) oferece alternância entre **Grade Semanal** e **Lista**.
   - Na Grade Semanal, o nutricionista enxerga os 7 dias da semana (Segunda a Domingo) com os 3 turnos (Café, Almoço, Jantar) em colunas alinhadas.
   - Se uma semana seguir um padrão parecido com a anterior, o botão **Clonar Semana** abre um modal onde basta informar a segunda-feira de destino; o `MenuService.duplicar_semana()` copia todas as refeições da semana de origem, respeitando a opção de sobrescrever ou preservar cardápios já planejados.

2. **Cadastro de Refeição e Cálculo Calórico:**
   - Ao planejar ou editar uma refeição, o nutricionista escolhe: proteína principal, proteína secundária, opção vegana, guarnição, acompanhamentos, saladas, bebidas e sobremesas.
   - Cada componente possui seu `valor_energetico_kcal` cadastrado. A interface soma automaticamente as calorias de todos os itens selecionados em tempo real.
   - Para agilizar o trabalho diário, o sistema permite salvar combinações frequentes como **Refeições Pré-Programadas**.

3. **Catálogo de Itens Culinários e Fichas Técnicas (BOM):**
   - Em `/cardapios/componentes/`, o nutricionista gerencia todos os pratos e preparações, podendo filtrar por categoria ou status e ativar/desativar itens com um clique.
   - Ao editar um item culinário, o `ComponenteIngredienteFormSet` permite montar a **Ficha Técnica (Bill of Materials)**, vinculando cada insumo do estoque (`Insumo`), a **quantidade líquida por porção** e o **fator de correção (FC)**.
   - O fator de correção é essencial na nutrição institucional: se uma porção leva 100g de cenoura limpa (peso líquido) e o FC da cenoura é `1.200`, o estoque precisa separar 120g de cenoura bruta (peso bruto) por comensal.

4. **Otimizador Matemático (MILP via PuLP):**
   - Em `/cardapios/otimizador-ia/`, o nutricionista pode gerar automaticamente uma grade de 7 ou 30 dias.
   - O motor usa programação linear inteira mista (**PuLP**) para combinar os componentes ativos respeitando restrições de **variedade** (evita repetir a mesma proteína em dias consecutivos), **equilíbrio calórico** e **custo estimado**.

5. **Artes para Instagram e Calendário Acadêmico:**
   - O gerador de artes (`/cardapios/instagram/`) usa a biblioteca **Pillow** para desenhar imagens prontas para redes sociais com o cardápio do dia.
   - O **Calendário Acadêmico** (`/administracao/calendario/`) permite cadastrar dias letivos, feriados, recessos, emendas e semanas de provas (inclusive aplicando um intervalo de datas em lote), informações que alimentam diretamente o modelo de previsão de demanda.

---

## 11. ESTOQUE, ALMOXARIFADO E COMPRAS — CONTROLE SANITÁRIO E CONTÁBIL

O módulo de Estoque do Bandex segue princípios rígidos de **segurança alimentar** e **contabilidade de custos**:

1. **Controle por Lote e Critério FEFO (First-Expired, First-Out):**
   - Todo insumo físico entra no almoxarifado associado a um `LoteInsumo`, que possui número de lote do fabricante, fornecedor, local físico de armazenamento (`AlmoxarifadoLocal`), data de validade, quantidade inicial, quantidade atual e custo unitário de aquisição.
   - Sempre que a cozinha solicita insumos ou ocorre uma baixa sem lote específico, o `StockEngineService` ordena os lotes `ATIVO` com saldo positivo pela **data de validade mais próxima** (`data_validade ASC`). Assim, o produto que vence antes é sempre consumido primeiro, reduzindo perdas por vencimento.

2. **Saneamento Sanitário nos KPIs:**
   - Um erro comum em sistemas de estoque é somar lotes vencidos no saldo disponível, fazendo parecer que há comida suficiente quando na verdade ela não pode ser servida.
   - O Bandex separa explicitamente nos indicadores do painel:
     - **Capital Útil Vigente:** soma apenas lotes `ATIVO` com `data_validade >= hoje`;
     - **Capital Vencido:** isola o valor financeiro dos lotes expirados;
     - **Insumos Abaixo do Mínimo Útil / Sem Saldo Útil:** calcula alertas considerando apenas o que está próprio para consumo.
   - Além disso, o comando `manage.py processar_lotes_vencidos` permite identificar lotes expirados (`--dry-run`) ou realizar a baixa automática por validade (`--baixar-automatico`).

3. **Entrada de Nota Fiscal (NF-e) e Preço Médio Ponderado:**
   - Na entrada de NF-e (`/estoque/entradas/nova/`), o almoxarife lança os itens da nota, informando fornecedor, número da nota, lote, local de alocação, quantidade, custo unitário e validade.
   - Em uma única transação atômica, o sistema cria os lotes, soma ao saldo do insumo, recalcula o **Preço Médio Ponderado (PMP)** e grava as movimentações no Livro-Razão.

4. **Transferência entre Câmaras, Quarentena e Perdas:**
   - **Transferência:** `LoteTransferirView` permite mover saldo parcial ou total de um lote entre locais (por exemplo, da Câmara de Congelados para a Área de Pré-Preparo) gerando rastreabilidade completa.
   - **Quarentena:** `LoteQuarentenaView` permite bloquear temporariamente um lote suspeito para análise sanitária, impedindo que seja dispensado para a cozinha.
   - **Perdas e Avarias:** `RegistroAvariaView` classifica a baixa em `PERDA_AVARIA` (quebra/rasgo), `SAIDA_VALIDADE` (vencimento) ou `SAIDA_DESCARTE_CONTAMINACAO` (contaminação), mantendo estatísticas precisas de desperdício.

5. **Requisições da Cozinha e Romaneio A4:**
   - A partir de um cardápio planejado e do número de comensais previstos, o `KitchenRequisitionService` explode todas as fichas técnicas e gera uma `RequisicaoProducao`.
   - Na tela de detalhe, o almoxarife vê o diagnóstico de cobertura de cada insumo (se o saldo útil cobre a demanda ou se há déficit).
   - Ao clicar em **Dispensar**, o sistema executa as baixas FEFO atomicamente.
   - O botão **Romaneio A4** gera uma folha de impressão limpa para o estoquista fazer a separação física nas prateleiras.
   - Caso uma requisição precise ser refeita antes da dispensa, ela pode ser **cancelada** de forma auditável, liberando o cardápio para uma nova requisição.

6. **Inventário Físico e Livro-Razão CSV:**
   - O inventário físico trava a abertura duplicada no mesmo local, pré-carrega os lotes ativos para contagem, calcula sobras e quebras, e permite **Aprovar** (gerando ajustes no Livro-Razão) ou **Cancelar**.
   - O **Livro-Razão Global** (`/estoque/movimentacoes/`) exibe todas as entradas, saídas, transferências e ajustes com paginação, filtros e exportação CSV protegida contra Formula Injection.

7. **Compras & Suprimentos (`/administracao/compras/`):**
   - Integrado à navegação do Estoque, o `ProcurementService` cruza os cardápios futuros, a previsão de público da IA (P50/P85), as fichas técnicas e o **saldo útil vigente** (ignorando lotes vencidos) para calcular a necessidade exata de compra com margem de segurança, exportável em **Excel (.xlsx)** e **PDF**.

---

## 12. ADMINISTRAÇÃO, ANALYTICS, IA E INFRAESTRUTURA

1. **Painel Live (`/administracao/`):**
   - Exibe um painel dedicado ao turno ativo com botões de **Pausar Entradas** e **Finalizar Turno**.
   - Atualiza métricas em tempo real via `/api/v1/administracao/live-metrics/`, incluindo: total de refeições por turno e categoria, trocas, arrecadação nas catracas, recargas na central, calorias servidas, **principais motivos de bloqueio hoje**, **curva horária de fluxo** e **tendência dos últimos 7 dias**.

2. **Dossiê do Aluno e Exportação PDF:**
   - Consolida todo o histórico de acessos, calorias consumidas, total recarregado, total debitado e total estornado de um estudante, permitindo baixar o **Dossiê Oficial em PDF** (`/administracao/alunos/<pk>/pdf/`) gerado via `ReportLab`.

3. **Inteligência Artificial (LightGBM) e Saúde da IA (`/administracao/ia-saude/`):**
   - O `DemandForecastingService` utiliza um modelo **LightGBM** treinado sobre o Data Mart (`MetricaConsumoRefeicao` + `CalendarioAcademico`) para prever o público **P50** (mediana) e **P85** (margem de segurança).
   - Antes de carregar o modelo em memória, o sistema verifica a **assinatura SHA-256** dos artefatos em disco para garantir que não houve corrupção ou adulteração.
   - No painel de **Saúde da IA**, a equipe acompanha a versão do modelo, quantidade de amostras de treino, registros no Data Mart, pode registrar o **desperdício real em kg** dos últimos 14 turnos e solicitar retreinamento com proteção por lock no cache.

4. **Auditoria Imutável, CI/CD e Qualidade:**
   - Ações administrativas críticas são registradas em `AuditEvent` (`AuditService.registrar`).
   - O projeto conta com **180 testes automatizados** cobrindo todos os módulos, esteira de **CI no GitHub Actions** (`.github/workflows/ci.yml`) e configuração pronta para produção com **Docker**, **Render**, **PostgreSQL 16**, **Gunicorn**, **WhiteNoise** e endpoints `/healthz/` e `/readyz/`.


---

## 13. CENÁRIOS OPERACIONAIS DETALHADOS E REGRAS DE VALIDAÇÃO

### 13.1. Ciclo Completo de um Dia de Operação no Restaurante Universitário
Para compreender como todos os módulos do Bandex conversam entre si, vale acompanhar o ciclo completo de um dia típico de operação:

1. **Planejamento Prévio (Semana Anterior):**
   - A equipe de nutrição acessa `/cardapios/?visao=grade` e planeja os três turnos (Café da Manhã, Almoço e Jantar) para cada dia da semana, ou utiliza o botão **Clonar Semana** para replicar uma grade já validada.
   - Caso queira otimizar variedade e custo, aciona o **Otimizador IA (MILP)** em `/cardapios/otimizador-ia/`, definindo o horizonte (7 ou 30 dias) e as metas calóricas.
   - O setor de compras acessa `/administracao/compras/` (também acessível pela barra do Estoque). O `ProcurementService` consulta o `DemandForecastingService` (LightGBM) para obter a previsão de comensais (**P50** e **P85**) de cada dia e turno, cruza com as fichas técnicas (`ComponenteIngrediente`) de cada prato planejado, desconta apenas o **saldo útil vigente** em estoque (ignorando lotes vencidos) e gera a lista de compras em Excel ou PDF.

2. **Recebimento de Mercadorias (Manhã):**
   - Os caminhões dos fornecedores chegam ao almoxarifado com as Notas Fiscais.
   - O estoquista acessa `/estoque/entradas/nova/`, seleciona o fornecedor, informa o número da NF-e e adiciona os itens recebidos.
   - Para cada item, informa o **número do lote do fabricante**, o **local físico de alocação** (ex.: Câmara Frigorífica de Congelados, Câmara de Resfriados, Despensa Seca Central), a **quantidade**, o **custo unitário** e a **data de validade**.
   - Ao salvar, o `StockEngineService` cria os registros em `LoteInsumo`, atualiza o saldo total do `Insumo`, recalcula o **Preço Médio Ponderado (PMP)** e grava as entradas no `MovimentacaoEstoque` (Livro-Razão imutável).

3. **Separação para a Cozinha (Pré-Turno):**
   - Antes do início do preparo, o almoxarife ou nutricionista acessa `/estoque/requisicoes/` e gera a `RequisicaoProducao` vinculada ao cardápio do turno e ao número de comensais previstos.
   - O sistema explode todas as fichas técnicas, aplicando o **fator de correção (FC)** de cada ingrediente, e mostra o diagnóstico de cobertura.
   - O estoquista imprime o **Romaneio A4** (`/estoque/requisicoes/<pk>/romaneio/`) para separar os sacos e caixas nas prateleiras e câmaras.
   - Ao clicar em **Dispensar**, o motor **FEFO** consome automaticamente os lotes com validade mais próxima, garantindo que nada fique esquecido no fundo da câmara até vencer.

4. **Divulgação aos Estudantes:**
   - Os estudantes acessam `/cardapio/` (página pública sem necessidade de login) para conferir o cardápio da semana e as calorias de cada refeição.
   - A equipe de comunicação gera as imagens prontas em `/cardapios/instagram/` e publica nos canais oficiais da universidade.

5. **Atendimento na Central de Créditos:**
   - Antes de ir para a fila do refeitório, estudantes que precisam carregar créditos passam na Central (`/central/`).
   - O atendente digita os primeiros dígitos da matrícula; a busca progressiva localiza o aluno instantaneamente.
   - O atendente lança a recarga, entrega o **Recibo Térmico** impresso e o saldo já fica disponível no mesmo milissegundo para a catraca.

6. **Abertura do Turno e Operação na Portaria:**
   - O administrador acessa o Painel Live (`/administracao/`) e clica para iniciar o turno (por exemplo, **Almoço**).
   - Imediatamente, a tela de abertura se transforma no painel de controle do turno ativo com os botões **Pausar Entradas** e **Finalizar Turno**.
   - Na portaria (`/portaria/`), todas as catracas sincronizam automaticamente para o turno **Almoço**.
   - Os estudantes aproximam o QR Code do cartão ou informam a matrícula. O sistema aplica o debounce de 3 segundos, valida elegibilidade, verifica unicidade no turno, debita a tarifa (se pagante) ou libera gratuitamente (se bolsista/isento) e registra tudo no `LogAcessoBandejao`.
   - Se algum aluno passar por engano, o operador utiliza o **Estorno Imutável** na própria tela da portaria.

7. **Monitoramento ao Vivo e Encerramento:**
   - Durante todo o turno, a gestão acompanha no Painel Live o fluxo por hora (`curva_horaria`), a divisão por categoria, a arrecadação nas catracas, as recargas na central e os principais motivos de bloqueio.
   - Ao final do expediente, o operador da Central faz o **Fechamento de Caixa** (`/central/fechamento/`), o administrador clica em **Finalizar Turno** no Painel Live e a equipe da cozinha registra o **desperdício real em kg** no painel **Saúde da IA** (`/administracao/ia-saude/`), alimentando o ciclo contínuo de aprendizado do modelo de previsão.

---

### 13.2. Explicação Detalhada das Regras de Negócio Críticas

#### Regra 1: Por que `ImmutableLedgerModel` nunca permite `UPDATE` ou `DELETE`?
Em qualquer operação que envolve dinheiro público, subsídio estudantil ou controle sanitário de alimentos, a rastreabilidade precisa ser à prova de falhas e fraudes. Se fosse possível editar uma `TransacaoFinanceira` ou apagar um `LogAcessoBandejao`, seria impossível auditar divergências de caixa no fim do mês. Por isso, o `ImmutableLedgerModel` sobrescreve `save()` e `delete()` em Python: se `self.pk` já existe no banco durante um `save()`, ou se `delete()` for chamado, uma exceção `ValidationError` é disparada antes mesmo de tocar o banco de dados. Toda correção exige um lançamento compensatório explícito (estorno ou ajuste de inventário).

#### Regra 2: Como funciona o Cálculo de Preço Médio Ponderado (PMP)?
Quando um insumo já possui saldo em estoque com um custo médio anterior e recebe uma nova entrada de NF-e com outro preço unitário, o sistema não simplesmente substitui o preço antigo pelo novo (o que distorceria o custo das receitas). Ele calcula a média ponderada:
- `Valor Total Anterior = Estoque Anterior × Custo Médio Anterior`
- `Valor da Nova Entrada = Quantidade Entrante × Custo Unitário da NF`
- `Novo Custo Médio = (Valor Total Anterior + Valor da Nova Entrada) / (Estoque Anterior + Quantidade Entrante)`
Esse cálculo garante que o custo por porção nas fichas técnicas e a avaliação financeira do almoxarifado reflitam fielmente a realidade econômica.

#### Regra 3: Como funciona o Fator de Correção (FC) nas Fichas Técnicas?
Na gastronomia e nutrição institucional, o alimento comprado (Peso Bruto) raramente é 100% aproveitado no prato final (Peso Líquido) devido a cascas, sementes, ossos, aparas e degelo. O Fator de Correção (`FC = Peso Bruto / Peso Líquido`) corrige essa perda. Quando uma receita pede `0.100 kg` líquidos de batata por aluno e o `FC` cadastrado é `1.150`, o sistema multiplica `0.100 × 1.150 = 0.115 kg` brutos por aluno. Para 1.000 alunos, a requisição da cozinha e o cálculo de compras solicitarão `115 kg` de batata, evitando que falte comida no meio do turno.

#### Regra 4: Como o Saneamento Sanitário protege o Cardápio e as Compras?
Em sistemas tradicionais, se existem 50 kg de carne no freezer, mas 30 kg venceram ontem, o sistema continua dizendo que há 50 kg em estoque. Isso gera dois desastres: o comprador não compra carne nova achando que tem estoque, e a cozinha descobre na hora do preparo que não pode usar os 30 kg vencidos. No Bandex, `obter_resumo_kpis_almoxarifado()` e `ProcurementService.calcular_ordem_compras()` filtram estritamente `status=ATIVO` e `data_validade__gte=hoje` para calcular o **saldo útil vigente**. Os 30 kg vencidos são isolados em `capital_vencido_reais` e tratados pelo comando `processar_lotes_vencidos` ou pela tela de perdas/avarias.

#### Regra 5: Como funciona a Proteção de Inventário Aberto?
Durante a contagem física de um local (por exemplo, a Despensa Seca Central), não se pode permitir que outros operadores fiquem dando entrada ou saída de mercadorias naquele mesmo local, pois a contagem ficaria inconsistente. O `StockEngineService` verifica `_verificar_local_em_inventario(local_id)` antes de qualquer movimentação. Além disso, `InventarioEstoqueListView` impede a abertura de um segundo inventário no mesmo local caso já exista um `ABERTO` ou `CONCILIADO`, e oferece o botão **Cancelar Inventário** para que um inventário aberto por engano nunca trave o almoxarifado permanentemente.

#### Regra 6: Como funciona a Previsão P50 vs P85 na Inteligência Artificial?
O modelo LightGBM treinado no Bandex não entrega apenas um número único, mas sim dois quantis estratégicos:
- **P50 (Mediana):** representa o volume mais provável de comensais naquele dia e turno, considerando dia da semana, tipo de refeição, cardápio (proteína principal) e calendário acadêmico (se é dia letivo, véspera de feriado, recesso ou semana de provas).
- **P85 (Percentil 85):** representa um teto conservador com margem de segurança estatística. É usado no planejamento de produção e compras para reduzir o risco de faltar refeição em dias de pico inesperado, sem gerar o desperdício excessivo de uma estimativa empírica exagerada.

#### Regra 7: Como o Sistema Garante Integridade dos Modelos de IA em Disco?
Arquivos binários ou de texto de modelos de Machine Learning podem ser corrompidos em transferências ou deploys. Antes de carregar o modelo em memória, o `DemandForecastingService` calcula o hash **SHA-256** dos artefatos em `core/ai_models/` e compara com o manifesto esperado. Se houver divergência, registra erro crítico no log e impede inferência corrompida.

#### Regra 8: Como o Tema Claro/Escuro e a Responsividade Funcionam?
A alternância de tema fica centralizada na barra de navegação superior (`base.html`), persistindo a preferência do usuário no `localStorage` do navegador e aplicando a classe `dark` no elemento raiz `<html>` antes da renderização para evitar *flash* de tela clara. Todas as telas utilizam classes utilitárias do Tailwind CSS com variantes `dark:` consistentes, tabelas com `overflow-x-auto` apenas quando necessário, barras de navegação com `flex-wrap` ou menus agrupados (`Sistema & Cadastros ▾` na Administração) e diretiva `[x-cloak]` para evitar que modais e dropdowns do Alpine.js pisquem durante o carregamento da página.

#### Regra 9: Como Funciona a Segurança contra Abusos e Ataques Comuns?
- **Força Bruta no Login:** `BandexLoginView` limita a 10 tentativas falhas por IP a cada 5 minutos, retornando HTTP 429.
- **CSRF e Sessão:** todas as requisições `POST` exigem token CSRF válido; cookies de sessão e CSRF seguem configuração segura em produção.
- **SQL Injection:** todas as consultas utilizam o ORM do Django com parâmetros vinculados (`QuerySet`), sem concatenação manual de SQL.
- **Formula Injection (CSV):** exportações CSV prefixam com apóstrofo qualquer campo iniciado por `=`, `+`, `-`, `@`, `\t` ou `\r`.
- **Vazamento de Stack Trace:** em produção (`DJANGO_DEBUG=False`), exceções internas são registradas via `logger.exception` nos logs estruturados do servidor, enquanto o usuário recebe mensagens amigáveis sem expor caminhos internos ou credenciais.

---

## 14. DETALHAMENTO DE TELAS, EXPERIÊNCIA DO USUÁRIO E FLUXOS DE NAVEGAÇÃO

### 14.1. Barra de Navegação Global e Sub-navegações Modulares
Cada módulo principal do Bandex possui sua própria identidade cromática e sub-navegação dedicada:
- **Portal (`/`):** visão geral com status do RU em tempo real e cartões de acesso rápido conforme as permissões do usuário.
- **Portaria (`/portaria/`):** foco total em leitura rápida, contraste alto para indicar `LIBERADO` (verde) vs `BLOQUEADO` (vermelho), histórico recente com botão de estorno e atalhos de teclado.
- **Central de Créditos (`/central/`):** foco em atendimento ágil ao estudante, busca progressiva que transiciona para o cartão completo do aluno, modais de recarga/estorno e impressão térmica.
- **Cardápios (`/cardapios/`):** cor de destaque esmeralda; sub-navegação com `Calendário & Calorias`, `Planejar Refeição`, `Otimizador Inteligência Artificial`, `Artes Instagram` e `Itens Culinários`.
- **Estoque (`/estoque/`):** cor de destaque âmbar; sub-navegação com `Painel Geral`, `Catálogo`, `Lotes`, `Entrada de NF-e`, `Requisições da Cozinha`, `Registrar Avaria`, `Auditoria & Inventário` e `Compras`.
- **Administração (`/administracao/`):** cor de destaque roxa; barra compacta em linha única com ações principais (`Painel Live`, `Auditoria`, `Alunos & Cotas`) e menu dropdown `Sistema & Cadastros ▾` (`Operadores & Permissões`, `Pontos de Entrada & Catracas`, `Calendário Acadêmico`, `Saúde da IA & Desperdício`).

### 14.2. Paginação Universal e Feedback Visual
- Todas as listagens extensas (estudantes, cardápios, itens culinários, insumos, lotes, movimentações, auditoria) utilizam paginação padronizada (`_pagination.html`), evitando carregamento lento de milhares de linhas no navegador.
- Ações do usuário recebem feedback via sistema de notificações/toasts (`bandex_ui.js`) e modais acessíveis, substituindo caixas de diálogo nativas do navegador (`alert`/`confirm`).

### 14.3. Infraestrutura de Deploy, Saúde e Observabilidade
- **Healthchecks:** `/healthz/` (liveness — responde rápido confirmando que o processo WSGI está vivo) e `/readyz/` (readiness — testa conexão real com o banco de dados antes de liberar tráfego no load balancer).
- **Logging Estruturado:** configurado em `bandex/settings.py` com timestamp, nível, módulo e mensagem para facilitar diagnóstico em containers Docker e plataformas como Render.
- **Cache em Memória (`LocMemCache`):** configurado por padrão para acelerar endpoints públicos (cardápio da semana) e locks operacionais (cooldown de retreinamento de IA).
- **Esteira CI/CD:** `.github/workflows/ci.yml` executa automaticamente `manage.py check`, `makemigrations --check --dry-run` e todos os **180 testes automatizados** a cada alteração no repositório.


---

## 15. DETALHAMENTO COMPLETO DE APIS, RELATÓRIOS E INTEGRAÇÕES INTERNAS

### 15.1. APIs REST / JSON Internas e Públicas
O Bandex combina renderização server-side (Django Templates) com endpoints JSON especializados para interatividade em tempo real sem recarregar a página:

1. **API Pública do Cardápio Semanal (`/api/v1/publico/cardapio-semana/`):**
   - Método `GET`, aberta ao público (sem autenticação).
   - Retorna a grade semanal estruturada por data e turno (`CAFE`, `ALMOCO`, `JANTAR`), contendo os nomes dos pratos, ingredientes descritivos e calorias totais.
   - Utiliza cache em memória (`LocMemCache`) para responder em poucos milissegundos mesmo sob alto tráfego simultâneo.

2. **APIs da Portaria (`/api/v1/portaria/validar/`, `/api/v1/portaria/status/`, `/api/v1/portaria/estornar/`):**
   - `validar`: recebe `matricula` (ou QR Code) e `ponto_entrada_id`, executa toda a árvore de decisão (turno aberto, não pausado, não bloqueado, elegibilidade ativa, unicidade/troca, saldo suficiente), debita atomicamente e retorna JSON com `liberado` (`true`/`false`), `mensagem`, `categoria`, `saldo_restante` (omitido para isentos) e `log_id`.
   - `status`: retorna o turno atualmente aberto, se está pausado ou bloqueado, e os contadores resumidos do turno para sincronização automática da tela da catraca.
   - `estornar`: recebe `log_id` e `motivo`, cria `EstornoAcesso` imutável e devolve o crédito ao estudante quando aplicável.

3. **APIs da Central de Créditos (`/api/v1/central/busca/`, `/api/v1/central/consulta/<matricula>/`, `/api/v1/central/recarga/`, `/api/v1/central/estorno/`):**
   - `busca`: recebe parâmetro `q` e retorna lista de estudantes compatíveis por matrícula ou nome para alimentar a busca progressiva.
   - `consulta`: retorna os dados completos de um estudante específico, incluindo saldo e últimas transações.
   - `recarga`: recebe `estudante_id` e `valor`, valida valor positivo, executa `select_for_update()`, credita o saldo e retorna o ID da transação para impressão imediata do recibo térmico.
   - `estorno`: recebe `transacao_id` e `motivo`, cria transação compensatória auditável e atualiza o saldo.

4. **APIs do Estoque (`/api/v1/estoque/insumos/busca/`, `/api/v1/estoque/lotes/busca/`):**
   - `insumos/busca`: autocomplete rápido de insumos ativos por nome ou SKU, retornando unidade base, custo unitário e estoque atual.
   - `lotes/busca`: autocomplete de lotes ativos com saldo positivo, filtrável por `insumo_id` ou texto, ordenados por validade (FEFO).

5. **APIs de Administração & Compras (`/api/v1/administracao/live-metrics/`, `/api/v1/administracao/compras/calcular/`, `/api/v1/administracao/compras/atualizar-estoque/`):**
   - `live-metrics`: alimenta os cards e gráficos do Painel Live (totais por turno, por categoria, trocas, arrecadação, recargas, calorias, `top_motivos_bloqueio`, `curva_horaria` e `tendencia_7_dias`).
   - `compras/calcular`: executa o `ProcurementService` para o período selecionado, retornando a necessidade de compra item a item, déficit e custo estimado.
   - `compras/atualizar-estoque`: permite ajuste rápido de conferência física diretamente na tela de compras.

---

### 15.2. Relatórios, Exportações e Documentos Impressos
O sistema gera documentos em quatro formatos distintos para atender às necessidades operacionais, contábeis e gerenciais:

1. **PDF Institucional via ReportLab:**
   - **Dossiê do Estudante (`/administracao/alunos/<pk>/pdf/`):** gerado pelo `ReportPDFService`, contém cabeçalho institucional, dados cadastrais do aluno, categoria, elegibilidade, saldo atual, resumo financeiro (`total_recarregado`, `total_debitado`, `total_estornado`) e tabela com os últimos acessos registrados na catraca.
   - **Ordem de Compras em PDF (`/administracao/compras/exportar/pdf/`):** lista consolidada de insumos a comprar, quantidades líquidas/brutas, unidades e custos estimados.

2. **Planilhas Excel (.xlsx) via OpenPyXL:**
   - **Ordem de Compras em Excel (`/administracao/compras/exportar/excel/`):** planilha formatada para envio ao setor de licitações ou fornecedores.
   - **Importação de Estudantes (`/central/importar/`):** leitura de planilhas `.xlsx` e `.csv` com validação prévia antes da gravação.

3. **Arquivos CSV Seguros (Streaming & Proteção contra Formula Injection):**
   - **Super-Log de Auditoria (`/administracao/super-log/?export=csv`):** exportação em streaming (`StreamingHttpResponse`) para suportar dezenas de milhares de registros sem estourar a memória RAM do servidor.
   - **Livro-Razão de Estoque (`/estoque/movimentacoes/?export=csv`):** exportação paginada/filtrada com sanitização automática de células iniciadas por `=`, `+`, `-`, `@`, `\t` ou `\r`.

4. **Impressões Operacionais (HTML Print-Ready):**
   - **Recibo Térmico de Recarga (`/central/recibo/<pk>/`):** layout compacto otimizado para bobina térmica de 80mm.
   - **Romaneio de Separação da Cozinha (`/estoque/requisicoes/<pk>/romaneio/`):** folha A4 limpa com checkboxes de conferência para o estoquista separar os ingredientes nas câmaras e prateleiras.

---

## 16. REFERÊNCIA EXPLICATIVA DE COMPONENTES INTERNOS DO SISTEMA

Esta seção detalha cada modelo de banco de dados, serviço de negócio, view, formulário e suíte de testes que compõem o Bandex.

### 16.1. Modelos de Dados e Suas Responsabilidades (core/models.py)

#### Modelo _ImmutableLedgerQuerySet
Entidade de domínio do sistema Bandex.

- Comportamento update(): método/propriedade de regra de negócio ou representação.
- Comportamento delete(): método/propriedade de regra de negócio ou representação.

#### Modelo _ImmutableLedgerManager
Entidade de domínio do sistema Bandex.

- Comportamento bulk_update(): método/propriedade de regra de negócio ou representação.

#### Modelo ImmutableLedgerModel
Entidade de domínio do sistema Bandex.

- Atributo objects: armazena/define _ImmutableLedgerManager().
- Comportamento save(): método/propriedade de regra de negócio ou representação.
- Comportamento delete(): método/propriedade de regra de negócio ou representação.

#### Modelo PerfilFuncionario
Extensão do usuário para controle de permissões por módulo:
- Entrada no Bandejão (Catracas)
- Central de Créditos e Manutenção
- Administração & BI

- Atributo user: armazena/define models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='perfil_funcio.
- Atributo nome_completo: armazena/define models.CharField(max_length=150).
- Atributo pode_acessar_catraca: armazena/define models.BooleanField(default=False, verbose_name='Acesso à Entrada do Bandejão (Catracas)', help_text.
- Atributo pode_acessar_central: armazena/define models.BooleanField(default=False, verbose_name='Acesso à Central de Créditos', help_text='Permite c.
- Atributo pode_acessar_admin: armazena/define models.BooleanField(default=False, verbose_name='Acesso à Administração & BI', help_text='Permite ge.
- Atributo pode_acessar_cardapios: armazena/define models.BooleanField(default=False, verbose_name='Acesso a Cardápios & Nutrição', help_text='Permite .
- Atributo pode_acessar_estoque: armazena/define models.BooleanField(default=False, verbose_name='Acesso ao Estoque & Almoxarifado', help_text='Permi.
- Atributo ativo: armazena/define models.BooleanField(default=True).
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo Estudante
Representa o estudante cadastrado no sistema Bandex.
A matrícula é rigorosamente tratada como string para garantir que '1' != '00000000001'.

- Atributo matricula: armazena/define models.CharField(max_length=11, unique=True, db_index=True, validators=[validar_matricula_estrita], .
- Atributo nome_completo: armazena/define models.CharField(max_length=200, db_index=True).
- Atributo pronome: armazena/define models.CharField(max_length=40, default='Ele/Dele', blank=True, help_text='Ex: Ele/Dele, Ela/Dela, E.
- Atributo foto: armazena/define models.ImageField(upload_to=estudante_foto_upload_to, null=True, blank=True, help_text='Foto captura.
- Atributo categoria: armazena/define models.CharField(max_length=20, choices=CategoriaEstudante.choices, default=CategoriaEstudante.GERAL.
- Atributo status_elegibilidade: armazena/define models.CharField(max_length=20, choices=StatusElegibilidade.choices, default=StatusElegibilidade.ATI.
- Atributo motivo_inelegibilidade: armazena/define models.CharField(max_length=255, blank=True, default='', help_text='Detalhamento complementar se sta.
- Atributo saldo: armazena/define models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'), validators=[MinValueVa.
- Atributo permite_dois_almocos_por_janta: armazena/define models.BooleanField(default=False, help_text='Autorização para retirar 2 almoços no mesmo dia em tro.
- Atributo permite_duas_jantas_por_almoco: armazena/define models.BooleanField(default=False, help_text='Autorização para retirar 2 jantares no mesmo dia em tr.
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Atributo atualizado_em: armazena/define models.DateTimeField(auto_now=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento save(): método/propriedade de regra de negócio ou representação.
- Comportamento is_isento(): método/propriedade de regra de negócio ou representação.
- Comportamento is_elegivel(): método/propriedade de regra de negócio ou representação.

#### Modelo PontoDeEntrada
Entidade de domínio do sistema Bandex.

- Atributo codigo: armazena/define models.SlugField(max_length=30, unique=True, help_text='Identificador único (ex: catraca-01, entrada.
- Atributo nome: armazena/define models.CharField(max_length=100, help_text='Nome descritivo (ex: Catraca 01 - Principal).').
- Atributo ativo: armazena/define models.BooleanField(default=True).
- Atributo ultimo_evento_id: armazena/define models.BigIntegerField(default=0).
- Atributo ultimo_evento_payload: armazena/define models.JSONField(default=dict, blank=True).
- Atributo ultimo_evento_em: armazena/define models.DateTimeField(null=True, blank=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo ConfiguracaoOperacional
Entidade de domínio do sistema Bandex.

- Atributo id: armazena/define models.PositiveSmallIntegerField(primary_key=True, default=1).
- Atributo cafe_aberto: armazena/define models.BooleanField(default=False).
- Atributo almoco_aberto: armazena/define models.BooleanField(default=False).
- Atributo jantar_aberto: armazena/define models.BooleanField(default=False).
- Atributo bloqueio_emergencia: armazena/define models.BooleanField(default=False, help_text='Se True, bloqueia todas as catracas imediatamente inde.
- Atributo atualizado_em: armazena/define models.DateTimeField(auto_now=True).
- Atributo atualizado_por: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento get_refeicao_ativa(): método/propriedade de regra de negócio ou representação.

#### Modelo ComponenteCardapio
Entidade de domínio do sistema Bandex.

- Atributo nome: armazena/define models.CharField(max_length=120).
- Atributo tipo: armazena/define models.CharField(max_length=30, choices=TipoComponenteCardapio.choices, db_index=True).
- Atributo categoria_proteica: armazena/define models.CharField(max_length=50, blank=True, default='', db_index=True, help_text='Taxonomia da prote.
- Atributo metodo_cocao: armazena/define models.CharField(max_length=50, blank=True, default='', help_text='Método culinário principal (ex: G.
- Atributo valor_energetico_kcal: armazena/define models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(Decimal('0.00'))],.
- Atributo ingredientes: armazena/define models.TextField(blank=True, default='', verbose_name='Ingredientes por Porção', help_text='Ingredie.
- Atributo vezes_utilizado: armazena/define models.PositiveIntegerField(default=0).
- Atributo ultima_utilizacao: armazena/define models.DateField(null=True, blank=True).
- Atributo ativo: armazena/define models.BooleanField(default=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo Insumo
Representa a matéria-prima adquirida junto aos fornecedores institucionais.
Contém os coeficientes fundamentais de engenharia de alimentos e estoque.

- Atributo codigo_sku: armazena/define models.CharField(max_length=60, unique=True, db_index=True).
- Atributo nome: armazena/define models.CharField(max_length=150, unique=True, db_index=True).
- Atributo categoria: armazena/define models.CharField(max_length=50, choices=CategoriaInsumo.choices, default=CategoriaInsumo.OUTROS, db_.
- Atributo unidade_base: armazena/define models.CharField(max_length=10, choices=UnidadeBaseInsumo.choices, default=UnidadeBaseInsumo.KG).
- Atributo fator_correcao: armazena/define models.DecimalField(max_digits=6, decimal_places=3, default=Decimal('1.000'), validators=[MinValueVa.
- Atributo fator_coccao: armazena/define models.DecimalField(max_digits=6, decimal_places=3, default=Decimal('1.000'), validators=[MinValueVa.
- Atributo custo_unitario: armazena/define models.DecimalField(max_digits=10, decimal_places=4, default=Decimal('0.0000'), validators=[MinValue.
- Atributo estoque_atual: armazena/define models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'), validators=[MinValueV.
- Atributo estoque_minimo: armazena/define models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'), validators=[MinValueV.
- Atributo lead_time_dias: armazena/define models.PositiveSmallIntegerField(default=3, help_text='Tempo médio de reposição pelo fornecedor em d.
- Atributo ativo: armazena/define models.BooleanField(default=True).
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Atributo atualizado_em: armazena/define models.DateTimeField(auto_now=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento is_abaixo_estoque_minimo(): método/propriedade de regra de negócio ou representação.
- Comportamento preco_medio_ponderado(): método/propriedade de regra de negócio ou representação.
- Comportamento preco_medio_ponderado(): método/propriedade de regra de negócio ou representação.

#### Modelo ComponenteIngrediente
Ficha Técnica de Preparação (FTP): Vincula cada prato (ComponenteCardapio)
aos seus insumos constituintes com porções unitárias estritas por comensal.

- Atributo componente: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.CASCADE, related_name='itens_ficha_tecnica').
- Atributo insumo: armazena/define models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name='utilizado_em_componentes').
- Atributo quantidade_liquida_porcao: armazena/define models.DecimalField(max_digits=9, decimal_places=4, validators=[MinValueValidator(Decimal('0.0001')).
- Atributo quantidade_bruta_porcao: armazena/define models.DecimalField(max_digits=9, decimal_places=4, validators=[MinValueValidator(Decimal('0.0001')).
- Atributo descricao_original: armazena/define models.CharField(max_length=200, blank=True, default='', help_text='Texto original da receita (ex: 6.
- Comportamento save(): método/propriedade de regra de negócio ou representação.
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo CalendarioAcademico
Dimensão Temporal Universitária: Alimenta o modelo de Machine Learning com
as variáveis exógenas mais correlacionadas com a presença no Restaurante Universitário.

- Atributo data: armazena/define models.DateField(primary_key=True).
- Atributo is_letivo: armazena/define models.BooleanField(default=True, db_index=True).
- Atributo semana_semestre: armazena/define models.PositiveSmallIntegerField(default=1, help_text='Número da semana no período letivo (1 a 18). .
- Atributo is_semana_provas: armazena/define models.BooleanField(default=False, db_index=True).
- Atributo is_recesso: armazena/define models.BooleanField(default=False).
- Atributo is_feriado: armazena/define models.BooleanField(default=False).
- Atributo is_emenda_feriado: armazena/define models.BooleanField(default=False, help_text='Emenda ou ponte de feriado.').
- Atributo descricao_evento: armazena/define models.CharField(max_length=150, blank=True, default='').
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo MetricaConsumoRefeicao
Data Mart / Tabela Analítica de Rollup Diário:
Armazena o consolidado fechado de cada turno. Elimina a necessidade
de scanear milhões de linhas em LogAcessoBandejao para inferência da IA.

- Atributo data_refeicao: armazena/define models.DateField(db_index=True).
- Atributo tipo_refeicao: armazena/define models.CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True).
- Atributo cardapio: armazena/define models.ForeignKey('CardapioRefeicao', on_delete=models.SET_NULL, null=True, blank=True, related_name.
- Atributo hash_cardapio: armazena/define models.CharField(max_length=64, blank=True, default='', db_index=True).
- Atributo categoria_proteina_principal: armazena/define models.CharField(max_length=50, blank=True, default='', db_index=True).
- Atributo total_checkins: armazena/define models.PositiveIntegerField(default=0).
- Atributo total_bolsistas: armazena/define models.PositiveIntegerField(default=0).
- Atributo total_pagantes: armazena/define models.PositiveIntegerField(default=0).
- Atributo desperdicio_total_kg: armazena/define models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00')).
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo CardapioRefeicao
Cardápio servido em uma data e turno específicos.
O cálculo energético faz a média entre as proteínas disponíveis (principal + secundária opcional + opção vegana),
pois o estudante consome apenas uma das opções proteicas.

- Atributo data_refeicao: armazena/define models.DateField(db_index=True).
- Atributo tipo_refeicao: armazena/define models.CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True).
- Atributo proteina_principal: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_protein.
- Atributo proteina_secundaria: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.SET_NULL, null=True, blank=True, related_name.
- Atributo opcao_vegana: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_vegano'.
- Atributo guarnicao: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_guarnic.
- Atributo bebida: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, null=True, blank=True, related_name=.
- Atributo fruta: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, null=True, blank=True, related_name=.
- Atributo acompanhamentos: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='cardapios_acompanhamentos', blank=True).
- Atributo saladas: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='cardapios_saladas', blank=True).
- Atributo bebidas: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='cardapios_bebidas', blank=True).
- Atributo sobremesas: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='cardapios_sobremesas', blank=True).
- Atributo calorias_totais: armazena/define models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'), help_text='Cálculo caló.
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento calcular_calorias_totais(): método/propriedade de regra de negócio ou representação.
- Comportamento gerar_snapshot_json(): método/propriedade de regra de negócio ou representação.

#### Modelo RefeicaoPreProgramada
Refeição pré-programada (modelo/template) com composição de pratos pronta.
Permite copiar e aplicar instantaneamente para qualquer data e turno sem redigitar.

- Atributo nome: armazena/define models.CharField(max_length=150, unique=True, help_text='Nome da refeição pré-programada (ex: Feijoa.
- Atributo descricao: armazena/define models.TextField(blank=True, default='', help_text='Observações ou detalhes do modelo.').
- Atributo tipo_refeicao_padrao: armazena/define models.CharField(max_length=20, choices=TipoRefeicao.choices, default=TipoRefeicao.ALMOCO, help_text.
- Atributo proteina_principal: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='modelos_como_proteina'.
- Atributo proteina_secundaria: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.SET_NULL, null=True, blank=True, related_name.
- Atributo opcao_vegana: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='modelos_como_vegano', .
- Atributo guarnicao: armazena/define models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='modelos_como_guarnicao.
- Atributo acompanhamentos: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='modelos_acompanhamentos', blank=True).
- Atributo saladas: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='modelos_saladas', blank=True).
- Atributo bebidas: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='modelos_bebidas', blank=True).
- Atributo sobremesas: armazena/define models.ManyToManyField(ComponenteCardapio, related_name='modelos_sobremesas', blank=True).
- Atributo ativo: armazena/define models.BooleanField(default=True).
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Atributo atualizado_em: armazena/define models.DateTimeField(auto_now=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento calcular_calorias_totais(): método/propriedade de regra de negócio ou representação.
- Comportamento to_dict(): método/propriedade de regra de negócio ou representação.

#### Modelo LogAcessoBandejao
Entidade de domínio do sistema Bandex.

- Atributo objects: armazena/define _ImmutableLedgerManager().
- Atributo data_hora: armazena/define models.DateTimeField(default=timezone.now, db_index=True).
- Atributo data_referencia: armazena/define models.DateField(db_index=True).
- Atributo matricula_lida: armazena/define models.CharField(max_length=30, db_index=True).
- Atributo estudante: armazena/define models.ForeignKey(Estudante, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_ac.
- Atributo nome_estudante_snapshot: armazena/define models.CharField(max_length=200, blank=True, default='').
- Atributo categoria_estudante_snapshot: armazena/define models.CharField(max_length=20, blank=True, default='').
- Atributo ponto_entrada: armazena/define models.ForeignKey(PontoDeEntrada, on_delete=models.SET_NULL, null=True, blank=True, related_name='lo.
- Atributo operador: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True).
- Atributo tipo_refeicao: armazena/define models.CharField(max_length=20, db_index=True).
- Atributo acesso_liberado: armazena/define models.BooleanField(db_index=True).
- Atributo codigo_decisao: armazena/define models.CharField(max_length=60, choices=MotivoDecisaoAcesso.choices, db_index=True).
- Atributo mensagem_decisao: armazena/define models.CharField(max_length=255).
- Atributo numero_entrada_no_turno: armazena/define models.PositiveSmallIntegerField(default=0, help_text='0 se negado, 1 para refeição normal, 2 para r.
- Atributo foi_refeicao_troca: armazena/define models.BooleanField(default=False, db_index=True).
- Atributo tipo_troca: armazena/define models.CharField(max_length=40, choices=TipoTrocaRefeicao.choices, default=TipoTrocaRefeicao.NENHUMA.
- Atributo valor_debitado: armazena/define models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'), validators=[MinValueVa.
- Atributo saldo_anterior_snapshot: armazena/define models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True).
- Atributo saldo_posterior_snapshot: armazena/define models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True).
- Atributo cardapio: armazena/define models.ForeignKey(CardapioRefeicao, on_delete=models.SET_NULL, null=True, blank=True, related_name='.
- Atributo calorias_consumidas: armazena/define models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'), help_text='0.00 se nega.
- Atributo cardapio_snapshot: armazena/define models.JSONField(null=True, blank=True, help_text='Snapshot detalhado da refeição consumida SOMENTE .
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo TransacaoFinanceira
Entidade de domínio do sistema Bandex.

- Atributo objects: armazena/define _ImmutableLedgerManager().
- Atributo estudante: armazena/define models.ForeignKey(Estudante, on_delete=models.PROTECT, related_name='transacoes').
- Atributo tipo: armazena/define models.CharField(max_length=20, choices=TipoTransacao.choices).
- Atributo valor: armazena/define models.DecimalField(max_digits=10, decimal_places=2).
- Atributo saldo_anterior: armazena/define models.DecimalField(max_digits=10, decimal_places=2).
- Atributo saldo_posterior: armazena/define models.DecimalField(max_digits=10, decimal_places=2).
- Atributo codigo_documento: armazena/define models.CharField(max_length=120, db_index=True, blank=True, help_text='Código do comprovante/documen.
- Atributo operador: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True).
- Atributo log_acesso_origem: armazena/define models.OneToOneField(LogAcessoBandejao, on_delete=models.SET_NULL, null=True, blank=True, related_na.
- Atributo transacao_origem: armazena/define models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='estornos').
- Atributo motivo: armazena/define models.CharField(max_length=255, blank=True, default='').
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True, db_index=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo EstornoAcesso
Registro compensatório imutável para desfazer uma liberação acidental na catraca
sem alterar ou excluir o LogAcessoBandejao original.

- Atributo objects: armazena/define _ImmutableLedgerManager().
- Atributo log_acesso: armazena/define models.OneToOneField(LogAcessoBandejao, on_delete=models.PROTECT, related_name='estorno').
- Atributo transacao_estorno: armazena/define models.OneToOneField(TransacaoFinanceira, on_delete=models.SET_NULL, null=True, blank=True, related_.
- Atributo motivo: armazena/define models.CharField(max_length=255).
- Atributo operador: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='estornos_acesso_.
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo AlmoxarifadoLocal
Local físico ou compartimento térmico de armazenamento de insumos (UAN).
Exemplos: Despensa Seca, Câmara Fria de Carnes (-18°C), Câmara de Laticínios.

- Atributo codigo: armazena/define models.SlugField(max_length=30, unique=True, db_index=True).
- Atributo nome: armazena/define models.CharField(max_length=100).
- Atributo tipo: armazena/define models.CharField(max_length=30, choices=TipoLocalArmazenamento.choices).
- Atributo temperatura_monitorada: armazena/define models.BooleanField(default=False).
- Atributo temperatura_alvo_celsius: armazena/define models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text='Temperatura al.
- Atributo capacidade_m3: armazena/define models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00')).
- Atributo ativo: armazena/define models.BooleanField(default=True).
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Atributo atualizado_em: armazena/define models.DateTimeField(auto_now=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo Fornecedor
Empresa licitada ou fornecedor credenciado para fornecimento de insumos alimentícios.

- Atributo razao_social: armazena/define models.CharField(max_length=200).
- Atributo nome_fantasia: armazena/define models.CharField(max_length=150).
- Atributo cnpj: armazena/define models.CharField(max_length=18, unique=True, db_index=True).
- Atributo inscricao_estadual: armazena/define models.CharField(max_length=30, blank=True, default='').
- Atributo numero_contrato_licitacao: armazena/define models.CharField(max_length=60, blank=True, default='').
- Atributo email_pedidos: armazena/define models.EmailField(blank=True, default='').
- Atributo telefone_contato: armazena/define models.CharField(max_length=30, blank=True, default='').
- Atributo lead_time_padrao_dias: armazena/define models.PositiveSmallIntegerField(default=3, help_text='Prazo médio de entrega após confirmação do pe.
- Atributo prazo_pagamento: armazena/define models.CharField(max_length=50, default='30 dias da NF').
- Atributo ativo: armazena/define models.BooleanField(default=True).
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Atributo atualizado_em: armazena/define models.DateTimeField(auto_now=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo LoteInsumo
Lote físico de insumo recebido no almoxarifado.
Permite rastreabilidade sanitária e despacho por FEFO (First Expire, First Out).

- Atributo insumo: armazena/define models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name='lotes').
- Atributo numero_lote: armazena/define models.CharField(max_length=60, db_index=True).
- Atributo fornecedor: armazena/define models.ForeignKey(Fornecedor, on_delete=models.PROTECT, null=True, blank=True, related_name='lotes_f.
- Atributo local_armazenamento: armazena/define models.ForeignKey(AlmoxarifadoLocal, on_delete=models.PROTECT, related_name='lotes_alocados').
- Atributo data_fabricacao: armazena/define models.DateField(null=True, blank=True).
- Atributo data_validade: armazena/define models.DateField(db_index=True).
- Atributo quantidade_inicial: armazena/define models.DecimalField(max_digits=12, decimal_places=3).
- Atributo quantidade_atual: armazena/define models.DecimalField(max_digits=12, decimal_places=3).
- Atributo custo_unitario_aquisicao: armazena/define models.DecimalField(max_digits=10, decimal_places=4).
- Atributo status: armazena/define models.CharField(max_length=20, choices=StatusLote.choices, default=StatusLote.ATIVO, db_index=True).
- Atributo numero_nota_fiscal: armazena/define models.CharField(max_length=60, blank=True, default='').
- Atributo chave_acesso_nfe: armazena/define models.CharField(max_length=44, blank=True, default='').
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Atributo atualizado_em: armazena/define models.DateTimeField(auto_now=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento is_vencido(): método/propriedade de regra de negócio ou representação.

#### Modelo RequisicaoProducao
Ordem de requisição de insumos para a Cozinha Central gerada a partir
do CardapioRefeicao e do cálculo de comensais (Forecast P85 / Projeção).

- Atributo codigo: armazena/define models.CharField(max_length=40, unique=True, db_index=True).
- Atributo cardapio: armazena/define models.ForeignKey(CardapioRefeicao, on_delete=models.PROTECT, related_name='requisicoes_estoque').
- Atributo data_refeicao: armazena/define models.DateField(db_index=True).
- Atributo tipo_refeicao: armazena/define models.CharField(max_length=20, choices=TipoRefeicao.choices).
- Atributo comensais_previstos: armazena/define models.PositiveIntegerField(help_text='Projeção P85 do modelo de Machine Learning.').
- Atributo comensais_reais_atendidos: armazena/define models.PositiveIntegerField(null=True, blank=True).
- Atributo status: armazena/define models.CharField(max_length=20, choices=StatusRequisicaoProducao.choices, default=StatusRequisicaoPr.
- Atributo nutricionista_responsavel: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='requisicoes_soli.
- Atributo almoxarife_atendente: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, relate.
- Atributo observacoes: armazena/define models.TextField(blank=True, default='').
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Atributo finalizado_em: armazena/define models.DateTimeField(null=True, blank=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo ItemRequisicaoProducao
Item constituinte de uma Requisição de Produção com quantidades teóricas calculadas via FTP.

- Atributo requisicao: armazena/define models.ForeignKey(RequisicaoProducao, on_delete=models.CASCADE, related_name='itens').
- Atributo insumo: armazena/define models.ForeignKey(Insumo, on_delete=models.PROTECT).
- Atributo lote_atendido: armazena/define models.ForeignKey(LoteInsumo, on_delete=models.PROTECT, null=True, blank=True).
- Atributo quantidade_teorica_calculada: armazena/define models.DecimalField(max_digits=12, decimal_places=3, help_text='Calculada por: Comensais x Peso Brut.
- Atributo quantidade_efetivamente_entregue: armazena/define models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

#### Modelo MovimentacaoEstoque
Ledger Contábil e Histórico Imutável de Movimentações de Estoque (Stock Ledger).
Toda entrada, saída, avaria, descarte ou ajuste gera uma linha auditada aqui.

- Atributo objects: armazena/define _ImmutableLedgerManager().
- Atributo data_hora: armazena/define models.DateTimeField(default=timezone.now, db_index=True).
- Atributo insumo: armazena/define models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name='movimentacoes').
- Atributo lote: armazena/define models.ForeignKey(LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True, related_name='movime.
- Atributo local_origem: armazena/define models.ForeignKey(AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name=.
- Atributo local_destino: armazena/define models.ForeignKey(AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name=.
- Atributo tipo: armazena/define models.CharField(max_length=35, choices=TipoMovimentacaoEstoque.choices, db_index=True).
- Atributo quantidade: armazena/define models.DecimalField(max_digits=12, decimal_places=3, help_text='Quantidade absoluta positiva.').
- Atributo saldo_anterior: armazena/define models.DecimalField(max_digits=12, decimal_places=3).
- Atributo saldo_posterior: armazena/define models.DecimalField(max_digits=12, decimal_places=3).
- Atributo custo_unitario_momento: armazena/define models.DecimalField(max_digits=10, decimal_places=4).
- Atributo valor_total_movimento: armazena/define models.DecimalField(max_digits=12, decimal_places=2).
- Atributo documento_fiscal: armazena/define models.CharField(max_length=100, blank=True, default='').
- Atributo requisicao_origem: armazena/define models.ForeignKey(RequisicaoProducao, on_delete=models.SET_NULL, null=True, blank=True, related_name.
- Atributo operador: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT).
- Atributo observacao_motivo: armazena/define models.TextField(blank=True, default='').
- Atributo criado_em: armazena/define models.DateTimeField(auto_now_add=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento tipo_movimentacao(): método/propriedade de regra de negócio ou representação.
- Comportamento numero_documento(): método/propriedade de regra de negócio ou representação.
- Comportamento custo_unitario_aplicado(): método/propriedade de regra de negócio ou representação.
- Comportamento saldo_lote_apos(): método/propriedade de regra de negócio ou representação.
- Comportamento is_entrada(): método/propriedade de regra de negócio ou representação.
- Comportamento is_saida(): método/propriedade de regra de negócio ou representação.
- Comportamento sinal_contabil(): método/propriedade de regra de negócio ou representação.
- Comportamento classe_cor_texto(): método/propriedade de regra de negócio ou representação.

#### Modelo InventarioEstoque
Processo de Balanço / Auditoria de Estoque Físico com contagem cega e conciliação.

- Atributo codigo: armazena/define models.CharField(max_length=40, unique=True, db_index=True).
- Atributo local: armazena/define models.ForeignKey(AlmoxarifadoLocal, on_delete=models.PROTECT, related_name='inventarios').
- Atributo data_abertura: armazena/define models.DateTimeField(default=timezone.now).
- Atributo data_conclusao: armazena/define models.DateTimeField(null=True, blank=True).
- Atributo status: armazena/define models.CharField(max_length=20, choices=StatusInventario.choices, default=StatusInventario.ABERTO, d.
- Atributo modo_cego: armazena/define models.BooleanField(default=True).
- Atributo responsavel_abertura: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='inventarios_inic.
- Atributo responsavel_aprovacao: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, relate.
- Atributo valor_total_divergencia: armazena/define models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00')).
- Atributo observacoes: armazena/define models.TextField(blank=True, default='').
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento itens(): método/propriedade de regra de negócio ou representação.

#### Modelo ItemInventario
Contagem individual de item dentro de um inventário de estoque.

- Atributo inventario: armazena/define models.ForeignKey(InventarioEstoque, on_delete=models.CASCADE, related_name='itens_contados').
- Atributo insumo: armazena/define models.ForeignKey(Insumo, on_delete=models.PROTECT).
- Atributo lote: armazena/define models.ForeignKey(LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True).
- Atributo saldo_sistema_congelado: armazena/define models.DecimalField(max_digits=12, decimal_places=3).
- Atributo saldo_fisico_contado: armazena/define models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True, validators=[MinValueVali.
- Atributo diferenca: armazena/define models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True).
- Atributo custo_unitario_momento: armazena/define models.DecimalField(max_digits=10, decimal_places=4).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.
- Comportamento quantidade_sistema(): método/propriedade de regra de negócio ou representação.
- Comportamento quantidade_sistema(): método/propriedade de regra de negócio ou representação.
- Comportamento quantidade_contada(): método/propriedade de regra de negócio ou representação.
- Comportamento quantidade_contada(): método/propriedade de regra de negócio ou representação.
- Comportamento divergencia_quantidade(): método/propriedade de regra de negócio ou representação.
- Comportamento valor_divergencia(): método/propriedade de regra de negócio ou representação.
- Comportamento calcular_divergencia(): método/propriedade de regra de negócio ou representação.

#### Modelo AuditEvent
Trilha de Auditoria Administrativa Imutável (UPG-13).

- Atributo operador: armazena/define models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related.
- Atributo acao: armazena/define models.CharField(max_length=80, db_index=True).
- Atributo alvo_modelo: armazena/define models.CharField(max_length=80, blank=True, default='').
- Atributo alvo_id: armazena/define models.CharField(max_length=64, blank=True, default='').
- Atributo detalhes: armazena/define models.JSONField(default=dict, blank=True).
- Atributo ip_origem: armazena/define models.GenericIPAddressField(null=True, blank=True).
- Atributo criado_em: armazena/define models.DateTimeField(default=timezone.now, db_index=True).
- Comportamento __str__(): método/propriedade de regra de negócio ou representação.

### 16.2. Serviços de Negócio (core/services/)

#### Módulo analytics_service.py
- Classe AnalyticsService: Serviço de regras de negócio.
  - Método obter_metricas_tempo_real(): Calcula os indicadores em tempo real para o Dashboard Administrativo (Módulo 3.1).
  - Método _obter_curva_horaria(): Executa operação transacional/analítica do módulo.
  - Método _obter_tendencia_7_dias(): Executa operação transacional/analítica do módulo.
  - Método obter_dossie_aluno(): Gera métricas analíticas e histórico detalhado aluno a aluno (Módulo 3.3).
  - Método gerar_csv_super_log(): Gera o dataset do Log de Auditoria em streaming CSV (chunk por chunk) sem estourar memória.

#### Módulo audit_service.py
- Classe AuditService: Serviço de regras de negócio.
  - Método registrar(): Executa operação transacional/analítica do módulo.

#### Módulo consumo_analytics_service.py
- Classe ConsumoAnalyticsService: Serviço do Data Mart analítico para consolidação e rollup de consumos de refeições.
  - Método gerar_hash_cardapio(): Gera um hash SHA-256 canônico e determinístico da composição do cardápio.
  - Método consolidar_turno(): Consolida o consumo de um turno específico na tabela analítica MetricaConsumoRefeicao.
  - Método backfill_logs_existentes(): Executa a consolidação retroativa para todos os dias e turnos com logs em LogAcessoBandejao.
  - Método gerar_dataset_historico_completo(): Gera e consolida dados analíticos realistas no Data Mart para todo o período histórico

#### Módulo credit_service.py
- Classe CreditService: Serviço de regras de negócio.
  - Método sanitizar_imagem_bytes(): Valida formato (JPEG/PNG/WEBP), dimensões máximas (anti-decompression bomb) e
  - Método processar_foto_base64(): Converte uma string Base64 originada de HTML5 Canvas/Webcam
  - Método gerar_qrcode_cartao_base64(): Gera o QR Code contendo a string exata da matrícula (sem alterar zeros à esquerda)
  - Método adicionar_saldo(): Adiciona saldo ao cartão do estudante a partir da sua matrícula.
  - Método estornar_transacao(): Estorna uma transação financeira (RECARGA ou DEBITO_REFEICAO) de forma 100% append-only,
  - Método ajustar_saldo(): Realiza ajuste manual auditado (CREDITO ou DEBITO) usando TipoTransacao.AJUSTE_ESTORNO.

#### Módulo demand_forecasting_service.py
- Classe DemandForecastingService: Serviço de Inferência e Treinamento do Modelo Preditivo de Demanda (Fase 3).
  - Método extrair_features_turno(): Extrai o vetor completo de features temporais, acadêmicas e de lag histórico
  - Método carregar_modelo(): Carrega os boosters LightGBM P50 e P85 a partir de formato texto nativo (sem pickle/joblib),
  - Método prever_demanda(): Executa a predição da quantidade de comensais para o turno informado.
  - Método obter_status_modelo(): Executa operação transacional/analítica do módulo.

#### Módulo gate_service.py
- Classe GateAccessService: Serviço de regras de negócio.
  - Método obter_preco_refeicao(): Executa operação transacional/analítica do módulo.
  - Método processar_leitura_catraca(): Processa deterministicamente a leitura de QR Code em um ponto de entrada.
  - Método _registrar_resultado(): Grava o log imutável e transação financeira (se houver débito),
  - Método estornar_acesso(): Desfaz uma liberação acidental na catraca de forma 100% append-only:

#### Módulo instagram_menu_service.py
- Classe InstagramMenuService: Serviço gerador de imagens para Instagram Feed (1080x1350 - Formato 4:5 Portrait).
  - Método _obter_fonte(): Executa operação transacional/analítica do módulo.
  - Método _wrap_texto(): Executa operação transacional/analítica do módulo.
  - Método _extrair_dados_refeicao(): Executa operação transacional/analítica do módulo.
  - Método gerar_imagem_cardapio_dia(): Gera a imagem de 1080x1350 com Almoço e Jantar do dia especificado.
  - Método gerar_bytes_imagem(): Executa operação transacional/analítica do módulo.
  - Método gerar_zip_semana(): Gera um arquivo .zip contendo as 7 imagens do feed (Segunda a Domingo).
  - Método gerar_cardapios_semana_falsos(): Gera e popula o banco de dados com cardápios ricos e realistas para os 7 dias

#### Módulo kitchen_requisition_service.py
- Classe KitchenRequisitionService: Serviço Integrador entre Cardápios (Nutrição / FTP) e Estoque (Almoxarifado) - Fase 3.
  - Método gerar_requisicao_de_cardapio(): Gera uma Requisição de Produção formal a partir de um CardapioRefeicao planejado.
  - Método consultar_disponibilidade_requisicao(): Confronta as quantidades teóricas requisitadas com os saldos dos lotes ativos não-vencidos.
  - Método dispensar_requisicao_producao(): Realiza o atendimento e liberação física dos insumos da requisição para a cozinha.
  - Método cancelar_requisicao_producao(): Executa operação transacional/analítica do módulo.

#### Módulo menu_optimization_service.py
- Classe MenuOptimizationSolver: Motor Prescritivo MILP (Mixed Integer Linear Programming) para Otimização de Cardápios (Fase 4).
  - Método __init__(): Executa operação transacional/analítica do módulo.
  - Método _gerar_slots(): Executa operação transacional/analítica do módulo.
  - Método _carregar_componentes_e_metricas(): Carrega componentes culinários ativos, calcula custos per capita da FTP e
  - Método _obter_proteinas_em_cooldown_recente(): Inspeciona os cardápios registrados recentemente no banco de dados
  - Método otimizar(): Executa a formulação MILP e resolve o problema matemático com SciPy HiGHS.
  - Método salvar_grade_aprovada(): Persiste no banco de dados a grade de cardápios revisada e aprovada pelo nutricionista.

#### Módulo menu_service.py
- Classe MenuService: Serviço de regras de negócio.
  - Método calcular_calorias(): Calcula o valor calórico da refeição com a média entre proteínas disponíveis (principal + secundária opcional + opção vegana).
  - Método salvar_ou_atualizar_cardapio(): Cria ou atualiza o cardápio da refeição com suporte a autocomplete inteligente e múltiplos itens.
  - Método duplicar_semana(): Executa operação transacional/analítica do módulo.

#### Módulo procurement_service.py
- Classe ProcurementService: Motor de Cálculo de Compras e Gestão de Suprimentos (Fase 5 - Procurement & Bill of Materials).
  - Método calcular_ordem_compras(): Calcula a explosão de Ficha Técnica (BOM) para todas as refeições no período informado.
  - Método atualizar_estoque_fisico(): Atualiza o estoque atual de um insumo após conferência física.
  - Método gerar_planilha_excel(): Gera uma planilha Excel (.xlsx) altamente profissional, formatada para envio
  - Método gerar_documento_pdf(): Gera um documento PDF oficial em formato paisagem (Landscape A4)

#### Módulo report_pdf_service.py
- Classe ReportPDFService: Serviço de regras de negócio.
  - Método gerar_dossie_aluno_pdf(): Executa operação transacional/analítica do módulo.

#### Módulo stock_engine_service.py
- Classe EstoqueException: Exceção base para operações de estoque.
- Classe EstoqueInsuficienteError: Lançada quando a quantidade requerida de um insumo excede os lotes ativos válidos.
- Classe LoteInvalidoError: Lançada quando um lote informado não existe, está vencido ou não pertence ao insumo.
- Classe RequisicaoJaDispensadaError: Lançada ao tentar dispensar uma requisição de produção que já foi atendida/finalizada.
- Classe InventarioBloqueadoError: Lançada ao tentar movimentar insumos em um local atualmente em auditoria/inventário.
- Classe StockEngineService: Motor Transacional de Controle de Almoxarifado e Estoque (Fase 3).
  - Método registrar_entrada_nf(): Registra a entrada de mercadorias no almoxarifado a partir de uma Nota Fiscal (NF-e).
  - Método debitar_insumo_fefo(): Executa a baixa automatizada de um insumo aplicando a regra sanitária FEFO (First Expire, First Out).
  - Método registrar_perda_avaria(): Registra descarte, avaria ou quebra de embalagem de um insumo,
  - Método transferir_lote_local(): Transfere a localização física de um lote entre almoxarifados/câmaras frias.
  - Método obter_resumo_kpis_almoxarifado(): Retorna as métricas executivas consolidadas do estoque para exibição nos dashboards.
  - Método cancelar_inventario(): Executa operação transacional/analítica do módulo.

#### Módulo student_batch_service.py
- Classe StudentBatchService: Serviço de regras de negócio.
  - Método _ler_linhas_csv(): Executa operação transacional/analítica do módulo.
  - Método _ler_linhas_xlsx(): Executa operação transacional/analítica do módulo.
  - Método validar_planilha(): Executa operação transacional/analítica do módulo.
  - Método aplicar_importacao(): Executa operação transacional/analítica do módulo.
  - Método atualizar_elegibilidade_lote(): Executa operação transacional/analítica do módulo.

### 16.3. Views e Controladores (core/views/)

#### Arquivo core/views/admin_views.py
- AdminDashboardLiveView: Controlador HTTP/JSON do módulo.
- AlterarStatusTurnoAPIView: Controlador HTTP/JSON do módulo.
- LiveMetricsAPIView: Controlador HTTP/JSON do módulo.
- CardapioListCreateView: Visão geral dos cardápios planejados, organizados por data e refeição,
- CardapioDuplicarSemanaView: Controlador HTTP/JSON do módulo.
- CardapioDeleteView: Controlador HTTP/JSON do módulo.
- CardapioCadastrarView: Tela avançada de cadastro e edição de refeição com:
- ComponenteBuscaAPIView: Busca rápida de itens culinários com correspondência instantânea por texto e tipo.
- ComponenteRapidoAPIView: Criação rápida de um item culinário via modal/popup instantâneo.
- RefeicaoPreProgramadaListAPIView: Retorna lista de modelos de refeições pré-programadas em formato JSON.
- RefeicaoPreProgramadaSalvarAPIView: Salva a composição atual como uma nova refeição pré-programada (modelo).
- RefeicaoPreProgramadaExcluirAPIView: Desativa um modelo pré-programado.
- ComponenteCreateView: Controlador HTTP/JSON do módulo.
- ComponenteListView: Controlador HTTP/JSON do módulo.
- ComponenteUpdateView: Controlador HTTP/JSON do módulo.
- ComponenteToggleAtivoView: Controlador HTTP/JSON do módulo.
- CalendarioAcademicoView: Controlador HTTP/JSON do módulo.
- CalendarioAplicarPeriodoView: Controlador HTTP/JSON do módulo.
- AnaliseAlunosListView: Controlador HTTP/JSON do módulo.
- EstudanteAcaoLoteView: Controlador HTTP/JSON do módulo.
- DossieAlunoDetailView: Controlador HTTP/JSON do módulo.
- SuperLogAuditoriaView: Controlador HTTP/JSON do módulo.
- ExportarSuperLogCSVView: Controlador HTTP/JSON do módulo.
- FuncionarioListView: Controlador HTTP/JSON do módulo.
- FuncionarioCreateView: Controlador HTTP/JSON do módulo.
- FuncionarioUpdateView: Controlador HTTP/JSON do módulo.
- PontoDeEntradaAdminListView: Controlador HTTP/JSON do módulo.
- PontoDeEntradaCreateView: Controlador HTTP/JSON do módulo.
- PontoDeEntradaUpdateView: Controlador HTTP/JSON do módulo.
- PontoDeEntradaToggleStatusView: Controlador HTTP/JSON do módulo.
- InstagramCardapioGeneratorView: Ferramenta interativa de geração e pré-visualização de artes para o Instagram Feed (1080x1350).
- InstagramCardapioImagemStreamView: Endpoint que renderiza e transmite diretamente a imagem PNG de 1080x1350 para o navegador.
- InstagramCardapioZipStreamView: Gera e faz o download de um pacote .ZIP contendo todas as 7 imagens da semana para o feed.
- InstagramCardapioSeedSemanaAPIView: API para gerar automaticamente dados de cardápio realistas no banco para uma semana completa (restrita a dev/testes).
- MenuOptimizationView: Tela administrativa para Sugestão e Otimização de Cardápio com IA (Fase 4 MILP).
- MenuOptimizationGenerateAPIView: API assíncrona para executar a otimização MILP do cardápio via SciPy HiGHS.
- MenuOptimizationApproveAPIView: API assíncrona para aprovação e gravação da grade no banco de dados (CardapioRefeicao).
- ProcurementDashboardView: Tela administrativa para Gestão de Suprimentos & Cálculo de Compras (Fase 5).
- ProcurementCalculateAPIView: API assíncrona para recalcular a ordem de compras com filtros e conferência de estoque físico.
- ProcurementUpdateStockAPIView: API para atualizar imediatamente o estoque atual de um insumo no banco de dados.
- ProcurementExportExcelView: Endpoint para download da planilha Excel formatada (.xlsx).
- ProcurementExportPDFView: Endpoint para download do relatório executivo em PDF (.pdf).
- IASaudeDashboardView: Controlador HTTP/JSON do módulo.
- DossieAlunoPDFView: Controlador HTTP/JSON do módulo.

#### Arquivo core/views/auth_views.py
- BandexLoginView: Controlador HTTP/JSON do módulo.

#### Arquivo core/views/central_views.py
- CentralCreditosHubView: Controlador HTTP/JSON do módulo.
- _EstudanteFotoMixin: Controlador HTTP/JSON do módulo.
- EstudanteCreateView: Controlador HTTP/JSON do módulo.
- EstudanteUpdateView: Controlador HTTP/JSON do módulo.
- CartaoQRCodeView: Controlador HTTP/JSON do módulo.
- AdicionarSaldoAPIView: Controlador HTTP/JSON do módulo.
- ConsultarEstudanteAPIView: Controlador HTTP/JSON do módulo.
- BuscarEstudantesAPIView: Controlador HTTP/JSON do módulo.
- ExtratoEstudanteAPIView: Controlador HTTP/JSON do módulo.
- EstornarTransacaoAPIView: Controlador HTTP/JSON do módulo.
- FechamentoCaixaView: Controlador HTTP/JSON do módulo.
- FechamentoCaixaCSVView: Controlador HTTP/JSON do módulo.
- EstudanteImportarView: Controlador HTTP/JSON do módulo.
- EstudanteModeloCSVView: Controlador HTTP/JSON do módulo.
- EstudanteExportarCSVView: Controlador HTTP/JSON do módulo.

#### Arquivo core/views/estoque_views.py
- EstoqueHubDashboardView: Painel Central do Almoxarifado & Estoque (/estoque/).
- EntradaNotaFiscalView: Entrada de Mercadorias por NF-e (/estoque/entradas/nova/).
- RegistroAvariaView: Registro de Perdas, Avarias e Quebras (/estoque/avarias/nova/).
- RequisicoesProducaoListView: Gestão de Requisições de Produção da Cozinha Central (/estoque/requisicoes/).
- RequisicaoProducaoDetailView: Detalhe e Dispensa FEFO de Requisição de Produção (/estoque/requisicoes/<pk>/).
- InsumoLotesDetailView: Rastreabilidade de Lotes e Extrato de Movimentações de um Insumo (/estoque/insumos/<pk>/lotes/).
- InventarioEstoqueListView: Auditoria e Balanço de Estoque Físico (/estoque/inventario/).
- InventarioContagemView: Digitação e Conciliação de Inventário Físico (/estoque/inventario/<pk>/).
- InsumoCatalogoListView: Controlador HTTP/JSON do módulo.
- LoteGlobalListView: Controlador HTTP/JSON do módulo.
- LoteTransferirView: Controlador HTTP/JSON do módulo.
- LoteQuarentenaView: Controlador HTTP/JSON do módulo.
- MovimentacoesGlobalListView: Controlador HTTP/JSON do módulo.
- EstoqueInsumosBuscaAPIView: Controlador HTTP/JSON do módulo.
- EstoqueLotesBuscaAPIView: Controlador HTTP/JSON do módulo.
- RequisicaoRomaneioPrintView: Controlador HTTP/JSON do módulo.

#### Arquivo core/views/gate_views.py
- SelecionarPontoEntradaView: Controlador HTTP/JSON do módulo.
- OperadorCatracaView: Controlador HTTP/JSON do módulo.
- MonitorEstudanteView: Controlador HTTP/JSON do módulo.
- ValidarEntradaAPIView: Controlador HTTP/JSON do módulo.
- EstadoPontoAPIView: Controlador HTTP/JSON do módulo.
- HistoricoPontoAPIView: Controlador HTTP/JSON do módulo.
- EstornarAcessoAPIView: Controlador HTTP/JSON do módulo.

#### Arquivo core/views/portal_views.py
- HomePortalView: Controlador HTTP/JSON do módulo.

#### Arquivo core/views/public_views.py
- CardapioPublicoSemanaView: Controlador HTTP/JSON do módulo.
- CardapioPublicoAPIView: Controlador HTTP/JSON do módulo.
