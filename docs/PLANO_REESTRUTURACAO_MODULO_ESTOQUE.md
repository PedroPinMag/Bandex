# DUMP Arquitetural & Plano Mestre de Reestruturação do Módulo de Estoque (`/estoque/`) — Bandex ERP

**Escopo:** Módulo de Estoque, Almoxarifado, Lotes FEFO, Requisições da Cozinha, Inventário Físico, Livro-Razão Contábil e Suprimentos/Compras (`/estoque/` e integrações correlatas)  
**Data da Auditoria:** 14/12/2026  
**Natureza do Documento:** Diagnóstico Técnico Exaustivo + Especificação Arquitetural + Plano de Refatoração Incremental (Somente Planejamento — Nenhuma Alteração de Código Executada)  
**URL-Alvo Auditada:** `http://127.0.0.1:8000/estoque/`

---

## 1. Sumário Executivo & Diagnóstico Quantitativo Real

O módulo de Estoque & Almoxarifado do Bandex possui uma base transacional sólida no backend (`StockEngineService`, `KitchenRequisitionService`, `ProcurementService`, livro-razão `MovimentacaoEstoque` imutável com bloqueio pessimista `select_for_update()` e cálculo de PMP), porém **a camada de apresentação, a arquitetura de informação (IA), os fluxos operacionais e a modelagem de disponibilidade sanitária** evoluíram de forma fragmentada e atualmente produzem três sintomas simultâneos percebidos imediatamente ao abrir `http://127.0.0.1:8000/estoque/`:

1. **Superlotação Visual & Sobrecarga Cognitiva na Tela Inicial (`/estoque/`):** a página inicial tenta ser ao mesmo tempo cockpit executivo (KPIs), catálogo completo de insumos (renderizando todos os registros do banco sem paginação), barra de filtros, painel de validade FEFO, feed de auditoria e lançador de operações com botões duplicados.
2. **Desorganização Estrutural & Fragmentação entre Módulos:** a sub-navegação mistura módulos e formulários avulsos no mesmo nível; funcionalidades prontas no backend (como transferência entre locais) não possuem interface; cadastros essenciais (`Insumo`, `Fornecedor`, `AlmoxarifadoLocal`) estão presos no Django Admin (`/admin/`); e o módulo de **Compras & Suprimentos** (`/administracao/compras/`) ficou **completamente órfão** — não existe um único link para ele em nenhuma barra de navegação do sistema inteiro.
3. **Distorção Sanitária e Contábil Grave (Descoberta na Auditoria do Banco Real):** o sistema atual exibe um cenário artificialmente "verde" e saudável no dashboard enquanto mais da metade dos lotes físicos no banco local já venceu.

### 1.1. Raio-X Quantitativo do Banco Local (`db.sqlite3` em 14/12/2026)

Auditoria direta via ORM sobre o banco real que alimenta `http://127.0.0.1:8000/estoque/`:

| Dimensão Auditada | Valor Real no Banco (`db.sqlite3`) | O que `/estoque/` Mostra Hoje | Impacto Operacional / Distorção |
| :--- | :---: | :---: | :--- |
| **Insumos ativos (`Insumo`)** | `48` (em `9` categorias) | `48` linhas despejadas numa única tabela sem paginação | Página com >3.500px de altura e vazio morto à direita |
| **Lotes físicos (`LoteInsumo`)** | `96` lotes (100% com `status='ATIVO'`) | Apenas `6` lotes futuros no widget lateral | Sem visão global de lotes nem filtro por local/status |
| **Lotes ativos JÁ VENCIDOS (`data_validade < 14/12/2026`)** | **`51` lotes (53,1% do estoque!)** | **`0` (completamente ocultos!)** | `lotes_urgentes` e `KPI 3` filtram `data_validade__gte=hoje` |
| **Lotes vencendo nos próximos 7 dias** | `0` | `0 lotes em risco` (em verde) | Falsa sensação de segurança sanitária |
| **Insumos com saldo contaminado por vencidos** | **`30` de `48` (62,5%)** | Nenhuma indicação visual | Saldo exibido mistura produto próprio e impróprio |
| **Insumos com saldo VÁLIDO = 0 (100% vencidos)** | **`21` de `48` (43,75%)** | **`0 itens abaixo do mín.` (em verde)** | Bloqueio surpresa na hora de dispensar requisição da cozinha |
| **Capital Imobilizado Total (`KPI 1`)** | `R$ 193.564,00` | `R$ 193.564,00` | Inclui **`R$ 84.927,20` (43,9%)** presos em lotes **já vencidos** |
| **Capital Útil Real (Lotes Vigentes)** | `R$ 108.636,80` | Não calculado / não exibido | Gestor superestima ativo circulante em quase 78% |
| **Movimentações (`MovimentacaoEstoque`)** | `96` (100% `ENTRADA_COMPRA`) | Apenas 8 últimas linhas na lateral | Não existe tela de extrato/livro-razão global |
| **Requisições de Produção (`RequisicaoProducao`)** | `0` | Lista vazia | Fluxo sem edição de comensais, cancelamento ou romaneio |
| **Inventários (`InventarioEstoque`)** | `0` | Lista vazia | Contagem não é cega de fato e não bloqueia movimentação |
| **Fornecedores (`Fornecedor`)** | `6` (inclui `Alimentos F4`, lixo de teste/seed) | Sem tela de gestão (só no `/admin/`) | Almoxarife não consegue cadastrar/editar fornecedores |
| **Locais (`AlmoxarifadoLocal`)** | `6` (inclui `Despensa Seca Fase 4`, lixo de teste/seed) | Sem tela de gestão (só no `/admin/`) | Não existe visão por câmara térmica nem transferência na UI |

#### Distribuição Real dos 48 Insumos por Categoria e dos 96 Lotes por Local
- **Categorias de Insumos (`48`):** `GRAOS_CEREAIS` (14), `HORTIFRUTI` (10), `CARNES_AVES` (7), `FRUTAS` (6), `LATICINIOS_OLEOS` (5), `TEMPEROS_CONDIMENTOS` (2), `VEGETAL_PROTEINA` (2), `BEBIDAS_BASES` (1), `PESCADOS` (1).
- **Lotes Ativos por Local (`96`):** Despensa Seca Central (36), Área Climatizada de Hortifrúti (32), Câmara Frigorífica de Congelados (16), Câmara de Resfriados e Laticínios (12), DML Sanitizantes (0), Despensa Seca Fase 4 (0 — resíduo de teste).
- **Faixa de Validades dos Lotes:** de `03/11/2026` a `27/04/2027`. Exemplos críticos de insumos 100% vencidos que hoje aparecem como saudáveis no dashboard:
  - `INS-FRUTA-ABACAXI` (*Abacaxi Pérola Fresco*): `estoque_atual = 400,0 kg` | **Válido: `0,0 kg`** | Vencido: `400,0 kg` | Mínimo: `120,0 kg`
  - `INS-HORTI-ALFACE` (*Alface Fresca*): `estoque_atual = 180,0 kg` | **Válido: `0,0 kg`** | Vencido: `180,0 kg` | Mínimo: `60,0 kg`
  - `INS-HORTI-ALHO` (*Alho Fresco*): `estoque_atual = 120,0 kg` | **Válido: `0,0 kg`** | Vencido: `120,0 kg` | Mínimo: `40,0 kg`
  - `INS-TEMPERO-AZEITE` (*Azeite de Oliva Extravirgem*): `estoque_atual = 85,0 L` | **Válido: `0,0 L`** | Vencido: `85,0 L` | Mínimo: `30,0 L`
  - `INS-FRUTA-BANANA` (*Banana Prata*): `estoque_atual = 450,0 kg` | **Válido: `0,0 kg`** | Vencido: `450,0 kg` | Mínimo: `150,0 kg`
  - `INS-HORTI-BATATA-INGLESA` (*Batata Inglesa / Asterix*): `estoque_atual = 750,0 kg` | **Válido: `0,0 kg`** | Vencido: `750,0 kg` | Mínimo: `250,0 kg`
  - `INS-CARNE-BOVINA-ACEM` (*Acém / Coxão Mole*): `estoque_atual = 460,0 kg` | Válido: `276,0 kg` | Vencido: `184,0 kg` | Mínimo: `160,0 kg`

---

## 2. Diagnóstico Detalhado: Por Que o Módulo Parece Superlotado e Desorganizado

### 2.1. Problemas de Arquitetura de Informação (IA) e Navegação

| # | Problema Identificado | Onde Ocorre (Arquivo e Linhas) | Consequência Direta na Experiência |
| :-: | :--- | :--- | :--- |
| **IA-01** | **Mistura de 3 papéis distintos em `/estoque/`** | `templates/estoque/dashboard.html:31-271` e `core/views/estoque_views.py:44-107` | A tela inicial mistura resumo executivo (4 KPIs), catálogo integral de insumos (48+ linhas sem paginação), alertas FEFO e auditoria de movimentações. O olho não sabe onde focar. |
| **IA-02** | **Desequilíbrio geométrico severo do grid `2:1`** | `templates/estoque/dashboard.html:134-271` | A coluna esquerda (`lg:col-span-2`) cresce por ~3.500px com todos os insumos; a coluna direita (`lg:col-span-1`) termina em ~700px (6 lotes + 8 lançamentos), gerando um "buraco vazio" gigante do lado direito. |
| **IA-03** | **CTAs duplicados entre Header e Sub-nav** | `templates/estoque/dashboard.html:18-25` vs `templates/estoque/_estoque_nav.html:7,13` | `Entrada de NF-e` e `Avaria / Descarte` aparecem como botões grandes no cabeçalho **e imediatamente abaixo** como abas da sub-navegação. |
| **IA-04** | **Botões `← Voltar ao Painel` redundantes com a Sub-nav** | `entrada_nf.html:18`, `avaria_form.html:18`, `insumo_lotes.html:24`, `requisicao_detail.html:27`, `inventario_contagem.html:27` | Todas as subpáginas exibem um botão de voltar no topo direito **e** logo abaixo renderizam `_estoque_nav.html` com a aba `Painel Geral`, gerando ruído visual constante. |
| **IA-05** | **Sub-nav mistura Substantivos (domínios) e Verbos (ações)** | `templates/estoque/_estoque_nav.html:3-19` | `Painel Geral`, `Requisições da Cozinha` e `Auditoria & Inventário` são hubs/listas; já `Entrada de NF-e` e `Registrar Avaria` apontam direto para formulários de criação sem página de listagem/histórico. |
| **IA-06** | **Módulo de Compras & Suprimentos 100% Órfão** | `core/urls.py:56-58`, `templates/administracao/compras_suprimentos.html:40-47`, `_admin_nav.html`, `_estoque_nav.html` | `admin_compras` foi removido de `_admin_nav.html` e nunca entrou em `_estoque_nav.html`. Não há link clicável para Compras em nenhuma página do app! Além disso, `compras_suprimentos.html` usa uma navbar hardcoded obsoleta e exige `PermissaoAdminMixin` (`core/views/admin_views.py:1117-1233`) em vez de `PermissaoEstoqueMixin`. |
| **IA-07** | **KPIs estáticos e não-acionáveis** | `templates/estoque/dashboard.html:32-100` | Nenhum dos 4 cards de KPI é clicável. O card *"Estoque Crítico — Insumos que requerem pedido de compra urgente"* não filtra a tabela nem leva a Compras; *"Validade Crítica"* não abre a fila de lotes; *"Movimentações Hoje"* não abre o ledger. |
| **IA-08** | **Ausência total de Breadcrumbs e Contadores (Badges)** | `templates/estoque/_estoque_nav.html` e páginas filhas (`insumo_lotes.html`, `requisicao_detail.html`, `inventario_contagem.html`) | Em telas de detalhe o usuário perde o rastro hierárquico (`Estoque > Catálogo > Insumo`), e a sub-nav não mostra badges de pendência (ex.: quantas requisições abertas ou quantos lotes vencidos). |
| **IA-09** | **Botão de Modo Escuro/Claro fora do Header Global** | `templates/base.html:43-113` vs `templates/administracao/compras_suprimentos.html:25-32` | Páginas de `/estoque/` não têm alternador de tema visível, enquanto páginas antigas de administração embutem seu próprio botão `alternarTemaAdmin()`. |

---

### 2.2. Lacunas Funcionais (Gaps de Produto e Backend Subutilizado)

| # | Lacuna Funcional | Evidência no Código Atual | Impacto para o Almoxarife / Gestor |
| :-: | :--- | :--- | :--- |
| **GAP-01** | **Transferência entre Locais pronta no backend, mas sem UI** | `StockEngineService.transferir_lote_local()` (`core/services/stock_engine_service.py:395-451`) existe, usa locks consistentes e grava `TRANSFERENCIA_ENTRE_LOCAIS` no ledger, mas **não possui view, URL nem botão**. | Impossível mover lotes entre Câmara de Congelados, Câmara de Resfriados e Despensa Seca pelo sistema. |
| **GAP-02** | **Sem tela de Gestão Global de Lotes (`LoteInsumo`)** | Só é possível ver lotes abrindo 1 insumo por vez em `/estoque/insumos/<pk>/lotes/` (`estoque_views.py:394`). | Impossível auditar todos os lotes de uma câmara específica, todos os lotes vencidos ou lotes em quarentena. |
| **GAP-03** | **Sem ciclo de vida sanitário de Lotes (`QUARENTENA`, `VENCIDO`, `REJEITADO`)** | `StatusLote` define 5 estados (`core/constants.py:68-73`), mas a UI só cria `ATIVO` e consome até `ESGOTADO`. | Nenhum botão para bloquear lote suspeito em `QUARENTENA`, liberar após laudo, ou executar descarte em lote de vencidos (`SAIDA_VALIDADE`). |
| **GAP-04** | **Sem Livro-Razão Global (Extrato Auditável + CSV)** | Só existem `movimentacoes_recentes[:8]` em `dashboard.html:247` e `[:50]` em `insumo_lotes.html:155`. | Impossível filtrar movimentações por período, operador, NF, tipo ou exportar relatório contábil para prestação de contas. |
| **GAP-05** | **Sem Histórico de Notas Fiscais Recebidas** | `entrada_nf.html` é um formulário isolado; `LoteInsumo` e `MovimentacaoEstoque` só guardam string `numero_nota_fiscal` / `chave_acesso_nfe`. | Impossível consultar notas lançadas, conferir se uma NF já foi registrada (risco de duplicidade!) ou visualizar todos os lotes de uma mesma NF. |
| **GAP-06** | **Sem Histórico/Indicadores de Avarias e Perdas** | `avaria_form.html` é um formulário isolado que redireciona para `/estoque/` após salvar. | Impossível acompanhar perdas acumuladas do mês por motivo (validade vs falha térmica vs manuseio) ou gerar relatório RDC 216. |
| **GAP-07** | **Cadastros Mestres presos no Django Admin (`/admin/`)** | Não há forms em `core/forms.py` nem views em `core/views/estoque_views.py` para `Insumo`, `Fornecedor` e `AlmoxarifadoLocal`. | Operadores com `pode_acessar_estoque=True` (mas `is_staff=False`) não conseguem cadastrar novos insumos, atualizar estoque mínimo/FC/FCoc, cadastrar fornecedores licitados nem configurar câmaras térmicas. |
| **GAP-08** | **Workflow de Requisição da Cozinha incompleto** | `requisicoes_list.html:49-55` gera requisição sem permitir ajustar `comensais_previstos`; `requisicao_detail.html` não permite editar quantidade/comensais, cancelar (`CANCELADA`), separar parcialmente ou imprimir romaneio por câmara. | Fluxo rígido: se houver déficit de 1 único item, a página exibe apenas `Dispensa Bloqueada` sem atalho para entrada de NF, ajuste ou compra de emergência. |
| **GAP-09** | **Inventário não é "cego" e não aplica bloqueio transacional** | `inventario_contagem.html:71,89-99` exibe `Saldo do Sistema` ao lado do campo já pré-preenchido (`estoque_views.py:484`); `InventarioBloqueadoError` (`stock_engine_service.py:47`) nunca é disparada; `StatusInventario.CANCELADO` não tem ação. | Induz viés de confirmação na contagem (almoxarife apenas clica em aprovar sem contar) e permite movimentações concorrentes que corrompem o delta. |

---

### 2.3. Bugs Técnicos, Defeitos de Dados, Performance e UX Encontrados no Código Atual

| ID | Severidade | Arquivo & Linhas | Descrição Técnica Precisa do Defeito |
| :-: | :-: | :--- | :--- |
| **BUG-01** | **CRÍTICO** | `core/services/stock_engine_service.py:463-492`, `core/views/estoque_views.py:68-93` | **Ocultamento de Lotes Vencidos e Inflação de KPIs:** `lotes_ativos` não filtra `data_validade__gte=hoje` (inflando `capital_imobilizado_reais` em `R$ 84.927,20`); `abaixo_minimo_qs` compara `Insumo.estoque_atual` (que soma lotes vencidos) escondendo `21` insumos sem saldo útil; `lotes_criticos_qs` e `lotes_urgentes` usam `data_validade__gte=hoje` escondendo os `51` lotes já vencidos. |
| **BUG-02** | **ALTO** | `core/views/estoque_views.py:241-264`, `core/services/stock_engine_service.py:374` | **Classificação Contábil Incorreta de Perdas:** `registrar_perda_avaria()` grava sempre `SAIDA_AVARIA` (`PERDA_AVARIA`), ignorando os enums dedicados `SAIDA_VALIDADE` (`core/constants.py:81`) e `SAIDA_DESCARTE_CONTAMINACAO` (`core/constants.py:82`), mesmo quando o operador seleciona *"Deterioração por Validade Expirada"* ou *"Falha Térmica / Não-Conformidade Sensorial"* em `avaria_form.html:66-73`. |
| **BUG-03** | **ALTO** | `core/views/estoque_views.py:570-606`, `core/services/stock_engine_service.py:47` | **Corrupção de Saldo por Concorrência em Inventário:** `InventarioContagemView.post` aplica `delta = it.quantidade_contada - it.quantidade_sistema` sobre `insumo_locked.estoque_atual` (`saldo_pos = saldo_ant + delta`), mas como `InventarioBloqueadoError` nunca é aplicada durante um inventário `ABERTO`, qualquer baixa/entrada entre a abertura e a aprovação faz o `delta` divergir do saldo real do lote. |
| **BUG-04** | **ALTO** | `templates/estoque/entrada_nf.html:109-144`, `core/views/estoque_views.py:152,159-208` | **Perda de Dados e UX Quebrada na Entrada de NF-e:** (a) `<select>` estático com todos os insumos duplicado a cada linha `x-for`, sem busca/autocomplete e sem exibir unidade/PMP; (b) `item_fabricacao[]` lido no POST (`estoque_views.py:152`) mas sem input no HTML; (c) erro no POST faz `redirect` limpando todas as linhas já digitadas; (d) linha parcialmente vazia é ignorada silenciosamente (`continue`); (e) nenhuma verificação de NF duplicada (`fornecedor` + `numero_nota_fiscal` ou `chave_acesso_nfe`); (f) `local_id` default `'{{ locais.0.pk|default:1 }}'` é arbitrário. |
| **BUG-05** | **MÉDIO** | `templates/estoque/dashboard.html:252-255`, `templates/estoque/insumo_lotes.html:164-167` | **Badges/Sinais Errados no Ledger:** Condicionais verificam apenas `'ENTRADA' in mov.tipo` e `'SAIDA' in mov.tipo`. Ajustes `AJUSTE_INVENTARIO_SOBRA` e `AJUSTE_INVENTARIO_FALTA` ficam cinzas sem sinal `+`/`-`, e `TRANSFERENCIA_ENTRE_LOCAIS` não exibe `local_origem -> local_destino`. |
| **BUG-06** | **MÉDIO** | `templates/estoque/requisicoes_list.html:126`, `templates/estoque/insumo_lotes.html:57,138`, `core/views/estoque_views.py:73,292,316,412,431` | **N+1 Queries e Ausência de Paginação:** (a) `{{ req.itens.count }}` dispara `SELECT COUNT(*)` para cada linha (até 30 queries extras), ignorando o `prefetch_related`; (b) `movimentacoes[:50]` seguido de `{{ movimentacoes.count }}` executa query redundante; (c) `EstoqueHubDashboardView` e `InventarioEstoqueListView` não paginam; (d) `RequisicoesProducaoListView` corta em `[:30]` e `cardapios_sem_req[:5]` sem paginação nem contador do total oculto. |
| **BUG-07** | **MÉDIO** | `templates/estoque/avaria_form.html:39-59`, `core/views/estoque_views.py:219-233` | **Dropdown Inviável de Lotes em Avarias:** `<select name="lote_id">` renderiza todos os 96+ lotes de todos os insumos em uma única lista sem busca, sem agrupar por insumo, sem destacar lotes vencidos, sem limitar `max` do input `quantidade` ao saldo do lote, e a view carrega `insumos` no contexto (linha 227) sem usar no template. |
| **BUG-08** | **MÉDIO** | `core/views/estoque_views.py:207,277` | **Vazamento de Exceção Interna:** `messages.error(request, f"Erro inesperado...: {e}")` expõe mensagens internas de exceção/banco ao usuário final em vez de mensagem genérica com `logger.exception()`. |
| **BUG-09** | **BAIXO** | `templates/base.html`, `templates/estoque/inventario_list.html:65,88,119`, `templates/estoque/inventario_contagem.html:48` | **Acessibilidade, `x-cloak` e Dark Mode Residual:** `base.html` não define CSS `[x-cloak] { display: none !important; }` (causando FOUC do modal de abertura de inventário); modal de `inventario_list.html:88` não tem `role="dialog"`, `aria-modal="true"` nem `@keydown.escape.window`; banner `APROVADO` (`inventario_contagem.html:48`) e botão Cancelar (`inventario_list.html:119`) carecem de classes `dark:`. |
| **BUG-10** | **BAIXO** | `core/views/estoque_views.py:442` vs `templates/estoque/inventario_list.html` | **Código Morto no Contexto:** `InventarioEstoqueListView` envia `"status_choices": StatusInventario.choices`, mas o template não implementa barra de filtros. |

---

## 3. Nova Arquitetura de Informação (IA) — O Módulo de Estoque Reorganizado

### 3.1. Princípios de Design da Nova Experiência

1. **Uma Tela, Um Propósito Primário (Zero "Frankenstein Page"):** `/estoque/` deixa de ser uma tabela gigante com 48+ linhas e passa a ser um **Cockpit Executivo & Central de Triagem** leve, que cabe em 1,2 telas em desktop, com tudo acionável em 1 clique.
2. **Separação por Cadência Operacional:**
   - **Monitoramento & Triagem (Diário / 5s):** `Visão Geral` (`/estoque/`).
   - **Consulta & Gestão de Ativos (Recorrente):** `Catálogo & Lotes` (`/estoque/insumos/` e `/estoque/lotes/`).
   - **Execução de Entradas, Saídas e Perdas (Operacional):** `Movimentações` (`/estoque/movimentacoes/`, `/estoque/entradas/`, `/estoque/avarias/`).
   - **Integração com Produção (Turno a Turno):** `Cozinha` (`/estoque/requisicoes/`).
   - **Governança & Reposição (Semanal / Mensal):** `Inventário` (`/estoque/inventario/`), `Compras (BOM)` (`/estoque/compras/`) e `Cadastros` (`/estoque/cadastros/`).
3. **Transparência Sanitária Radical:** em TODO o módulo, **Saldo Útil (Vigente)** jamais é confundido com **Saldo Vencido / Quarentena**. O sistema sempre distingue contabilmente o que está fisicamente na câmara do que está sanitariamente liberado para a cozinha (ANVISA RDC 216).
4. **Zero Duplicação de Navegação:**
   - A sub-navegação (`_estoque_nav.html`) contém **somente domínios (substantivos)** com badges de pendência.
   - Ações de criação ficam agrupadas em **um único botão primário contextual** no canto superior direito do header (na Visão Geral: dropdown `+ Nova Operação` com *Entrada de NF-e*, *Registrar Perda/Avaria*, *Transferir Lote* e *Abrir Inventário*; nas telas específicas: apenas o CTA daquela tela, ex.: `+ Nova Entrada de NF-e`).
   - Páginas filhas usam **breadcrumb compacto** (`Estoque / Catálogo / Arroz Agulhinha`) em vez de botões duplicados `← Voltar ao Painel`.

### 3.2. Nova Topologia de Navegação do Módulo Estoque

```mermaid
flowchart TD
    Root["Navbar Global: Estoque (/estoque/)"] --> Header["Header Unificado + Breadcrumb + Botão '+ Nova Operação'"]
    Header --> Nav["Sub-nav Limpa (6 Pilares + Badges Dinâmicos)"]

    Nav --> T1["1. Visão Geral (/estoque/)"]
    Nav --> T2["2. Catálogo & Lotes (/estoque/insumos/)"]
    Nav --> T3["3. Movimentações (/estoque/movimentacoes/)"]
    Nav --> T4["4. Cozinha (/estoque/requisicoes/)"]
    Nav --> T5["5. Inventário (/estoque/inventario/)"]
    Nav --> T6["6. Compras & Cadastros"]

    T1 --> T1a["4 KPIs Acionáveis (Capital Útil/Vencido, Validade, Ruptura, Pendências)"]
    T1 --> T1b["Inbox de Prioridades (Abas: Vencidos | Vencendo 7d | Ruptura)"]
    T1 --> T1c["Mapa das Câmaras/Locais + Pulso do Ledger (5 últimos)"]

    T2 --> T2a["Sub-aba: Por Insumo (/estoque/insumos/) — Paginado + Cobertura"]
    T2 --> T2b["Sub-aba: Por Lote FEFO (/estoque/lotes/) — Quarentena/Transferência/Baixa"]
    T2 --> T2c["Detalhe do Insumo (/estoque/insumos/<pk>/lotes/)"]

    T3 --> T3a["Sub-aba: Livro-Razão Global (/estoque/movimentacoes/) + CSV"]
    T3 --> T3b["Sub-aba: Notas Fiscais (/estoque/entradas/) + Nova NF-e"]
    T3 --> T3c["Sub-aba: Perdas & Avarias (/estoque/avarias/) + Nova Avaria"]

    T4 --> T4a["Lista Paginada + Cardápios Sem Requisição (Colapsável)"]
    T4 --> T4b["Detalhe (/estoque/requisicoes/<pk>/) + Romaneio Imprimível + Cancelar"]

    T5 --> T5a["Lista Filtrável de Auditorias (/estoque/inventario/)"]
    T5 --> T5b["Contagem Cega 2 Etapas (/estoque/inventario/<pk>/)"]

    T6 --> T6a["Compras & MRP/BOM (/estoque/compras/ | alias /administracao/compras/)"]
    T6 --> T6b["Fornecedores (/estoque/cadastros/fornecedores/)"]
    T6 --> T6c["Locais & Câmaras (/estoque/cadastros/locais/)"]
```

### 3.3. Regra de Badges Dinâmicos na Sub-nav (`_estoque_nav.html`)

Um helper leve com 1 única query agregada (ou cache de request) popula badges objetivos na sub-nav:
- `Catálogo & Lotes`: badge vermelho com contagem de **lotes vencidos ativos** (`> 0`) ou âmbar se houver vencendo em 7d.
- `Cozinha`: badge âmbar com contagem de **requisições pendentes** (`RASCUNHO` + `SEPARADA` para hoje/futuro).
- `Inventário`: badge azul se houver **inventário `ABERTO` em andamento** (lembrando a equipe de concluir!).

---

## 4. Especificação Detalhada de Cada Tela (Wireframes + Comportamento + Contratos)

### 4.1. Tela 1 — Visão Geral / Cockpit Executivo (`GET /estoque/`)

**Objetivo:** Permitir que o almoxarife ou gestor nutricional entenda a saúde completa do almoxarifado em **menos de 5 segundos** e aja diretamente sobre exceções, **sem nunca renderizar uma tabela com 48+ insumos**.

```text
+-----------------------------------------------------------------------------------+
| [📦 Almoxarifado & Controle de Estoque]                     [+ Nova Operação v]   |
|  Subtítulo conciso                                          ├─ 📥 Entrada NF-e    |
|                                                             ├─ 🔁 Transferir Lote |
| [Visão Geral*] [Catálogo & Lotes (51!)] [Movimentações]     ├─ ⚠️ Registrar Perda |
| [Cozinha (2)]  [Inventário]             [Compras] [Cadastros├─ 📋 Novo Inventário |
+-----------------------------------------------------------------------------------+
| [BANNER CONDICIONAL — só aparece se lotes_vencidos > 0]                           |
| 🚨 ATENÇÃO SANITÁRIA: 51 lotes ativos venceram (R$ 84.927,20 em 30 insumos).      |
|    21 insumos estão com saldo útil ZERADO.    [Revisar & Dar Baixa Sanitária ->]  |
+-----------------------------------------------------------------------------------+
| +-----------------+ +-----------------+ +-----------------+ +-------------------+ |
| | CAPITAL ÚTIL    | | SAÚDE SANITÁRIA | | RUPTURA / MÍN.  | | OPERAÇÃO HOJE     | |
| | R$ 108.636,80   | | 51 vencidos     | | 21 críticos     | | 0 req. pendentes  | |
| | (+R$84,9k venc) | | 0 venc. em 7d   | | 21 sem saldo út.| | 0 movs. hoje      | |
| | [Ver Lotes ->]  | | [Tratar FEFO ->]| | [Ir p/ Compras] | | [Ver Ledger ->]   | |
| +-----------------+ +-----------------+ +-----------------+ +-------------------+ |
+-----------------------------------------------------------------------------------+
| [BUSCA RÁPIDA GLOBAL: "Ir para insumo, SKU, lote ou nº NF..." -> Enter busca]     |
+-----------------------------------------------------------------------------------+
| COLUNA ESQUERDA (lg:col-span-7)           | COLUNA DIREITA (lg:col-span-5)        |
| +---------------------------------------+ | +-----------------------------------+ |
| | CENTRAL DE EXCEÇÕES (Abas Compactas)  | | | MAPA DE CÂMARAS & LOCAIS          | |
| | [Vencidos (51)] [7 dias (0)] [Mín(21)]| | | • Despensa Seca     36 lotes  [!] | |
| | ------------------------------------- | | | • Hortifrúti 8-12°C 32 lotes  [!] | |
| | • Abacaxi Pérola | LT-43 | -41d |160kg| | | • Congelados -18°C  16 lotes  [!] | |
| |   [Dar Baixa] [Quarentena]            | | | • Resfriados 0-4°C  12 lotes  [!] | |
| | • Banana Prata   | LT-38 | -41d |180kg| | | • DML Sanitizantes   0 lotes  OK  | |
| | ... (máximo 6 linhas por aba)         | | | [Gerenciar Locais ->]             | |
| | [Ver todos os 51 lotes vencidos ->]   | | +-----------------------------------+ |
| +---------------------------------------+ | +-----------------------------------+ |
|                                           | | ÚLTIMAS MOVIMENTAÇÕES (5 linhas)  | |
|                                           | | • +120kg Arroz | NF-104 | 10:15   | |
|                                           | | • -45kg Acém   | REQ-09 | 09:40   | |
|                                           | | [Abrir Livro-Razão Completo ->]   | |
|                                           | +-----------------------------------+ |
+-----------------------------------------------------------------------------------+
```

**Regras de Retrocompatibilidade com Testes Existentes (`core/tests/test_estoque_fase4.py`):**
- `test_dashboard_estoque_permissao_e_renderizacao` (linhas 100-123) verifica em `GET /estoque/`:
  - `"Almoxarifado"`, `"Controle de Estoque"`, `"kpis"` no contexto com `"capital_imobilizado_reais" >= 0`, e `assertContains(resp_ok, "Feijão Carioca Tipo 1")`.
- `test_dashboard_estoque_filtros_busca` (linhas 124-137) verifica `GET /estoque/?q=Carioca` e `GET /estoque/?q=InsumoInexistente999` com `"Nenhum insumo encontrado"`.
- **Solução elegante de compatibilidade:**
  1. Manter o bloco de **Busca Rápida Global** em `/estoque/`: quando `q`, `categoria` ou `status` forem passados na query string de `/estoque/`, exibir um card limpo de "Resultados da Busca Rápida" (paginado, 10 itens) inline logo abaixo da barra de busca (ou exibir um resumo compacto "Top 5 insumos" / "Catálogo em destaque" quando a base for pequena, ex. `<= 10` insumos como em testes unitários, ou um card compacto com link "Ver catálogo completo (48 insumos) →").
  2. Manter as chaves antigas em `kpis` (`valor_total_imobilizado`, `capital_imobilizado_reais`, `total_abaixo_minimo`, `total_lotes_criticos`, `lotes_vencendo_7_dias`, `total_movimentacoes_hoje`) **e adicionar** as novas chaves precisas (`capital_util_reais`, `capital_vencido_reais`, `total_lotes_vencidos`, `total_insumos_sem_saldo_util`, `total_insumos_abaixo_minimo_util`, `total_requisicoes_pendentes`), garantindo que nenhum teste legado quebre!

---

### 4.2. Tela 2 — Catálogo de Insumos (`GET /estoque/insumos/`) & Gestão Global de Lotes (`GET /estoque/lotes/`)

**Switcher segmentado no topo da página:** `[📦 Por Insumo (48)]` | `[🏷️ Por Lote FEFO (96)]`

#### 4.2.1. Sub-visão `Por Insumo` (`/estoque/insumos/`)
- **Ação Primária no Header:** `[+ Novo Insumo]` (`/estoque/insumos/novo/`).
- **Barra de Filtros Limpa (1 linha):**
  - Busca (`q`: nome ou SKU)
  - Categoria (`categoria`)
  - Local/Câmara (`local`: filtra insumos que possuem lotes ativos naquele local)
  - Saúde de Estoque (`status`: `Todos`, `Crítico (Útil ≤ Mín.)`, `Sem Saldo Útil (0)`, `Com Lotes Vencidos`, `Saudável`)
  - Ordenação (`ordem`: `Pior Saúde Primeiro` [default inteligente!], `Nome A-Z`, `Menor Cobertura`, `Maior Valor Imobilizado`, `Próximo Vencimento`).
- **Tabela Paginada (`20` insumos por página, via `django.core.paginator.Paginator`):**
  - Colunas:
    1. **Insumo / SKU** (link clicável para `/estoque/insumos/<pk>/lotes/` + badge `FC` se `> 1.000`).
    2. **Categoria** (chip compacto).
    3. **Saldo Útil vs Mínimo** (número em destaque + mini barra de progresso visual `% cobertura` + badge vermelho secundário `⚠️ +184 kg vencidos` somente quando `saldo_vencido > 0`).
    4. **Próx. Vencimento FEFO** (data + chip `Vencido há Xd` / `Em Xd` / `OK` calculado em 1 subquery `Min`).
    5. **PMP & Valor Útil** (`R$ 5,20/kg` + subtítulo `Total R$ 6.500,00`).
    6. **Ações** (botão principal `Lotes` + menu compacto `⋯`: *Editar Insumo*, *Registrar Entrada*, *Desativar*).
- **Performance SQL (Zero N+1):** 1 única queryset com `annotate()`:
  - `saldo_valido = Coalesce(Sum("lotes__quantidade_atual", filter=Q(lotes__status=ATIVO, lotes__quantidade_atual__gt=0, lotes__data_validade__gte=hoje)), 0)`
  - `saldo_vencido = Coalesce(Sum("lotes__quantidade_atual", filter=Q(lotes__status=ATIVO, lotes__quantidade_atual__gt=0, lotes__data_validade__lt=hoje)), 0)`
  - `prox_validade = Min("lotes__data_validade", filter=Q(lotes__status=ATIVO, lotes__quantidade_atual__gt=0, lotes__data_validade__gte=hoje))`
  - `qtd_lotes_ativos = Count("lotes", filter=Q(lotes__status=ATIVO, lotes__quantidade_atual__gt=0), distinct=True)`

#### 4.2.2. Sub-visão `Por Lote (FEFO)` (`/estoque/lotes/`)
- **Filtros:** busca (`q`: número do lote, nome do insumo ou nº NF), `local`, `status` (`ATIVO`, `QUARENTENA`, `VENCIDO`, `ESGOTADO`, `REJEITADO`), `validade` (`vencido`, `7d`, `30d`, `vigente`), `fornecedor`.
- **Paginação:** `25` lotes/página ordenados por `data_validade ASC`.
- **Ações Inline (via Modais acessíveis com `POST` + CSRF):**
  1. **🔁 Transferir Local:** abre modal listando `AlmoxarifadoLocal` ativos (exceto o atual) + motivo → chama `StockEngineService.transferir_lote_local()`.
  2. **🧪 Quarentena / Liberar:** alterna `ATIVO <-> QUARENTENA` com justificativa obrigatória (registra trilha auditável).
  3. **🗑️ Baixa Sanitária Rápida:** pré-preenche descarte total ou parcial do lote vencido com tipo `SAIDA_VALIDADE` (ou `SAIDA_AVARIA`/`SAIDA_DESCARTE_CONTAMINACAO`), gravando no ledger e atualizando `status=VENCIDO`/`ESGOTADO`.
- **Ação em Massa (para resolver cenários como os 51 lotes vencidos):** barra flutuante quando checkboxes de lotes vencidos estiverem marcados → **"Dar Baixa Sanitária nos X Lotes Vencidos Selecionados"** (com confirmação explícita + número do termo de descarte RDC 216, rodando sob `transaction.atomic()`!).

#### 4.2.3. Tela de Detalhe do Insumo (`/estoque/insumos/<pk>/lotes/`)
- Mantém os 3 cards no topo, mas corrige o Card 1 para distinguir **Saldo Útil (`X kg`)** vs **Saldo Vencido/Quarentena (`Y kg`)**, e adiciona botões rápidos no header: `Editar Insumo`, `Nova Entrada para este Insumo` (pré-seleciona o insumo via `?insumo_id=<pk>`!), e `Registrar Perda`.
- Na tabela de lotes do insumo: adiciona coluna de ações por lote (**Transferir**, **Quarentena**, **Baixar**) e separa visualmente lotes `ATIVO` dos `ESGOTADO` (toggle "Mostrar lotes esgotados", ocultos por padrão para não poluir!).
- Corrige `{{ lotes.count }}` e `{{ movimentacoes.count }}` usando listas já avaliadas (`len()` / `|length`) + link `"Ver todo o histórico no Livro-Razão →"` apontando para `/estoque/movimentacoes/?insumo=<pk>`.

---

### 4.3. Tela 3 — Hub de Movimentações (`/estoque/movimentacoes/`, `/estoque/entradas/`, `/estoque/avarias/`)

**Switcher segmentado no topo:** `[📑 Livro-Razão (Ledger)]` | `[📥 Notas Fiscais]` | `[⚠️ Perdas & Avarias]`

#### 4.3.1. Livro-Razão Global (`/estoque/movimentacoes/`)
- **Filtros:** período (`data_inicio`, `data_fim`), `tipo` (todos os 9 valores de `TipoMovimentacaoEstoque`), `insumo` (select/autocomplete), `local` (`local_origem` OU `local_destino`), `operador`, busca livre (`q`: documento fiscal, lote ou observação).
- **Resumo no topo do filtro:** Total de lançamentos filtrados, Soma Financeira de Entradas (`R$`), Soma de Saídas Produção (`R$`) e Soma de Perdas/Ajustes (`R$`).
- **Tabela Paginada (`25`/pág):** Data/Hora, Tipo (com badge padronizado via helper semântico), Insumo + Lote, Origem → Destino (exibe `Câmara Fria → Cozinha` ou `Despensa Seca → Congelados` em transferências!), Quantidade com sinal contábil correto (`+` para `ENTRADA_*` e `AJUSTE_INVENTARIO_SOBRA`; `-` para `SAIDA_*` e `AJUSTE_INVENTARIO_FALTA`; `⇄` para `TRANSFERENCIA_ENTRE_LOCAIS`), Saldo Antes → Depois, Valor (`R$`), Operador e Documento/Motivo.
- **Exportação:** botão **`Exportar CSV`** (`/estoque/movimentacoes/exportar-csv/`) respeitando exatamente os filtros ativos e usando proteção contra *CSV Formula Injection* (sanitização de prefixos `=`, `+`, `-`, `@`, `\t`, `\r` já adotada em `analytics_service.py`).

#### 4.3.2. Histórico de Notas Fiscais (`/estoque/entradas/`) + Nova Entrada (`/estoque/entradas/nova/`)
- **Listagem (`/estoque/entradas/`):** agrupa `LoteInsumo`/`MovimentacaoEstoque` (ou consulta o novo modelo `NotaFiscalEntrada` na Fase 2) exibindo: Nº NF, Chave NF-e (abreviada com cópia), Fornecedor, Data, Qtd de Lotes/Itens, Valor Total (`R$`), Operador e expansão/detalhe dos lotes gerados. Botão primário: **`+ Nova Entrada de NF-e`**.
- **Melhorias Críticas em `entrada_nf.html` (`/estoque/entradas/nova/`):**
  1. **Autocomplete de Insumo (Alpine.js + JSON `|json_script` ou API `/api/v1/estoque/insumos/busca/`):** substitui o `<select>` estático repetido por um campo pesquisável por nome ou SKU.
  2. **Auto-preenchimento inteligente ao selecionar o insumo:** exibe automaticamente a **Unidade Base** (`kg`/`L`/`un`), o **PMP atual** como referência ao lado do campo de custo (alertando se o novo custo variar > 30% do PMP — prevenção de erro de digitação como `520,00` em vez de `5,20`!), e pré-seleciona o **Local de Armazenamento Padrão** do insumo (`insumo.local_armazenamento_padrao` ou mapeamento por categoria: `CARNES_AVES` → Congelados, `HORTIFRUTI`/`FRUTAS` → Área Hortifrúti, `LATICINIOS_OLEOS` → Resfriados, `GRAOS_CEREAIS` → Despensa Seca).
  3. **Campo `Data de Fabricação` (opcional):** adicionar o input `item_fabricacao[]` já suportado pelo backend (`estoque_views.py:152`) e validar `data_validade >= hoje` (com alerta se validade < 7 dias) e `data_fabricacao <= data_validade`.
  4. **Prevenção de Perda de Formulário:** validação inline no frontend (impedindo submit com linhas vazias ou validade passada) e, em caso de erro de backend, re-renderizar o template com os dados submetidos preservados (ou submeter via `fetch` JSON com CSRF retornando erros estruturados por linha, redirecionando somente no sucesso!).
  5. **Prevenção de Duplicidade Fiscal:** validar unicidade de `(fornecedor, numero_nota_fiscal)` e `chave_acesso_nfe` (quando informada).

#### 4.3.3. Histórico de Perdas & Avarias (`/estoque/avarias/`) + Novo Registro (`/estoque/avarias/nova/`)
- **Listagem (`/estoque/avarias/`):** 3 KPIs rápidos do mês (Total Descartado `R$`, Total de Ocorrências, Principal Causa) + tabela paginada de todas as movimentações em `[SAIDA_AVARIA, SAIDA_VALIDADE, SAIDA_DESCARTE_CONTAMINACAO]`. Botão primário: **`+ Registrar Perda / Avaria`**.
- **Melhorias Críticas em `avaria_form.html` (`/estoque/avarias/nova/`):**
  1. **Seleção em 2 etapas (ou busca com filtro):** Step 1: escolher Insumo (com autocomplete) OU filtrar por Local / "Somente Lotes Vencidos" → Step 2: seleciona apenas os lotes daquele insumo (exibindo cards/opções com validade, local, saldo disponível e badge `VENCIDO` se aplicável).
  2. **Atalho de Baixa Total:** botão `"Usar saldo total do lote (X kg)"` + validação dinâmica `max="{{ saldo_lote }}"` + cálculo ao vivo do **Impacto Financeiro (`R$`)** antes de confirmar.
  3. **Mapeamento Contábil Correto:** o select `tipo_perda` envia códigos estruturados que mapeiam corretamente para `SAIDA_VALIDADE`, `SAIDA_DESCARTE_CONTAMINACAO` ou `SAIDA_AVARIA` no `StockEngineService.registrar_perda_avaria()`.

---

### 4.4. Tela 4 — Requisições da Cozinha (`/estoque/requisicoes/` e `/estoque/requisicoes/<pk>/`)

- **Listagem (`/estoque/requisicoes/`):**
  - Remover o corte silencioso `[:30]` → usar paginação real (`20`/pág).
  - Substituir `{{ req.itens.count }}` por `annotate(total_itens=Count("itens"))` (elimina até 30 queries N+1!).
  - Painel de `Cardápios Planejados Sem Requisição`: mostrar contador real total (ex.: `12 cardápios sem ordem`) em painel colapsável, permitindo ajustar o campo **`Comensais Previstos`** (pré-preenchido com a projeção IA P85) **antes** de clicar em `Gerar Requisição FTP`.
- **Detalhe (`/estoque/requisicoes/<pk>/`):**
  - **Fluxo de Estados Completo:**
    - Se `RASCUNHO` ou `SEPARADA`: permitir **Editar Comensais** (recalculando os `ItemRequisicaoProducao` via FTP), **Cancelar Requisição** (transição para `CANCELADA` com justificativa) e **Imprimir Romaneio de Separação** (layout `@media print` agrupado por `AlmoxarifadoLocal`, listando exatamente qual lote e quanto retirar de cada câmara!).
    - Se houver **Déficit de Estoque**: para cada item em déficit, exibir o motivo claro (*ex.: "Faltam 25 kg — há 180 kg em lotes vencidos que foram bloqueados pelo FEFO"*) + botão direto **"Dar Entrada de NF-e"** ou **"Abrir Planejamento de Compras"**.
  - Agrupamento visual opcional na tela: toggle `Ver por Insumo` | `Agruppar por Câmara/Local`.

---

### 4.5. Tela 5 — Auditoria & Inventário Físico (`/estoque/inventario/` e `/estoque/inventario/<pk>/`)

- **Listagem (`/estoque/inventario/`):**
  - Ativar a barra de filtros (`local`, `status`, período) usando `status_choices` que já está no contexto.
  - Paginação (`15`/pág).
  - Modal de abertura acessível (`role="dialog"`, `aria-modal="true"`, `Escape`) com opção **`Contagem Cega (Recomendado)`** marcada por padrão (oculta saldo do sistema durante a coleta física) e validação impedindo abrir dois inventários `ABERTO` simultâneos para o mesmo local.
- **Contagem & Conciliação (`/estoque/inventario/<pk>/`):**
  - **Fluxo em 2 Etapas Claras (`ABERTO → CONCILIADO → APROVADO`, além de `CANCELADO`):**
    1. **Etapa 1 — Coleta Física (`ABERTO`):**
       - `saldo_fisico_contado` inicia como `None` (vazio), não pré-preenchido com `saldo_sistema_congelado`.
       - Barra de progresso no topo (`14 / 36 lotes contados — 39%`) + barra de busca instantânea client-side (filtra linhas por nome do insumo, SKU ou número do lote sem recarregar a página!) + filtro rápido (`Todos` | `Não Contados` | `Com Divergência`).
       - Se `modo_cego=True`, colunas `Saldo Sistema`, `Divergência` e `Impacto (R$)` ficam **ocultas** na etapa de coleta para eliminar viés de confirmação.
       - Botões: `Salvar Rascunho`, `Finalizar Coleta (Conferir Divergências)` (transita para `CONCILIADO`), e `Cancelar Inventário`.
    2. **Etapa 2 — Conciliação & Aprovação (`CONCILIADO`):**
       - Revela `Saldo Congelado`, `Contagem Física`, `Divergência` e `Impacto Financeiro (R$)`, destacando primeiro os itens divergentes (e permitindo `Voltar para Recontagem` nos itens críticos antes de aprovar!).
       - Botão **`Aprovar & Conciliar Balanço`** com modal de confirmação explícito listando o total de sobras e faltas.
  - **Proteção contra Concorrência (Fix BUG-03):**
    - Ativar `InventarioBloqueadoError` em `StockEngineService` (`registrar_entrada_nf`, `debitar_insumo_fefo`, `registrar_perda_avaria`, `transferir_lote_local`) quando o `local` estiver com inventário `status__in=[ABERTO, CONCILIADO]`, exibindo aviso claro *"O local X está em inventário aberto (INV-...); finalize ou cancele o inventário antes de movimentar lotes deste local"*.
    - Adicionalmente, na aprovação do inventário, calcular `delta = it.quantidade_contada - lote_locked.quantidade_atual` (em vez de confiar no valor congelado caso uma movimentação administrativa tenha ocorrido).

---

### 4.6. Tela 6 — Compras & Suprimentos Integrado (`/estoque/compras/`) + Cadastros Mestres (`/estoque/cadastros/`)

#### 4.6.1. Reintegração de Compras & Suprimentos (`ProcurementDashboardView`)
- **Problema atual:** `/administracao/compras/` está órfão e restrito a `PermissaoAdminMixin`.
- **Solução:**
  1. Adicionar rota oficial `/estoque/compras/` (`name="estoque_compras"`) e manter `/administracao/compras/` (`name="admin_compras"`) como alias retrocompatível (mesmo padrão usado em Cardápios em `core/urls.py:61-68`).
  2. Trocar `PermissaoAdminMixin` por `PermissaoEstoqueMixin` em `ProcurementDashboardView`, `ProcurementCalculateAPIView`, `ProcurementUpdateStockAPIView`, `ProcurementExportExcelView` e `ProcurementExportPDFView` (note que em `core/permissions.py:62`, `funcionario_pode_estoque` já concede acesso tanto para `pode_acessar_estoque=True` quanto para `pode_acessar_admin=True`, preservando 100% do acesso dos administradores!).
  3. Substituir a barra de navegação hardcoded obsoleta em `templates/administracao/compras_suprimentos.html:40-47` por `{% include "estoque/_estoque_nav.html" with active_menu="compras" %}` e remover o botão duplicado `alternarTemaAdmin()` (migrado para `base.html`).
  4. **Ajuste de Regra em `ProcurementService.calcular_ordem_compras()` (`core/services/procurement_service.py:206`):** usar o **saldo válido vigente** (lotes `ATIVO` com `data_validade >= hoje`) como `estoque_atual` base do cálculo de compras (com tooltip avisando se há saldo vencido excluído do cálculo), evitando que o ERP deixe de comprar abacaxi/alface/batata achando que os lotes vencidos podem ser servidos!

#### 4.6.2. Cadastros Estruturais dentro do Módulo Estoque (`/estoque/cadastros/`)
Elimina a dependência do `/admin/` para a operação diária do almoxarifado:
- **Insumos (`/estoque/insumos/novo/`, `/estoque/insumos/<pk>/editar/`):** `InsumoForm` validando `codigo_sku` (uppercase/slug único), `nome`, `categoria`, `unidade_base`, `fator_correcao (>= 1.000)`, `fator_coccao (> 0)`, `estoque_minimo (>= 0)`, `lead_time_dias`, `local_armazenamento_padrao` e `ativo`. (Campos `estoque_atual` e `custo_unitario` são **somente leitura** na edição para preservar a integridade do livro-razão — só se alteram via NF-e, inventário ou baixa!).
- **Fornecedores (`/estoque/cadastros/fornecedores/`):** listagem paginada com busca por nome/CNPJ/contrato + criação/edição (`FornecedorForm`) + contador de NFs recebidas e botão ativar/desativar.
- **Locais & Câmaras Térmicas (`/estoque/cadastros/locais/`):** cards visuais por local mostrando tipo, temperatura alvo (`-18°C`, `0-4°C`, `8-12°C`), capacidade `m³`, total de lotes ativos, lotes vencidos e valor imobilizado + criação/edição (`AlmoxarifadoLocalForm`).

---

## 5. Arquitetura de Código, Models, Services, Views, URLs e APIs

### 5.1. Evolução de Modelos & Migrations (100% Retrocompatíveis)

Nenhuma coluna existente será removida ou renomeada (preservando 100% de compatibilidade com migrations anteriores e testes):

1. **`Insumo` (`core/models.py`):**
   - Adicionar `local_armazenamento_padrao = models.ForeignKey("AlmoxarifadoLocal", on_delete=models.SET_NULL, null=True, blank=True, related_name="insumos_padrao", help_text="Local/câmara sugerido automaticamente ao receber NF-e deste insumo.")`.
2. **`InventarioEstoque` (`core/models.py`):**
   - Adicionar `modo_cego = models.BooleanField(default=True, help_text="Quando ativo, oculta o saldo do sistema durante a etapa de contagem física.")`.
3. **`NotaFiscalEntrada` (Novo Modelo Normalizado — Fase 2):**
   - Campos: `fornecedor` (FK `PROTECT`), `numero_nota_fiscal` (`CharField(60)`), `chave_acesso_nfe` (`CharField(44)`, `blank=True`, `db_index=True`), `data_emissao` (`DateField`), `data_recebimento` (`DateTimeField(auto_now_add=True)`), `valor_total` (`DecimalField(12, 2)`), `operador` (FK `PROTECT`), `observacoes` (`TextField`).
   - Constraints: `UniqueConstraint(fields=["fornecedor", "numero_nota_fiscal"], name="unique_nf_fornecedor_numero")` e `UniqueConstraint(fields=["chave_acesso_nfe"], condition=~Q(chave_acesso_nfe=""), name="unique_chave_acesso_nfe_nao_vazia")`.
   - Em `LoteInsumo`: adicionar FK opcional `nota_fiscal = models.ForeignKey(NotaFiscalEntrada, on_delete=models.PROTECT, null=True, blank=True, related_name="lotes")` (mantendo `numero_nota_fiscal` e `chave_acesso_nfe` sincronizados para compatibilidade).
4. **Índices de Performance:**
   - Em `LoteInsumo.Meta.indexes`: `models.Index(fields=["local_armazenamento", "status", "data_validade"], name="idx_lote_local_status_val")`.
   - Em `MovimentacaoEstoque`: propriedades helper semânticas `sinal_contabil` (`"+"`, `"-"`, `"⇄"`), `is_entrada` (`bool`), `is_saida` (`bool`) e `classe_cor_texto` para eliminar toda lógica frágil de string em templates.

### 5.2. Evolução dos Serviços (`core/services/`)

1. **`StockEngineService` (`core/services/stock_engine_service.py`):**
   - **`obter_resumo_kpis_almoxarifado()`:**
     - Separar `capital_util_reais` (lotes `ATIVO` + `data_validade >= hoje`) de `capital_vencido_reais` (lotes `ATIVO` + `data_validade < hoje`) e `capital_quarentena_reais` (lotes `QUARENTENA`).
     - Manter `capital_imobilizado_reais` / `valor_total_imobilizado` compatíveis (documentar claramente ou apontar `capital_util_reais` no card principal + breakdown explícito de vencidos).
     - Calcular `total_lotes_vencidos`, `total_insumos_abaixo_minimo_util`, `total_insumos_sem_saldo_util` e `total_requisicoes_pendentes` via agregações SQL únicas.
   - **`obter_resumo_por_local()` (Novo):** retorna 1 query agregada com resumo de cada `AlmoxarifadoLocal` ativo (`lotes_ativos`, `lotes_vencidos`, `lotes_vencendo_7d`, `valor_util`, `valor_vencido`).
   - **`registrar_perda_avaria(..., tipo_movimentacao: Optional[str] = None)`:** aceitar `tipo_movimentacao` explícito validado em `{SAIDA_AVARIA, SAIDA_VALIDADE, SAIDA_DESCARTE_CONTAMINACAO}` (default `SAIDA_AVARIA` para compatibilidade total).
   - **`alterar_status_quarentena_lote(lote_id, colocar_em_quarentena: bool, operador, motivo: str)` (Novo):** bloqueia/libera lote sanitariamente com validação e log.
   - **`baixar_lotes_vencidos_em_massa(lote_ids: List[int], operador, termo_descarte: str)` (Novo):** transação atômica com locks ordenados (`insumo_id, lote_id`), zera `quantidade_atual`, marca `status=StatusLote.VENCIDO`, decrementa `Insumo.estoque_atual` e grava `MovimentacaoEstoque(tipo=SAIDA_VALIDADE)` para cada lote.
   - **`_verificar_bloqueio_inventario(local_id: int)` (Novo):** consulta `InventarioEstoque.objects.filter(local_id=local_id, status__in=[ABERTO, CONCILIADO]).first()` e levanta `InventarioBloqueadoError` quando aplicável.
   - **`sincronizar_status_lotes_vencidos()` (Novo + Management Command `verificar_validades_estoque`):** rotina idempotente de diagnóstico/marcação e reconciliação de divergências `Insumo.estoque_atual` vs soma de lotes.
2. **`KitchenRequisitionService` (`core/services/kitchen_requisition_service.py`):**
   - **`atualizar_comensais_requisicao(requisicao_id, novos_comensais, operador)` (Novo):** recalcula itens enquanto `status in (RASCUNHO, SEPARADA)`.
   - **`cancelar_requisicao(requisicao_id, operador, motivo)` (Novo):** transita para `CANCELADA` (bloqueando se já `ENTREGUE`).
   - **`obter_romaneio_por_local(requisicao_id)` (Novo):** agrupa itens + lotes FEFO recomendados por `AlmoxarifadoLocal` para separação otimizada na câmara.

### 5.3. Modularização de Views (`core/views/estoque_views.py` → pacote `core/views/estoque/`)

Hoje `core/views/estoque_views.py` tem `640` linhas concentrando 7 views heterogêneas. Ao adicionar os novos recursos, o arquivo passaria de `1.800` linhas. A reestruturação recomenda desmembrar em pacote coeso (mantendo re-exports em `core/views/__init__.py` para 100% de compatibilidade):

```text
core/views/estoque/
├── __init__.py          # Re-exporta todas as CBVs (compatível com core/urls.py e testes)
├── mixins.py            # EstoqueNavBadgesMixin (injeta contadores da sub-nav em 1 query)
├── dashboard.py         # EstoqueHubDashboardView (Cockpit Executivo + Busca Rápida)
├── catalogo.py          # InsumoListView, InsumoCreateUpdateView, LoteGlobalListView,
│                        # InsumoLotesDetailView, TransferirLoteView, QuarentenaLoteView,
│                        # BaixaVencidosLoteView, EstoqueAutocompleteAPIView
├── movimentacoes.py     # MovimentacaoLedgerListView, ExportarLedgerCSVView,
│                        # NotaFiscalListView, EntradaNotaFiscalView,
│                        # AvariaListView, RegistroAvariaView
├── requisicoes.py       # RequisicoesProducaoListView, RequisicaoProducaoDetailView,
│                        # RequisicaoEditarComensaisView, RequisicaoCancelarView,
│                        # RequisicaoRomaneioPrintView
├── inventario.py        # InventarioEstoqueListView, InventarioContagemView,
│                        # InventarioCancelarView
└── cadastros.py         # FornecedorListView, FornecedorCreateUpdateView,
                         # LocalArmazenamentoListView, LocalArmazenamentoCreateUpdateView
```

### 5.4. Mapa Completo de URLs (Antes vs. Depois)

| URL | Name (`core:...`) | Status | Propósito |
| :--- | :--- | :---: | :--- |
| `/estoque/` | `estoque_hub` | **Refatorada** | Cockpit Executivo & Central de Exceções (com busca rápida compatível) |
| `/estoque/insumos/` | `estoque_insumos` | **Nova** | Catálogo paginado de insumos com Saldo Útil vs Vencido, cobertura e filtros |
| `/estoque/insumos/novo/` | `estoque_insumo_novo` | **Nova** | Cadastro de novo insumo (`InsumoForm`) |
| `/estoque/insumos/<int:pk>/editar/` | `estoque_insumo_editar` | **Nova** | Edição de metadados de insumo (FC, FCoc, mínimo, local padrão) |
| `/estoque/insumos/<int:pk>/lotes/` | `estoque_insumo_lotes` | **Refatorada** | Lotes FEFO + ações de lote + extrato do insumo |
| `/estoque/lotes/` | `estoque_lotes` | **Nova** | Visão global paginada de lotes FEFO (filtro por validade, status, local) |
| `/estoque/lotes/<int:pk>/transferir/` | `estoque_lote_transferir` | **Nova (POST)** | Expõe `StockEngineService.transferir_lote_local()` |
| `/estoque/lotes/<int:pk>/quarentena/` | `estoque_lote_quarentena` | **Nova (POST)** | Coloca/libera lote em quarentena sanitária |
| `/estoque/lotes/baixa-vencidos/` | `estoque_lotes_baixa_vencidos` | **Nova (POST)** | Baixa sanitária individual ou em massa (`SAIDA_VALIDADE`) |
| `/estoque/movimentacoes/` | `estoque_movimentacoes` | **Nova** | Livro-Razão Global paginado e filtrável |
| `/estoque/movimentacoes/exportar-csv/` | `estoque_movimentacoes_csv` | **Nova (GET)** | Exportação CSV segura contra Formula Injection |
| `/estoque/entradas/` | `estoque_entradas` | **Nova** | Histórico consolidado de Notas Fiscais recebidas |
| `/estoque/entradas/nova/` | `estoque_entrada_nf` | **Refatorada** | Formulário ergonômico com autocomplete, local padrão, `data_fabricacao` e anti-duplicidade |
| `/estoque/avarias/` | `estoque_avarias` | **Nova** | Histórico + KPIs de perdas sanitárias (RDC 216) |
| `/estoque/avarias/nova/` | `estoque_avaria_nova` | **Refatorada** | Formulário com filtro de insumo/lote, saldo máximo e tipo contábil correto |
| `/estoque/requisicoes/` | `estoque_requisicoes` | **Refatorada** | Fila paginada + cardápios pendentes com ajuste de comensais |
| `/estoque/requisicoes/<int:pk>/` | `estoque_requisicao_detail` | **Refatorada** | Diagnóstico FEFO, dispensa, edição de comensais e cancelamento |
| `/estoque/requisicoes/<int:pk>/romaneio/` | `estoque_requisicao_romaneio` | **Nova** | Romaneio de separação imprimível agrupado por câmara/local |
| `/estoque/inventario/` | `estoque_inventario` | **Refatorada** | Lista filtrável e paginada de auditorias físicas |
| `/estoque/inventario/<int:pk>/` | `estoque_inventario_contagem` | **Refatorada** | Contagem cega em 2 etapas + busca instantânea + proteção de concorrência |
| `/estoque/inventario/<int:pk>/cancelar/` | `estoque_inventario_cancelar` | **Nova (POST)** | Cancelamento auditado de inventário aberto |
| `/estoque/compras/` | `estoque_compras` | **Nova (Alias)** | Reintegra `ProcurementDashboardView` ao Estoque (mantendo `admin_compras`) |
| `/estoque/cadastros/fornecedores/` | `estoque_fornecedores` | **Nova** | CRUD operacional de Fornecedores Licitados |
| `/estoque/cadastros/locais/` | `estoque_locais` | **Nova** | CRUD e mapa térmico de Locais/Câmaras de Armazenamento |
| `/api/v1/estoque/insumos/busca/` | `api_estoque_insumos_busca` | **Nova (GET)** | Autocomplete JSON de insumos (retorna SKU, unidade, PMP, local padrão) |
| `/api/v1/estoque/lotes/busca/` | `api_estoque_lotes_busca` | **Nova (GET)** | Autocomplete JSON de lotes filtrável por `insumo_id`, `local_id` e `somente_vencidos` |

---

## 6. Design System, Padronização Visual e Acessibilidade

1. **Alternador de Tema Universal em `templates/base.html`:** mover o botão Sol/Lua para o cabeçalho global (ao lado do perfil do usuário) e remover os botões duplicados em `compras_suprimentos.html`, `dashboard_live.html`, etc.
2. **Regra `[x-cloak]` Global em `templates/base.html`:** adicionar `[x-cloak] { display: none !important; }` no `<style>` do `<head>`, eliminando flash de modais Alpine.js em todas as telas do sistema.
3. **Semântica Unificada de Cores no Estoque:**
   - **Cor primária do módulo:** Âmbar (`amber-600` / `amber-500`) para ações principais de almoxarifado e aba ativa.
   - **Positivo / Vigente / Entrada / Sobra:** Esmeralda (`emerald-600` / `dark:emerald-400`).
   - **Atenção / Vencimento ≤ 7d / Quarentena / Pendente:** Âmbar (`amber-600` / `dark:amber-400`).
   - **Crítico / Vencido / Ruptura / Saída Avaria / Falta:** Rosa/Vermelho (`rose-600` / `dark:rose-400`).
   - **Transferência / Conciliação / Informativo:** Azul (`sky-600` / `dark:sky-400`).
   - **Neutro / Esgotado / Cancelado:** Ardósia (`zinc-500` / `dark:slate-400`).
4. **Acessibilidade WCAG AA:**
   - Todo modal (transferência, quarentena, baixa de vencidos, abertura de inventário) deve possuir `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, foco inicial no primeiro campo e fechamento via `Escape`.
   - Toda tabela extensa deve usar `thead` sticky (`sticky top-0`), alinhamento tabular numérico (`font-mono tabular-nums`), e paginação padronizada (partial reutilizável `templates/estoque/_pagination.html`).
   - Todos os botões apenas com ícone (`✕`, `⋯`) devem possuir `aria-label`.

---

## 7. Roadmap de Execução Incremental (Fases, Commits e Critérios de Aceite)

A implementação deverá ser dividida em **5 fases independentes e testáveis**, garantindo que a suíte de testes permaneça 100% verde a cada commit:

### Fase 0 — Saneamento de Integridade Sanitária, Performance & Bugs P0 (1 commit)
- **Escopo:**
  - Corrigir `StockEngineService.obter_resumo_kpis_almoxarifado()` separando `capital_util_reais`, `capital_vencido_reais`, `total_lotes_vencidos`, `total_insumos_abaixo_minimo_util` e `total_insumos_sem_saldo_util` (preservando chaves legadas).
  - Corrigir mapeamento de `tipo_perda` → `SAIDA_VALIDADE` / `SAIDA_DESCARTE_CONTAMINACAO` / `SAIDA_AVARIA` em `RegistroAvariaView` e `StockEngineService.registrar_perda_avaria()`.
  - Adicionar helpers semânticos em `MovimentacaoEstoque` (`sinal_contabil`, `classe_cor_texto`) corrigindo badges de `AJUSTE_INVENTARIO_*` e `TRANSFERENCIA_ENTRE_LOCAIS`.
  - Eliminar N+1 em `RequisicoesProducaoListView` (`annotate(total_itens=Count("itens"))`) e queries redundantes `.count()` em `insumo_lotes.html`.
  - Remover vazamento de `str(e)` em `estoque_views.py:207,277`.
  - Adicionar `[x-cloak] { display: none !important; }` e alternador universal de tema em `templates/base.html`, e completar classes `dark:` residuais em `inventario_list.html` e `inventario_contagem.html`.
- **Critério de Aceite:** `python manage.py check` sem avisos; todos os 124 testes existentes passando + novos testes unitários cobrindo KPIs de lotes vencidos e classificação de `SAIDA_VALIDADE`.

### Fase 1 — Desafogamento de `/estoque/`, Nova Sub-nav, Catálogo/Lotes Paginados e Reintegração de Compras (1–2 commits)
- **Escopo:**
  - Modularizar `core/views/estoque_views.py` no pacote `core/views/estoque/` (com re-exports em `core/views/__init__.py`).
  - Redesenhar `/estoque/` (`templates/estoque/dashboard.html`) como **Cockpit Executivo + Central de Exceções + Mapa de Câmaras** (removendo o tabelão de 48 insumos da home e eliminando duplicação de CTAs).
  - Criar `/estoque/insumos/` (`InsumoListView` paginada com `annotate` de `saldo_valido`/`saldo_vencido`/`prox_validade`) e `/estoque/lotes/` (`LoteGlobalListView` paginada).
  - Refatorar `templates/estoque/_estoque_nav.html` com os 6 pilares limpos + badges dinâmicos e breadcrumb partial `_estoque_breadcrumb.html` + `_pagination.html`.
  - Reintegrar `Compras & Suprimentos` em `/estoque/compras/` (mantendo `/administracao/compras/` como alias), atualizar permissões para `PermissaoEstoqueMixin`, trocar a navbar hardcoded de `compras_suprimentos.html` por `_estoque_nav.html`, e atualizar `ProcurementService.calcular_ordem_compras()` para considerar saldo válido vigente.
- **Critério de Aceite:** `/estoque/` carrega em ≤ 1,2 altura de tela sem buraco vazio lateral; `Compras` acessível diretamente pela sub-nav do Estoque; 100% dos testes de `test_estoque_fase4.py` e `test_ia_fase5.py` passando.

### Fase 2 — Fechamento das Lacunas Operacionais (Transferência, Quarentena, Baixa de Vencidos, Ledger Global, NFs e Cadastros) (2 commits)
- **Escopo:**
  - Migration aditiva: `Insumo.local_armazenamento_padrao`, `InventarioEstoque.modo_cego`, modelo `NotaFiscalEntrada` (com constraints de unicidade) e índice `idx_lote_local_status_val`.
  - Expor na UI: **Transferência de Lote** (`/estoque/lotes/<pk>/transferir/`), **Quarentena Sanitária** (`/estoque/lotes/<pk>/quarentena/`) e **Baixa Sanitária em Massa de Vencidos** (`/estoque/lotes/baixa-vencidos/`).
  - Criar **Livro-Razão Global** (`/estoque/movimentacoes/` + `/estoque/movimentacoes/exportar-csv/`), **Histórico de Notas Fiscais** (`/estoque/entradas/`) e **Histórico de Avarias** (`/estoque/avarias/`).
  - Criar CRUDs operacionais (`InsumoForm`, `FornecedorForm`, `AlmoxarifadoLocalForm`) em `/estoque/insumos/novo|editar`, `/estoque/cadastros/fornecedores/` e `/estoque/cadastros/locais/`.
- **Critério de Aceite:** Almoxarife sem `is_staff` consegue executar 100% do ciclo (cadastrar fornecedor/local/insumo → dar entrada NF-e → transferir entre câmaras → colocar em quarentena → baixar vencido → exportar livro-razão CSV) sem nunca abrir `/admin/`.

### Fase 3 — Ergonomia Avançada de Formulários, Inventário Cego Real e Workflow de Requisições (1–2 commits)
- **Escopo:**
  - Criar APIs de autocomplete `/api/v1/estoque/insumos/busca/` e `/api/v1/estoque/lotes/busca/`.
  - Refatorar `entrada_nf.html`: autocomplete de insumo, preenchimento automático de local padrão/unidade/PMP (com alerta de variação >30%), campo `data_fabricacao`, preservação de estado em erro e validação anti-duplicidade.
  - Refatorar `avaria_form.html`: seleção em 2 passos (insumo/local → lote), botão saldo total, validação `max` e preview financeiro.
  - Refatorar `inventario_contagem.html`: modo cego real em 2 etapas (`ABERTO → CONCILIADO → APROVADO`), busca instantânea client-side, cancelamento auditado e ativação do bloqueio `InventarioBloqueadoError`.
  - Refatorar `requisicoes_list.html` e `requisicao_detail.html`: paginação real, ajuste de comensais antes da geração/dispensa, cancelamento e **Romaneio de Separação Imprimível por Câmara** (`/estoque/requisicoes/<pk>/romaneio/`).
- **Critério de Aceite:** Formulário de NF-e utilizável com teclado para 20+ itens sem rolar `<select>` gigante; inventário cego oculta saldo até conciliação e impede movimentações concorrentes no local; romaneio pronto para impressão A4.

### Fase 4 — Higienização do Ambiente Local, Comando de Manutenção e QA Final (1 commit)
- **Escopo:**
  - Criar management command `python manage.py verificar_validades_estoque` (relatório/saneamento de lotes vencidos e auditoria `estoque_atual` vs soma de lotes).
  - Script/rotina opcional de limpeza dos registros residuais de teste no banco local (`Fornecedor "Alimentos F4"` e `AlmoxarifadoLocal "despensa-seca-f4"`) e renovação/tratamento controlado dos 51 lotes vencidos no ambiente de demonstração (somente sob confirmação do usuário).
  - Bateria de ~40 novos testes cobrindo todas as novas views, APIs, permissões (`PermissaoEstoqueMixin`), concorrência de inventário, transferência, quarentena, baixa em massa e exportação CSV.

---

## 8. Matriz de Riscos, Armadilhas Técnicas e Mitigações

| Risco / Armadilha | Mitigação Planejada |
| :--- | :--- |
| **Quebra de `test_estoque_fase4.py:120-137`** ao mover o tabelão de insumos de `/estoque/` para `/estoque/insumos/` | Preservar o bloco de busca rápida em `/estoque/` (respondendo `?q=...` inline) e exibir card compacto de insumos em destaque quando `total <= 10` ou atualizar explicitamente os testes apenas mediante acordo na Fase 1. |
| **Divergência contábil ao alterar cálculo de `Capital Imobilizado`** | Não alterar o saldo físico nem zerar `estoque_atual` automaticamente sem `MovimentacaoEstoque`; separar visualmente `Capital Útil (Vigente)` e `Retido em Lotes Vencidos`, mantendo `capital_imobilizado_reais` no dict de KPIs para retrocompatibilidade. |
| **Deadlocks na baixa sanitária em massa de vencidos** | Ordenar estritamente os locks por `(insumo_id, lote_id)` antes de `select_for_update()` (mesma convenção consolidada em `stock_engine_service.py`). |
| **Conflito de permissões ao mover Compras para Estoque** | Usar `PermissaoEstoqueMixin` (que já aceita `pode_acessar_estoque=True` **ou** `pode_acessar_admin=True`) e manter todas as URLs `admin_compras*` como aliases. |
| **Bloqueio de inventário impedindo operação emergencial da cozinha** | Exibir banner claro indicando qual inventário (`INV-...`) bloqueia o local com botão direto para concluir ou cancelar o inventário, e permitir que o gestor cancele um inventário abandonado. |
| **NF-e sem número ou legado já existente com números duplicados no banco** | Antes de aplicar `UniqueConstraint(fornecedor, numero_nota_fiscal)` na Fase 2, criar data migration de verificação/agrupamento e aplicar a constraint apenas em `NotaFiscalEntrada` (onde registros legados são agrupados por `(fornecedor, numero_nota_fiscal)`). |

---

## 9. Resumo de Impacto Esperado (Antes vs. Depois)

| Indicador de Qualidade | Estado Atual (`/estoque/`) | Estado Alvo Pós-Reestruturação |
| :--- | :--- | :--- |
| **Altura da tela inicial `/estoque/`** | ~3.500+ px (48 linhas sem paginação + vazio lateral) | ~900–1.100 px (cockpit balanceado em 2 colunas) |
| **Visibilidade de lotes vencidos** | 0% (51 lotes vencidos ocultos) | 100% (alerta sanitário + capital vencido separado + baixa em massa) |
| **Acesso a Compras & Suprimentos** | Órfão (0 links no sistema) | Integrado na sub-nav de Estoque + atalho no KPI de ruptura |
| **Operações sem precisar do `/admin/`** | ~45% (sem CRUD de insumos, fornecedores, locais, transferências, quarentena ou ledger) | 100% das rotinas de almoxarifado no frontend operacional |
| **Queries SQL em `/estoque/requisicoes/`** | `~35+` queries (N+1 de `.itens.count`) | `≤ 5` queries fixas com `annotate` e paginação |
| **Cliques para identificar e tratar um lote vencido** | Impossível na tela inicial (exige abrir 48 insumos 1 por 1) | **2 cliques** direto da Central de Exceções |
