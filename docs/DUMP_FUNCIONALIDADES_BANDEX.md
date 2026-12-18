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
