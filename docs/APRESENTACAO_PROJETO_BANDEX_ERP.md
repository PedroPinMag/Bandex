# BANDEX — O Futuro da Alimentação Universitária
## Apresentação Executiva da Ideia, Visão e Impacto do Projeto

> **Apresentação em Formato de Pitch & Roteiro Visual**  
> Um guia claro, dinâmico e envolvente para apresentar o que é o Bandex, qual dor real ele resolve na universidade, como funciona na prática para cada pessoa e por que ele transforma o Restaurante Universitário.

---

```mermaid
flowchart LR
    A["🎓 Aluno Feliz & Sem Filas"] <---> B["🥗 Nutrição Inteligente"]
    B <---> C["📦 Estoque Zero Desperdício"]
    C <---> D["🏛️ Universidade 100% Transparente"]
    
    style A fill:#10b981,stroke:#047857,stroke-width:2px,color:#fff
    style B fill:#8b5cf6,stroke:#6d28d9,stroke-width:2px,color:#fff
    style C fill:#f59e0b,stroke:#d97706,stroke-width:2px,color:#fff
    style D fill:#3b82f6,stroke:#1d4ed8,stroke-width:2px,color:#fff
```

---

## 1. O Problema Real: O que acontece hoje em um Restaurante Universitário?

Todo mundo que já pisou em uma universidade conhece a cena no horário de pico do almoço:
- **Filas intermináveis de dobrar quarteirão**, com alunos perdendo aula esperando para almoçar.
- **Catracas travando** ou operadores tendo que lidar com fichinhas de papel e leituras duplicadas no cartão.
- **Desperdício invisível**: quilos de comida estragando esquecidos no fundo de câmaras frias porque ninguém sabia exatamente a validade de cada caixa.
- **Falta de comida no meio do turno**: em dias de carne boa, o restaurante lota de surpresa e a comida acaba antes da hora; em dias de peixe, sobra comida na panela.
- **Alunos sem saber o que vão comer**: cardápios desatualizados em murais de papel, fazendo o estudante ir até lá sem saber se tem opção vegetariana.

> **A grande pergunta do projeto:**  
> *Como transformar o RU de um gargalo estressante em uma experiência rápida, justa, saudável e com desperdício zero de dinheiro público?*

---

## 2. A Solução: O que é o BANDEX?

O **Bandex** é uma plataforma viva que conecta **a entrada do aluno**, **a panela da cozinha**, **a prateleira do armazém** e **a decisão da reitoria** em um único lugar.

Não é só um sistema de catraca e não é só uma planilha de compras: é um **cérebro integrado** onde uma ponta conversa em tempo real com a outra.

```mermaid
graph TD
    A["1. Aluno aproxima o cartão na catraca"] -->|Avisa o sistema| B["2. Cozinha sabe quantas pessoas estão comendo"]
    B -->|Calcula a receita| C["3. Almoxarifado sabe quanto ingrediente precisa sair"]
    C -->|Prioriza lotes mais velhos| D["4. Comida nunca vence no estoque"]
    D -->|Presta contas em tempo real| E["5. Reitoria sabe o custo exato de cada prato servido"]
```

---

## 3. Os 4 Pilares da Experiência Bandex

### 🟢 Pilar 1: A Catraca Ágil e Humanizada (Para o Aluno e o Operador)
A catraca do RU precisa ser rápida como metrô, mas acolhedora como restaurante.

- **Duas telas trabalhando juntas**:
  - **A tela do aluno**: Bonita, acolhedora. Mostra a foto dele em tamanho grande, dá boas-vindas, mostra o saldo ou avisa que a bolsa está 100% ativa. Dá a certeza de pertencimento.
  - **A tela do operador**: Sem poluição visual. Foi desenhada para que ele não precise pensar nem ficar clicando em menus complexos durante a correria.
- **O Botão Único de Repetição**:
  - Quando um aluno quer repetir a refeição (segundo prato de almoço ou janta), a tela não trava a fila com janelas chatas. Ela só mostra um grande botão verde: **[LIBERAR]**.
  - O operador olha a bandeja do aluno, clica uma vez e pronto. Rápido, seguro e sem leituras duplicadas por engano.
- **Flexibilidade Social com Justiça**:
  - Alunos que moram longe ou fazem estágio podem trocar refeições com facilidade: por exemplo, retirar dois almoços de uma vez e abrir mão da janta daquele dia. Tudo registrado sem burocracia.

---

### 🟣 Pilar 2: Cardápio Inteligente & Redes Sociais (Para a Nutrição)
A equipe de nutrição do RU cuida da saúde de milhares de jovens todos os dias. O Bandex dá superpoderes para essas profissionais:

```mermaid
flowchart LR
    A["Planejar Cardápio"] --> B["Inteligência Artificial sugere opções nutritivas"]
    B --> C["Cálculo automático de calorias e custos"]
    C --> D["Artes prontas direto pro Instagram dos alunos"]
```

- **A Inteligência Artificial a serviço da saúde**:
  - O sistema sabe o orçamento disponível e as metas nutricionais (calorias, vitaminas, equilíbrio de cores no prato).
  - A IA sugere combinações perfeitas que cabem no bolso da universidade e garantem uma refeição saborosa e balanceada.
- **Previsão Inteligente de Público**:
  - O sistema aprende os hábitos dos alunos: sabe que em dias de feijoada ou frango grelhado o público aumenta, e sabe quando o movimento cai em semanas de provas ou feriados prolongados.
  - A cozinha produz a quantidade certa, **eliminando a sobra de comida e evitando que falte refeição**.
- **Comunicação Direta com o Estudante**:
  - Com um clique, o cardápio da semana vira **posts e stories modernos e padronizados para o Instagram**. O aluno abre o celular de manhã e já sabe exatamente o que vai almoçar, se tem a sobremesa que ele gosta e qual é a opção vegana do dia.

---

### 🟡 Pilar 3: Estoque Inteligente e Desperdício Zero (Para o Almoxarifado)
O almoxarifado de um RU guarda toneladas de alimentos perecíveis e secos. Um erro de gestão custa muito caro.

```mermaid
flowchart TD
    subgraph Entrada["Recebimento Seguro"]
        E1[Entrada da Nota Fiscal] --> E2[Cadastro de Lotes com Data de Validade]
        E2 --> E3[Alocação na Temperatura Certa: Congelador, Geladeira ou Despensa]
    end

    subgraph Saida["Regra de Ouro: Vence Primeiro, Sai Primeiro (FEFO)"]
        S1[Cozinha pede ingredientes] --> S2[Sistema seleciona automaticamente os lotes mais antigos]
        S2 --> S3[Comida nova fica guardada; comida com prazo mais curto vai pra panela]
    end

    Entrada --> Saida
```

- **A Regra de Ouro (FEFO)**:
  - Nunca mais um pacote de carne ou saco de feijão fica esquecido no fundo do congelador até estragar. O sistema sempre manda para a panela o produto que vence primeiro.
- **Explosão Automática de Ingredientes**:
  - A nutricionista diz: *"Amanhã teremos 1.500 almoços com estrogonofe e arroz"*.
  - O sistema calcula instantaneamente: quantos quilos de frango, litros de creme de leite e quilos de arroz cru precisam sair do armazém. Ninguém precisa fazer contas em rascunhos de papel.
- **Bloqueio de Segurança**:
  - Se faltar ingrediente para a quantidade prevista, o sistema avisa com antecedência e bloqueia a saída incompleta, impedindo que a receita comece a ser feita pela metade.

---

### 🔵 Pilar 4: Transparência Absoluta e Dinheiro Público Protegido (Para a Gestão)
Universidade pública exige zelo com cada centavo da sociedade.

- **Livro-Razão Digital Imutável**:
  - Cada grama que entra por nota fiscal e cada grama que vai para a panela fica gravada em uma linha do tempo permanente.
  - Nada pode ser apagado, editado "por trás dos panos" ou alterado retroativamente. Se alguém descartar um produto que quebrou, precisa justificar o motivo.
- **Preço Real do Prato**:
  - O sistema sabe quanto custou cada quilo comprado e calcula o custo médio real de cada refeição servida.
  - A universidade sabe exatamente: *"Hoje cada prato de almoço custou R$ 4,32 de ingredientes"*.
- **Inventário às Cegas (Auditoria Confiável)**:
  - Na hora de contar o estoque, quem conta não vê o número do sistema — conta o que está na prateleira de verdade.
  - Se sobrar ou faltar 1 pacote, o sistema acusa a divergência em reais na hora para a chefia tomar providências.

---

## 4. O Ciclo do Bandex: Do Caminhão à Catraca

Veja como tudo se conecta em uma história simples do dia a dia:

```mermaid
sequenceDiagram
    autonumber
    actor Caminhao as 🚚 Fornecedor
    actor Almox as 📦 Almoxarifado
    actor Nutri as 🥗 Nutricionista
    actor Cozinha as 🍳 Cozinha
    actor Aluno as 🎓 Aluno na Catraca

    Caminhao->>Almox: Entrega 500 kg de frango com Nota Fiscal
    Almox->>Almox: Cadastra o lote e a validade. Vai direto pra câmara fria.
    Nutri->>Nutri: Monta o cardápio com ajuda da IA e divulga no Instagram
    Nutri->>Almox: Sistema avisa: "Amanhã precisamos de 150 kg para 1.000 alunos"
    Almox->>Cozinha: Sistema libera os pacotes mais próximos do vencimento
    Cozinha->>Aluno: Prato delicioso, quentinho e na quantidade exata
    Aluno->>Aluno: Passa na catraca em 1 segundo. Almoço liberado!
```

---

## 5. Por que o Bandex é Diferente? (Antes vs. Depois)

| Cenário Antigo (Tradicional) | Com o BANDEX |
| :--- | :--- |
| **Fila da catraca parada** porque o operador tem que conferir ficha de papel ou preencher papelada | **Passagem em menos de 2 segundos** com tela clara e liberação em um toque |
| **Alimento estraga no estoque** por falta de controle de validade | **Desperdício zero por vencimento**: o sistema obriga a usar o lote mais antigo primeiro |
| **Comida acaba na metade do horário** ou sobra panela cheia para jogar fora | **Previsão inteligente de público**: cozinha exatamente o necessário para o dia |
| **Planilhas perdidas** e desconfiança sobre onde foi parar o dinheiro da alimentação | **Livro-razão contábil 100% auditável**: cada centavo e cada grama rastreados |
| **Aluno não sabe o cardápio** até chegar na porta do restaurante | **Instagram oficial atualizado automaticamente** com artes limpas e atrativas |

---

## 6. O Impacto Social e Institucional

```mermaid
mindmap
  root((Impacto do Bandex))
    No Bolso da Universidade
      Economia de milhares de reais em comida não desperdiçada
      Compras públicas no tempo certo sem estoques parados
      Prestação de contas limpa e auditada para órgãos públicos
    Na Vida do Estudante
      Menos tempo perdido em filas sob sol e chuva
      Comida saudável, nutritiva e balanceada
      Segurança e dignidade para quem depende da bolsa permanência
    Na Rotina dos Funcionários
      Fim do estresse e do trabalho manual repetitivo
      Telas fáceis, modernas e feitas para quem opera de verdade
      Segurança sanitária e tranquilidade de trabalho
```

---

## 7. Mensagem Final para Concluir a Apresentação

> *"O Bandex não é sobre computadores ou códigos. É sobre pessoas.*
>
> *É sobre o estudante que tem 30 minutos entre duas aulas e precisa de uma refeição digna, saudável e rápida.*  
> *É sobre a nutricionista que sonha em ver os alunos bem alimentados com comida de verdade.*  
> *É sobre o almoxarife que quer ter certeza de que nenhuma comida vai pro lixo.*  
> *E é sobre a universidade pública demonstrando que é possível gerir recursos públicos com máxima eficiência, transparência e respeito à vida acadêmica."*
