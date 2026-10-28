# PLANO DE ESPECIFICAÇÃO DE UI/UX: TEMA CLARO MINIMALISTA & DARK/LIGHT MODE NA ADMINISTRAÇÃO

> **Identificador do Documento:** `BANDEX-UI-MINIMAL-v1.0`  
> **Status:** Pronto para Implementação  
> **Objetivo:** Definir as alterações arquiteturais e visuais de frontend para transformar a **Entrada no Bandejão (Módulo 1)** e a **Central de Créditos (Módulo 2)** em interfaces **ultraminimalistas, com fundo branco, botões grandes e navegação direta**. Para a **Administração (Módulo 3)**, implementar alternador dinâmico de **Tema Claro / Tema Escuro (Dual-Theme)** preservando a densidade analítica e os dashboards.

---

## SUMÁRIO

1. [Diretrizes de Design System & Filosofia Visual](#1-diretrizes-de-design-system--filosofia-visual)
2. [Módulo 1: Entrada no Bandejão (Operador e Monitor do Estudante)](#2-módulo-1-entrada-no-bandejão-operador-e-monitor-do-estudante)
3. [Módulo 2: Central de Créditos e Manutenção do Perfil](#3-módulo-2-central-de-créditos-e-manutenção-do-perfil)
4. [Módulo 3: Administração com Suporte a Tema Claro / Escuro (Toggle)](#4-módulo-3-administração-com-suporte-a-tema-claro--escuro-toggle)
5. [Guia de Alterações Arquivo a Arquivo](#5-guia-de-alterações-arquivo-a-arquivo)
6. [Plano de Execução e Verificação](#6-plano-de-execução-e-verificação)

---

## 1. DIRETRIZES DE DESIGN SYSTEM & FILOSOFIA VISUAL

### 1.1. Princípios do Tema Minimalista Branco (Módulos 1 e 2)
* **Branco Puro e Respiro:** Fundo padrão em `bg-white` (`#FFFFFF`) com divisões sutis em `border-zinc-200` (`#E4E4E7`). Eliminação de sombras pesadas e gradientes escuros.
* **Tipografia Direta:** Foco em legibilidade instantânea com texto principal em `text-zinc-950` (`#09090B`) e apoios em `text-zinc-600` (`#52525B`).
* **Botões Grandes e Diretos (Touch & Fast-Click):**
  * Altura mínima de botões principais: `h-14` ou `py-4 px-8` com cantos levemente arredondados (`rounded-2xl`).
  * Tamanho de texto em botões: `text-base` a `text-lg font-bold`.
  * Efeito de clique e foco com realce nítido (`active:scale-[0.98] transition-transform`).
* **Campos de Entrada Gigantes:**
  * Inputs com altura mínima de `h-16`, fontes monoespaçadas grandes (`text-2xl` a `text-3xl`), foco em alto contraste com borda `border-zinc-900` ou anel `ring-2 ring-emerald-500`.

### 1.2. Princípios do Módulo Administrativo (Módulo 3)
* **Não precisa ser minimalista:** Preserva todos os gráficos analíticos, métricas densas, feed ao vivo e tabelas com paginação.
* **Suporte Nativo a Tema Claro e Escuro:**
  * Uso da classe `dark` no elemento `<html>` do Tailwind CSS.
  * Persistência da preferência do usuário em `localStorage.getItem('bandex_theme')`.
  * Seletor rápido no topo da Administração: **☀️ Tema Claro** / **🌙 Tema Escuro**.
  * Cores adaptativas nos gráficos (Chart.js): eixos e grids alternando dinamicamente entre `#E4E4E7` (modo claro) e `#334155` (modo escuro).

---

## 2. MÓDULO 1: ENTRADA NO BANDEJÃO (OPERADOR E MONITOR DO ESTUDANTE)

### 2.1. Tela 1: Operador da Catraca (`/portaria/operador/<codigo_ponto>/`)

#### Objetivo
Ambiente de trabalho do funcionário limpo, sem poluição visual, de fundo branco, onde o campo de leitura domina a visão e os botões são gigantes para operação sem esforço.

#### Especificação Visual
1. **Cabeçalho Limpo:**
   * Fundo branco, linha divisória cinza clara (`border-b border-zinc-200`).
   * Título da Catraca com badge do turno ativo em caixa alta grande (ex: `ALMOÇO — R$ 1,45`).
   * Botão de grande dimensão para a 2ª tela:
     ```html
     <button id="btn-open-monitor" class="h-12 px-6 bg-zinc-900 hover:bg-zinc-800 text-white font-bold rounded-xl text-sm transition-all flex items-center gap-2">
         🖥️ Abrir Monitor do Estudante
     </button>
     ```
2. **Campo de Leitura Gigante:**
   * Input central de `h-20` (80px de altura) com texto em `text-3xl font-mono font-black text-zinc-900`, fundo branco com borda sólida de 2px `border-zinc-900` e anel de foco verde.
   * Botão de ação direta integrado:
     ```html
     <button type="submit" class="h-16 px-10 bg-emerald-600 hover:bg-emerald-500 text-white font-black text-lg rounded-xl transition-all">
         VALIDAR ENTRADA
     </button>
     ```
3. **Cartão de Resultado de Decisão:**
   * Quando **Liberado**: Cartão branco com moldura verde espessa de 4px (`border-emerald-600 bg-emerald-50/50`).
     * Foto do estudante ampliada (`128x128px`).
     * Nome em `text-2xl font-black text-zinc-950`.
     * Badge gigante: `ACESSO LIBERADO` em fundo verde esmeralda com texto branco.
     * Saldo e Débito destacados em blocos brancos com borda cinza.
   * Quando **Bloqueado**: Moldura vermelha espessa de 4px (`border-red-600 bg-red-50/50`).
     * Badge gigante: `ACESSO BLOQUEADO` em fundo vermelho com texto branco.
     * Mensagem do motivo do bloqueio em destaque com fonte grande.

---

### 2.2. Tela 2: Monitor do Estudante (`/portaria/visor/<codigo_ponto>/`)

#### Objetivo
A tela virada para o estudante antes da catraca deve ser o ápice do minimalismo. Zero menus, zero rodapés desnecessários. Apenas branco, ícone e instrução gigante no estado de espera; verde vibrante no sucesso; vermelho vibrante no bloqueio.

#### Especificação Visual

```mermaid
stateDiagram-v2
    [*] --> Idle: Inicialização
    Idle --> Liberado: Leitura Válida + Saldo/Isenção
    Idle --> Bloqueado: Sem Saldo / Inelegível / Já comeu
    Liberado --> Idle: Retorno após 4.5s
    Bloqueado --> Idle: Retorno após 5.0s
```

1. **Estado de Espera (Idle):**
   * Fundo: **Branco Puro (`#FFFFFF`)**.
   * Topo: Refeição atual e valor em `text-zinc-600 font-bold text-xl` (ex: `ALMOÇO • R$ 1,45`).
   * Centro:
     * Ícone geométrico simplificado de cartão/QR Code.
     * Título principal: **`APROXIME O SEU CARTÃO`** em `text-6xl md:text-7xl font-black text-zinc-950 tracking-tight`.
     * Subtítulo: `Posicione o QR Code no leitor da catraca` em `text-2xl text-zinc-500 font-medium`.
   * Canto superior direito: Se houver cardápio, bloco minimalista branco com borda cinza exibindo as calorias da refeição (ex: `840 kcal`).
2. **Estado Liberado (Acesso Concedido):**
   * Transição imediata para fundo **Verde Esmeralda (`#059669`)** em tela cheia com texto branco puro.
   * Foto circular ou arredondada com borda branca espessa.
   * Texto monumental: **`ACESSO LIBERADO`** (`text-7xl md:text-8xl font-black`).
   * Nome do estudante e se é 1ª entrada ou 2ª refeição de troca.
   * Emissão do beep agudo de confirmação (Web Audio API).
3. **Estado Bloqueado (Acesso Impedido):**
   * Transição imediata para fundo **Vermelho Vivo (`#DC2626`)** em tela cheia com texto branco puro.
   * Texto monumental: **`ACESSO BLOQUEADO`** (`text-7xl md:text-8xl font-black`).
   * Caixa branca interna de alto contraste exibindo o **Motivo Exato** (ex: *Saldo Insuficiente*, *Matrícula Trancada*, *Você já retirou 2 almoços hoje*).
   * Emissão do beep grave duplo de negação.

---

## 3. MÓDULO 2: CENTRAL DE CRÉDITOS E MANUTENÇÃO DO PERFIL

### 3.1. Hub da Central (`/central/`)

#### Objetivo
Operação limpa com visual branco corporativo moderno, busca proeminente e botões de ação com alta área de clique.

#### Especificação Visual
1. **Barra de Ações e Busca:**
   * Botão principal de destaque:
     ```html
     <a href="/central/estudante/novo/" class="h-14 px-8 bg-zinc-900 hover:bg-zinc-800 text-white font-bold text-base rounded-2xl flex items-center gap-3 transition-all">
         <span>➕</span> Novo Estudante (Webcam)
     </a>
     ```
   * Barra de busca com input de `h-14` com texto monoespaçado e botão direto `BUSCAR` de `h-14 px-8`.
2. **Card de Recarga Rápida Direta:**
   * Painel de fundo branco com borda `border-zinc-300 shadow-sm`.
   * Inputs de Matrícula, Valor e Código do Documento com altura `h-12` e fontes nítidas.
   * Botão de confirmação de recarga largo:
     ```html
     <button type="submit" class="w-full h-14 bg-emerald-600 hover:bg-emerald-500 text-white font-black text-base rounded-2xl transition-all">
         CONFIRMAR RECARGA
     </button>
     ```
3. **Tabela de Estudantes:**
   * Fundo branco, linhas com divisórias cinzas sutis (`divide-zinc-200`).
   * Badges limpos em tons pastel suaves (ex: Bolsista em azul claro `#E0F2FE` com texto `#0369A1`, Ativo em verde claro `#DCFCE7` com texto `#15803D`).
   * Botões de ação em cada linha como botões diretos de `h-10 px-4 rounded-xl border border-zinc-300 hover:bg-zinc-100 font-bold text-xs`.

---

### 3.2. Cadastro e Manutenção com Webcam (`/central/estudante/novo/`)

#### Objetivo
Um formulário limpo, linear, com foco total no enquadramento da foto facial e botões grandes de disparo.

#### Especificação Visual
1. **Área da Câmera:**
   * Moldura quadrada branca com borda `border-2 border-zinc-300 rounded-3xl p-4 flex flex-col items-center`.
   * Display de vídeo `320x320px` com cantos arredondados (`rounded-2xl`).
   * Três botões grandes e diretos:
     * **`[ 📷 Ligar Câmera ]`** (`h-14 px-8 bg-zinc-900 text-white font-bold rounded-2xl`).
     * **`[ 📸 Capturar Foto ]`** (`h-14 px-8 bg-emerald-600 text-white font-black rounded-2xl text-lg animate-bounce`).
     * **`[ Tirar Outra Foto ]`** (`h-12 px-6 border border-zinc-300 text-zinc-700 font-bold rounded-xl`).
2. **Campos do Formulário:**
   * Campos de texto, seleção e numéricos com altura `h-12`, borda cinza `border-zinc-300`, texto escuro e labels claras.
   * Checkboxes com caixas de seleção aumentadas (`w-6 h-6 rounded-lg text-emerald-600`).
   * Botão final de submissão:
     ```html
     <button type="submit" class="h-16 px-12 bg-zinc-900 hover:bg-zinc-800 text-white font-black text-lg rounded-2xl shadow-xl transition-all">
         SALVAR ESTUDANTE
     </button>
     ```

---

## 4. MÓDULO 3: ADMINISTRAÇÃO COM SUPORTE A TEMA CLARO / ESCURO (TOGGLE)

### 4.1. Conceito Dual-Theme
Diferente dos módulos 1 e 2 (que são estritamente minimalistas e brancos), a **Administração** é um painel gerencial rico e analítico.
Ela receberá um interruptor no topo:
* **Modo Claro:** Fundo `bg-slate-50`, cartões `bg-white border-slate-200`, textos escuros `text-slate-900`.
* **Modo Escuro:** Fundo `bg-slate-950`, cartões `bg-slate-900 border-slate-800`, textos claros `text-slate-100`.

### 4.2. Implementação do Toggle (Script Global)

```javascript
// static/js/theme_toggle.js
function initTheme() {
    const savedTheme = localStorage.getItem('bandex_theme') || 'dark';
    if (savedTheme === 'dark') {
        document.documentElement.classList.add('dark');
    } else {
        document.documentElement.classList.remove('dark');
    }
}

function toggleTheme() {
    if (document.documentElement.classList.contains('dark')) {
        document.documentElement.classList.remove('dark');
        localStorage.setItem('bandex_theme', 'light');
    } else {
        document.documentElement.classList.add('dark');
        localStorage.setItem('bandex_theme', 'dark');
    }
    // Dispara evento para atualizar gráficos do Chart.js
    window.dispatchEvent(new Event('bandex_theme_changed'));
}

document.addEventListener('DOMContentLoaded', initTheme);
```

### 4.3. Botão do Alternador no Navbar da Administração

```html
<button onclick="toggleTheme()" class="h-10 px-4 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-200 font-bold text-xs flex items-center gap-2 transition-all">
    <span class="dark:hidden">🌙 Modo Escuro</span>
    <span class="hidden dark:inline">☀️ Modo Claro</span>
</button>
```

---

## 5. GUIA DE ALTERAÇÕES ARQUIVO A ARQUIVO

| Arquivo Alvo | Módulo | Modificações Específicas de Frontend |
| :--- | :--- | :--- |
| `templates/base.html` | Geral | Configurar Tailwind para suporte a `darkMode: 'class'`, carregar script de persistência de tema e padronizar fontes. |
| `templates/portal.html` | Portal | Transformar fundo em branco com cartões brancos e botões grandes e diretos. |
| `templates/portaria/seletor_ponto.html` | Módulo 1 | Fundo branco, cartões dos pontos de entrada em branco com bordas sutis e botões de `h-14`. |
| `templates/portaria/operador.html` | Módulo 1 | Fundo branco puro, input de QR code gigante (`h-20`), botões grandes de ação e cartões de decisão com contraste imediato. |
| `templates/portaria/monitor_estudante.html` | Módulo 1 | Tela de espera branca ultra-minimalista, tipografia massiva, cartões sem elementos decorativos desnecessários. Telas ativas em verde esmeralda e vermelho puro. |
| `templates/central/index.html` | Módulo 2 | Fundo branco, busca ampla, card de recarga limpo com botão `CONFIRMAR RECARGA` de `h-14`, tabela clara com badges em tons pastel. |
| `templates/central/form_estudante.html` | Módulo 2 | Fundo branco, preview da webcam limpo, botões de ligar câmera e captura com `h-14`, botões de salvar em destaque `h-16`. |
| `templates/central/cartao_qr.html` | Módulo 2 | Layout de crachá impresso minimalista, tipografia nítida, preservação de zeros e código de barras QR Code centralizado. |
| `templates/administracao/dashboard_live.html` | Módulo 3 | Adição de classes `dark:` em todos os elementos, botão de troca de tema no cabeçalho e adaptação das cores do Chart.js. |
| `templates/administracao/cardapios_list.html` | Módulo 3 | Suporte completo a tema claro e escuro, tabela de histórico e montador de cardápio com contraste adaptativo. |
| `templates/administracao/analise_alunos.html` | Módulo 3 | Tabela analítica com suporte a tema claro e escuro. |
| `templates/administracao/dossie_aluno.html` | Módulo 3 | KPIs e histórico de logs adaptados para dual-theme. |
| `templates/administracao/super_log.html` | Módulo 3 | Filtros e tabela massiva de auditoria com classes `dark:`. |
| `static/js/theme_toggle.js` | Módulo 3 | Novo script gerenciador do alternador de tema claro/escuro. |

---

## 6. PLANO DE EXECUÇÃO E VERIFICAÇÃO

A aplicação dessas alterações seguirá 3 etapas ordenadas:

1. **Etapa 1: Base & Módulo 1 (Entrada no Bandejão):**
   * Atualizar `base.html` para habilitar `darkMode: 'class'`.
   * Refatorar `seletor_ponto.html`, `operador.html` e `monitor_estudante.html` para o tema branco ultraminimalista com botões grandes.
   * Validar o funcionamento contínuo do `BroadcastChannel` e dos beeps do Web Audio API.

2. **Etapa 2: Módulo 2 (Central de Créditos):**
   * Refatorar `central/index.html`, `central/form_estudante.html` e `central/cartao_qr.html`.
   * Assegurar que a captura da Webcam e os botões grandes de enquadramento funcionem fluidamente no tema claro.

3. **Etapa 3: Módulo 3 (Administração com Alternador de Tema):**
   * Criar `static/js/theme_toggle.js`.
   * Aplicar classes `dark:` nos templates administrativos (`dashboard_live.html`, `cardapios_list.html`, `analise_alunos.html`, `dossie_aluno.html`, `super_log.html`).
   * Garantir que a troca de tema não interrompa os gráficos ao vivo nem o feed em tempo real.

4. **Etapa 4: Validação dos Testes e Commit:**
   * Executar `python manage.py test` para assegurar que 100% dos testes permaneçam aprovados.
   * Realizar o commit com mensagem descritiva.
