# Manual Operacional e Arquitetural do Sistema de Estoque & Hub de Cardápios (Bandex ERP)

> **Documentação de Referência Técnica, Contábil e Sanitária**  
> *Módulos: Planejamento Nutricional de Cardápios, Almoxarifado Central, Motor FEFO e Livro-Razão Imutável*  
> *Versão:* 2.0-Fase5 | *Ambiente:* Produção / Homologação Universitária

---

## 1. Visão Geral e Arquitetura do Sistema

O **Bandex ERP** foi reestruturado para desacoplar a governança de alimentação e suprimentos da administração burocrática, criando dois núcleos operacionais especializados e integrados:

1. **Hub Dedicado de Cardápios & Planejamento Nutricional (`/cardapios/`)**:
   - Gestão de Fichas Técnicas de Preparo (FTP).
   - Balanceamento nutricional automático (calorias, macronutrientes, alérgenos).
   - Otimizador de cardápios com Inteligência Artificial.
   - Gerador automatizado de posts e artes para Instagram.

2. **Módulo de Almoxarifado, Estoque & Suprimentos (`/estoque/`)**:
   - Controle físico e financeiro com recálculo de **Preço Médio Ponderado (PMP)**.
   - Gestão estrita de lotes com validade e compartimentação térmica (despensa seca, câmaras frigoríficas, DML).
   - Motor de despacho sanitário automático **FEFO (First Expire, First Out)**.
   - Explosão de demandas e requisições para a Cozinha Central a partir das previsões de comensais.
   - Livro-Razão Contábil Imutável (*Stock Ledger*) para auditoria contra desvios ou perdas.
   - Sistema de contagem física às cegas e conciliação de inventário com compensação contábil.

---

## 2. Modelo de Dados e Relacionamentos

```mermaid
erDiagram
    CardapioRefeicao ||--o{ ComponenteCardapio : "possui pratos"
    ComponenteCardapio ||--o{ ComponenteIngrediente : "possui ingredientes (FTP)"
    Insumo ||--o{ ComponenteIngrediente : "utilizado como base"
    Insumo ||--o{ LoteInsumo : "fracionado em lotes físicos"
    Fornecedor ||--o{ LoteInsumo : "fornece via NF-e"
    AlmoxarifadoLocal ||--o{ LoteInsumo : "armazena lote"
    CardapioRefeicao ||--o{ RequisicaoProducao : "gera demanda"
    RequisicaoProducao ||--o{ ItemRequisicaoProducao : "demanda explodida"
    Insumo ||--o{ ItemRequisicaoProducao : "especifica insumo"
    LoteInsumo ||--o{ MovimentacaoEstoque : "registra eventos"
    Insumo ||--o{ MovimentacaoEstoque : "afeta saldo geral"
    InventarioEstoque ||--o{ ItemInventario : "itens auditados"
    LoteInsumo ||--o{ ItemInventario : "conferência física"
```

### Principais Entidades:
- **`Insumo`**: Cadastro mestre de matérias-primas com SKU, unidade base (KG, L, UN), estoque mínimo de segurança, saldo físico consolidado e PMP ativo.
- **`LoteInsumo`**: Unidade física indivisível com data de fabricação, vencimento, fornecedor, almoxarifado/câmara alocada e custo de aquisição.
- **`MovimentacaoEstoque`**: Tabela append-only imutável. Qualquer entrada, saída para preparo, perda por avaria ou ajuste de inventário gera uma linha auditada com operador, data/hora, saldo anterior e saldo posterior.
- **`RequisicaoProducao`**: Ordem formal de produção vinculada ao cardápio planejado. Confronta a demanda da FTP com a disponibilidade de lotes ativos.
- **`InventarioEstoque`**: Ciclo de auditoria física por compartimento com congelamento teórico de saldos e cálculo de divergências (sobras e faltas em R$).

---

## 3. Regras de Negócio Centrais

### 3.1. Recálculo Automático do Preço Médio Ponderado (PMP)
Sempre que uma nova nota fiscal é recebida no almoxarifado, o custo unitário contábil do insumo é recalculado pela fórmula ponderada:

$$\text{PMP}_{\text{novo}} = \frac{(\text{Estoque Anterior} \times \text{PMP}_{\text{anterior}}) + (\text{Quantidade Entrada} \times \text{Custo Aquisição})}{ \text{Estoque Anterior} + \text{Quantidade Entrada} }$$

*Observação:* Saídas, avarias e despachos para cozinha **não alteram** o PMP unitário, apenas o valor total do ativo imobilizado.

### 3.2. Motor Sanitário FEFO (First Expire, First Out)
Ao dispensar os ingredientes de uma refeição para a cozinha:
1. O sistema filtra exclusivamente os lotes com status `ATIVO`, saldo maior que zero e validade posterior ou igual à data de execução.
2. Os lotes são ordenados crescentemente por `data_validade`.
3. O algoritmo debita sucessivamente do lote mais antigo até atingir a quantidade demandada:
   - Se o saldo do lote for zerado, seu status é comutado para `ESGOTADO`.
   - Se a soma dos lotes ativos não cobrir a demanda teórica da requisição, a operação é rejeitada pelo erro transacional `EstoqueInsuficienteError`, impedindo que a cozinha fique sem insumo no meio do turno.

### 3.3. Explosão de FTP e Fatores de Correção
A demanda teórica por refeição considera o público previsto pelo algoritmo de IA (ou contingência padrão) e o split carnívoro/vegano:

$$\text{Demanda Total (kg/L)} = \text{Comensais Alvo} \times \text{Peso Bruto por Porção (PBP)}$$

---

## 4. Matriz de Segurança e Perfis de Acesso (RBAC)

O acesso é controlado estritamente pelo `PerfilFuncionario` de cada operador:

| Funcionalidade / Tela | Rota | Catraca | Central Créditos | Nutricionista | Almoxarife | Administrador |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Operação de Catracas** | `/portaria/` | ✅ | ❌ | ❌ | ❌ | ✅ |
| **Central de Créditos** | `/central/` | ❌ | ✅ | ❌ | ❌ | ✅ |
| **Hub de Cardápios & FTP** | `/cardapios/` | ❌ | ❌ | ✅ | ✅ *(consulta)* | ✅ |
| **Otimizador IA & Instagram** | `/cardapios/otimizador-ia/` | ❌ | ❌ | ✅ | ❌ | ✅ |
| **Dashboard de Estoque** | `/estoque/` | ❌ | ❌ | ❌ | ✅ | ✅ |
| **Recebimento de NF-e** | `/estoque/entradas/nova/` | ❌ | ❌ | ❌ | ✅ | ✅ |
| **Registro de Avarias** | `/estoque/avarias/nova/` | ❌ | ❌ | ❌ | ✅ | ✅ |
| **Despacho FEFO de Requisições**| `/estoque/requisicoes/<pk>/` | ❌ | ❌ | ❌ | ✅ | ✅ |
| **Auditoria e Inventário Físico**| `/estoque/inventario/` | ❌ | ❌ | ❌ | ✅ | ✅ |
| **Governança & Super-Log** | `/administracao/` | ❌ | ❌ | ❌ | ❌ | ✅ |

---

## 5. Procedimentos Operacionais Padrão (POP)

### POP-01: Recebimento de NF-e e Alocação Térmica
1. Acesse o menu **Estoque** -> **Entrada de NF-e**.
2. Preencha o Fornecedor homologado, Número da Nota Fiscal e Chave de Acesso de 44 dígitos.
3. Para cada item da nota:
   - Selecione o Insumo correspondente.
   - Digite o Número do Lote do fabricante.
   - Escolha o Local físico de armazenamento (ex: *Câmara de Congelados* para carnes; *Despensa Seca* para cereais).
   - Informe a quantidade líquida entregue, custo unitário e data de validade.
4. Clique em **Registrar Entrada e Atualizar PMP**.
5. O sistema registra a entrada, recalcula o custo médio e emite comprovante no livro-razão.

### POP-02: Liberação de Insumos para a Cozinha (Despacho FEFO)
1. Acesse **Estoque** -> **Requisições da Cozinha**.
2. Localize a requisição do turno correspondente (gerada automaticamente pelo cardápio planejado).
3. Abra os Detalhes da Requisição e confira a coluna **Disponibilidade / Cobertura**:
   - Status verde indica que 100% dos insumos estão garantidos em lotes vigentes.
   - Status vermelho aponta déficit de insumo e impede o despacho.
4. Clique em **Despachar Insumos via FEFO**.
5. O estoque dá baixa automática nos lotes prioritários e atualiza a requisição para **Entregue**.

### POP-03: Auditoria e Inventário Físico Periódico
1. Acesse **Estoque** -> **Auditoria & Inventário**.
2. Selecione o Almoxarifado a ser auditado e clique em **Abrir Novo Inventário**. O sistema congela o saldo teórico contábil daquele momento.
3. Imprima a planilha ou utilize o tablet na interface de contagem às cegas.
4. Digite a quantidade física contada na prateleira/câmara.
5. O sistema exibe o painel de divergências em valor financeiro (R$).
6. O Gestor do Restaurante clica em **Aprovar Balanço e Efetivar Ajustes Contábeis**.
7. O saldo dos lotes é alinhado e o ledger registra as sobras (`AJUSTE_INVENTARIO_SOBRA`) ou faltas (`AJUSTE_INVENTARIO_FALTA`).

---

## 6. Cobertura de Testes Automatizados

A integridade do sistema é garantida por uma bateria de **120 testes automatizados** integrados:
- `test_cardapio_refactor_fase2.py`: Isolamento do hub de cardápios e governança.
- `test_estoque_fase1.py`: Models de lotes, fornecedores, locais e integridade relacional.
- `test_estoque_fase3.py`: Motor matemático FEFO, cálculo de PMP e ledger imutável.
- `test_estoque_fase4.py`: Interfaces web, telas de NF-e, requisições e contagem física.
- `test_estoque_fase5_e2e.py`: Homologação de ponta a ponta, integração nutricional e segurança RBAC.

Para executar toda a suíte de testes:
```bash
python manage.py test
```
*Resultado Homologado:* **120 testes em conformidade (100% pass rate).**
