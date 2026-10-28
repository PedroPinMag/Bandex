# Projeto de Redesign: Gestão de Cardápios & Valor Calórico

## 1. Diagnóstico do Painel Atual e Problemas Identificados

Atualmente, a tela de **Gestão de Cardápios & Valor Calórico** agrupa 4 responsabilidades distintas em uma única página com 3 colunas densas:
1. Formulário de montagem do cardápio do dia;
2. Lista de cardápios recentes;
3. Formulário de cadastro de novo item culinário;
4. Lista vertical com rolagem do banco histórico de ingredientes.

### Principais Falhas de Usabilidade (UX):
- **Sobrecarga Cognitiva**: O operador tenta cadastrar um cardápio enquanto visualiza tabelas, barras de rolagem internas e formulários secundários simultaneamente.
- **Seletores Múltiplos Antigos (`Ctrl + Clique`)**: A seleção de múltiplos acompanhamentos e saladas utiliza o `<select multiple>` nativo do navegador com texto instrucional *"Segure Ctrl para selecionar múltiplos"*, o que é inviável em telas de toque e propenso a erros em desktops.
- **Falta de Feedback Calórico em Tempo Real**: O nutricionista só descobre o total de calorias calculadas após enviar o formulário e recarregar a página.
- **Ausência de Linha do Tempo / Calendário**: Dificuldade para saber quais dias da semana já possuem almoço ou jantar planejados.

---

## 2. Nova Arquitetura: Separação em 3 Páginas Especializadas

A experiência será fragmentada em **3 interfaces limpas e com objetivos únicos**:

```
                               ┌──────────────────────────────────────────────┐
                               │       /administracao/cardapios/              │
                               │  1. Visão Geral & Planejamento Semanal       │
                               └──────────────────────┬───────────────────────┘
                                                      │
                       ┌──────────────────────────────┴──────────────────────────────┐
                       ▼                                                             ▼
       ┌─────────────────────────────────┐                       ┌─────────────────────────────────┐
       │  /administracao/cardapios/novo/ │                       │ /administracao/cardapios/itens/ │
       │  2. Montador Visual de Cardápio │                       │  3. Banco de Itens Culinários   │
       │     (Cards Táteis + Live Kcal)  │                       │     (Tabela Limpa + Filtros)    │
       └─────────────────────────────────┘                       └─────────────────────────────────┘
```

---

### Página 1: Visão Geral & Linha do Tempo dos Cardápios (`/administracao/cardapios/`)
**Objetivo**: Oferecer visão executiva do planejamento alimentar da semana.

- **Topo**:
  - Título limpo e direto: **Cardápios do Restaurante**
  - Botão primário de destaque: `+ Montar Cardápio`
  - Botão secundário: `Banco de Itens Culinários (Kcal)`
  - Seletor de data rápida: **Hoje**, **Amanhã**, **Esta Semana**
- **Grid Semanal de Cards Táteis**:
  - Cada dia exibe 3 blocos bem definidos: **Café da Manhã**, **Almoço** e **Jantar**.
  - Se o cardápio já estiver cadastrado: exibe o prato principal, opção vegana, guarnição e o **badge de calorias em verde** (ex: `910 kcal`).
  - Se estiver vazio: exibe um botão pontilhado grande `+ Cadastrar Cardápio` que já abre o montador com a data e turno pré-preenchidos.
  - Ações rápidas em cada card: `Editar` e `Duplicar para outro dia`.

---

### Página 2: Montador Visual de Cardápio (`/administracao/cardapios/novo/` e `<id>/editar/`)
**Objetivo**: Montagem intuitiva, rápida e tátil, sem caixas de seleção que exigem `Ctrl`.

- **Topo com Medidor Calórico ao Vivo (Live Kcal Meter)**:
  - Uma barra fixa ou cabeçalho dinâmico com o indicador de **Calorias Estimadas** que recalcula em tempo real conforme os pratos são marcados:
    $$\text{Kcal Estimada} = \frac{\text{Kcal(Proteína)} + \text{Kcal(Vegano)}}{2} + \text{Kcal(Guarnição)} + \sum \text{Kcal(Acompanhamentos)} + \sum \text{Kcal(Saladas)} + \text{Bebida} + \text{Fruta}$$
- **Passo 1: Data e Turno**:
  - Seletores grandes de data e botões de toque para `☕ Café`, `🍛 Almoço`, `🍲 Jantar`.
- **Passo 2: Pratos Principais (Seleção Única em Cards)**:
  - **Proteína Principal** e **Opção Vegana**: cards clicáveis com foto/ícone e kcal individual ao lado. O usuário simplesmente clica no prato desejado.
  - **Guarnição**: botões de seleção direta.
- **Passo 3: Acompanhamentos e Saladas (Chips Interativos)**:
  - Substitui o `<select multiple>` por **tags/chips táteis**.
  - Um toque adiciona o item (ficando verde e marcado); outro toque desmarca. Sem `Ctrl`, sem confusão.
- **Passo 4: Bebida e Sobremesa/Fruta**:
  - Chips rápidos com a respectiva contagem calórica.
- **Rodapé de Ação**:
  - Botão grande verde: `SALVAR CARDÁPIO (TOTAL: X KCAL)`.

---

### Página 3: Banco de Itens Culinários (`/administracao/cardapios/componentes/`)
**Objetivo**: Manter os itens e seus valores energéticos reutilizáveis, sem poluir a montagem do cardápio.

- **Filtros por Categoria**:
  - Abas rápidas: *Todos*, *Proteínas*, *Veganos*, *Guarnições*, *Acompanhamentos*, *Saladas*, *Bebidas*, *Frutas*.
- **Tabela Limpa & Moderna**:
  - Nome do prato/ingrediente.
  - Categoria com badge colorido.
  - Valor energético em destaque (`kcal por porção`).
  - Contador de vezes utilizado nos cardápios.
  - Status (Ativo / Inativo).
  - Botão de `Editar` e `Desativar`.
- **Cadastro Rápido**:
  - Botão `+ Novo Item Culinário` que abre um modal limpo ou formulário direto de 3 campos: *Nome*, *Tipo* e *Calorias (kcal)*.

---

## 3. Estrutura Técnica de Rotas e Telas Propostas

| Rota | View correspondente | Template | Descrição |
|---|---|---|---|
| `/administracao/cardapios/` | `CardapioDashboardView` | `cardapios_dashboard.html` | Grade semanal e lista de cardápios com status de Kcal. |
| `/administracao/cardapios/novo/` | `CardapioCreateView` | `cardapio_builder.html` | Montador visual tátil com cálculo de calorias ao vivo. |
| `/administracao/cardapios/<id>/editar/` | `CardapioUpdateView` | `cardapio_builder.html` | Edição do cardápio montado. |
| `/administracao/cardapios/componentes/` | `ComponenteListView` | `componentes_list.html` | Gestão completa do banco de ingredientes culinários. |
| `/administracao/cardapios/componentes/novo/` | `ComponenteCreateView` | `componente_form.html` | Cadastro dedicado de novos pratos/ingredientes. |
| `/administracao/cardapios/componentes/<id>/editar/` | `ComponenteUpdateView` | `componente_form.html` | Edição do valor calórico e nome do ingrediente. |

---

## 4. Próximos Passos para Implementação
1. Aprovação do layout das 3 telas pelo usuário.
2. Criação das novas rotas em `core/urls.py` e views em `core/views/admin_views.py`.
3. Desenvolvimento dos templates dedicados com Alpine.js para o medidor de calorias em tempo real.
4. Execução dos testes e validação das regras nutricionais.
