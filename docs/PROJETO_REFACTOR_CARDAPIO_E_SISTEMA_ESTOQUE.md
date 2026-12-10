# Projeto Arquitetural: Refactor do Sistema de Cardápios e Implementação do Sistema de Estoque Integrado (Bandex RU)

**Data de Elaboração:** 29 de Outubro de 2026  
**Status do Documento:** Especificação Técnica Arquitetural & Executiva  
**Versão:** 1.0  
**Autor:** Engenharia de Software & Arquitetura de Sistemas Bandex  

---

## 1. Diagnóstico do Cenário Atual e Motivação

### 1.1. O Problema da Aba Administração Sobrecarregada
Com a evolução do sistema Bandex através das Fases 1 a 6 (Portaria Dual-Screen, Central de Créditos, Machine Learning de Demanda, Otimizador MILP via HiGHS, Procurement/BOM e Prevenção de Duplicidades), a interface da **Administração** (`/administracao/`) tornou-se um agregador sobrecarregado de links heterogêneos.

Atualmente, na barra de navegação superior e na sub-barra da Administração coexistem:
- **Operação de Catracas em Tempo Real** (`admin_dashboard`, `admin_pontos`);
- **Segurança e Auditoria Imutável** (`admin_super_log`, `admin_funcionarios`);
- **Inteligência de Alunos e Benefícios** (`admin_alunos`, `dossie_aluno`);
- **Nutrição & Cardápios** (`admin_cardapios`, `admin_cardapio_novo`, `admin_cardapios_ia`, `admin_instagram_generator`);
- **Engenharia de Alimentos & Compras** (`admin_compras`, `componente_create`).

Essa concentração gera atrito visual, perda de foco operacional e sobrecarga cognitiva para o usuário. Uma nutricionista buscando aprovar um cardápio da semana ou ajustar uma ficha técnica de preparação (FTP) divide a mesma navegação de um gestor de portaria monitorando o bloqueio de catracas ou de um auditor inspecionando transações financeiras.

### 1.2. A Lacuna do Sistema de Estoque Físico
Atualmente, o modelo `Insumo` possui apenas um campo estático `estoque_atual` e o serviço `ProcurementService` realiza cálculos teóricos de necessidade de compra (Bill of Materials) com base no cardápio e projeção de comensais (Forecast P85). No entanto, **não existe um controle real de almoxarifado**:
1. **Falta de Histórico Transacional:** Não há tabela de movimentações de estoque (`Stock Ledger`), impossibilitando auditorias de quem retirou, quanto retirou e quando.
2. **Inexistência de Lotes e Validades (FEFO/FIFO):** Alimentos perecíveis exigem controle estrito de data de fabricação, validade e lote (normas ANVISA/HACCP), evitando consumo de itens vencidos ou perdas financeiras por deterioração.
3. **Falta de Baixa Real na Produção:** Quando uma refeição é servida, os ingredientes não são debitados do estoque físico com base nas requisições da cozinha ou nos check-ins reais da catraca.
4. **Ausência de Controle de Perdas e Avarias:** Descartes por quebra de cadeia de frio, apodrecimento de hortifrúti ou derramamento não possuem justificativa rastreada.
5. **Inexistência de Rotina de Inventário:** Não há ferramenta para contagem física (cega ou guiada) para conciliação entre o saldo contábil e o saldo de prateleira.

---

## 2. Nova Arquitetura de Informação & Desacoplamento

### 2.1. Topologia de Navegação Global (Navbar)
O sistema Bandex será reorganizado em **5 pilares funcionais independentes e coesos**, acessíveis na Navbar conforme o perfil de permissão do usuário:

```mermaid
graph TD
    User([Usuário Autenticado]) --> Nav[Navbar Global Bandex]
    
    Nav --> M1[1. Portaria & Catracas]
    Nav --> M2[2. Central de Créditos]
    Nav --> M3[3. Cardápios & Nutrição]
    Nav --> M4[4. Estoque & Almoxarifado]
    Nav --> M5[5. Administração & Governança]

    M1 --> M1_1[Seletor de Catraca]
    M1 --> M1_2[Operador de Portaria]
    M1 --> M1_3[Visor do Estudante]

    M2 --> M2_1[Gestão de Estudantes]
    M2 --> M2_2[Recarga Financeira]
    M2 --> M2_3[Emissão de Cartão QR]

    M3 --> M3_1[Calendário de Refeições]
    M3 --> M3_2[Fichas Técnicas - FTP]
    M3 --> M3_3[Otimizador IA - MILP]
    M3 --> M3_4[Modelos Pré-Programados]
    M3 --> M3_5[Artes para Instagram]

    M4 --> M4_1[Painel Geral de Almoxarifado]
    M4 --> M4_2[Movimentações - Entradas/Saídas]
    M4 --> M4_3[Requisições para Cozinha]
    M4 --> M4_4[Lotes & Validades Críticas]
    M4 --> M4_5[Inventário & Balanço Físico]
    M4 --> M4_6[Explosão BOM & Pedidos de Compra]

    M5 --> M5_1[Painel Live das Catracas]
    M5 --> M5_2[Super-Log de Auditoria]
    M5 --> M5_3[Dossiê & Análise de Alunos]
    M5 --> M5_4[Gestão de Funcionários & Perfis]
    M5 --> M5_5[Pontos de Entrada Físicos]
```

---

## 3. Especificação do Módulo de Cardápios & Nutrição (Refactor Total)

O módulo de cardápios passa a ter URL raiz própria: `/cardapios/`. Todo o ambiente de nutrição funcionará em um espaço de trabalho dedicado, moderno, com paleta clara minimalista e modo escuro integrado, contendo uma barra de sub-navegação uniforme.

### 3.1. Estrutura de Telas e Rotas

| URL | View | Descrição Funcional |
| :--- | :--- | :--- |
| `/cardapios/` | `CardapioHubView` | Dashboard visual com o calendário semanal/mensal, calorias médias, indicadores nutricionais e alertas de pendência de cardápio. |
| `/cardapios/calendario/` | `CardapioCalendarioView` | Grade interativa semanal (Segunda a Domingo, Café, Almoço e Jantar) com drag-and-drop de modelos pré-programados e visualização rápida. |
| `/cardapios/planejador/novo/` | `CardapioPlanejadorCreateView` | Interface ergonômica de montagem de refeição: seleção assistida de proteínas, guarnições, acompanhamentos, saladas e sobremesas com cálculo dinâmico de kcal. |
| `/cardapios/planejador/<pk>/editar/` | `CardapioPlanejadorUpdateView` | Edição completa de cardápio já existente com aviso de refeição já servida ou insumos já requisitados. |
| `/cardapios/fichas-tecnicas/` | `FichasTecnicasListView` | Catálogo de itens culinários (`ComponenteCardapio`) e suas fichas técnicas detalhadas (`ComponenteIngrediente`), exibindo porções cruas, líquidas e custos por prato. |
| `/cardapios/fichas-tecnicas/novo/` | `FichaTecnicaCreateView` | Cadastro de novo prato com seleção de insumos do estoque, definição de Fator de Correção (FC) e Fator de Cocção (FCoc). |
| `/cardapios/otimizador-ia/` | `MenuOptimizationView` | Motor de otimização linear inteira mista (MILP via HiGHS), respeitando limites de calorias (PNAE/CFN), custo de insumos e variabilidade. |
| `/cardapios/marketing/` | `InstagramCardapioGeneratorView` | Estúdio de exportação visual para redes sociais: artes 1080x1350 para feed/stories com tipografia institucional, geradas via Pillow. |
| `/cardapios/modelos/` | `ModelosCardapioHubView` | Gestão de cardápios modelo ("Templates") para reutilização instantânea em semanas letivas normais ou especiais. |

### 3.2. Sub-navegação Padronizada (`cardapios_nav.html`)
Componente reutilizável inserido no topo de todas as páginas de nutrição:
```html
<nav class="flex gap-2 overflow-x-auto pb-4 mb-6 text-sm font-semibold border-b border-zinc-200 dark:border-zinc-800">
    <a href="{% url 'cardapios:calendario' %}" class="...">📅 Calendário Semanal</a>
    <a href="{% url 'cardapios:fichas_tecnicas' %}" class="...">📖 Fichas Técnicas (FTP)</a>
    <a href="{% url 'cardapios:otimizador_ia' %}" class="...">🤖 Otimizador com IA (MILP)</a>
    <a href="{% url 'cardapios:modelos' %}" class="...">⚡ Modelos & Templates</a>
    <a href="{% url 'cardapios:marketing' %}" class="...">📸 Artes Instagram</a>
</nav>
```

---

## 4. Especificação do Sistema de Estoque & Almoxarifado Completo

### 4.1. Fundamentação Teórica e Normativa
O controle de estoque em Unidades de Alimentação e Nutrição (UAN) deve seguir os princípios de **Engenharia de Alimentos** e as resoluções da **ANVISA (RDC 216/2004)**:
1. **Regra FEFO (First Expire, First Out) / PEPS (Primeiro que Expira, Primeiro que Sai):** A prioridade de saída do estoque não é meramente a ordem de entrada, mas sim a data de validade mais próxima do vencimento.
2. **Fator de Correção (FC) e Fator de Cocção (FCoc):**
   $$\text{FC} = \frac{\text{Peso Bruto (PB)}}{\text{Peso Líquido (PL)}} \ge 1.000$$
   $$\text{FCoc} = \frac{\text{Peso Cozido (PC)}}{\text{Peso Cru Limpo (PL)}}$$
3. **Preço Médio Ponderado (PMP):**
   $$\text{PMP}_{\text{novo}} = \frac{(\text{Qtd}_{\text{atual}} \times \text{PMP}_{\text{atual}}) + (\text{Qtd}_{\text{entrada}} \times \text{Custo}_{\text{unitário}})}{\text{Qtd}_{\text{atual}} + \text{Qtd}_{\text{entrada}}}$$

---

### 4.2. Diagrama Entidade-Relacionamento do Estoque (ERD)

```mermaid
erDiagram
    Insumo ||--o{ ComponenteIngrediente : "compõe ficha"
    Insumo ||--o{ LoteInsumo : "possui lotes"
    Insumo ||--o{ MovimentacaoEstoque : "registra movimentações"
    
    AlmoxarifadoLocal ||--o{ LoteInsumo : "armazena"
    AlmoxarifadoLocal ||--o{ MovimentacaoEstoque : "origem/destino"
    
    Fornecedor ||--o{ LoteInsumo : "fornece"
    Fornecedor ||--o{ OrdemCompra : "recebe pedido"
    
    CardapioRefeicao ||--o{ RequisicaoProducao : "gera demanda"
    RequisicaoProducao ||--o{ ItemRequisicaoProducao : "contém itens"
    Insumo ||--o{ ItemRequisicaoProducao : "insumo requisitado"
    LoteInsumo ||--o{ ItemRequisicaoProducao : "atendido por"

    InventarioEstoque ||--o{ ItemInventario : "contém contagens"
    Insumo ||--o{ ItemInventario : "insumo auditado"

    MovimentacaoEstoque }o--|| LoteInsumo : "associa lote"
    MovimentacaoEstoque }o--|| User : "operador responsável"
```

---

### 4.3. Modelagem de Dados Detalhada (Django ORM)

#### A. Modelo `AlmoxarifadoLocal` (Locais de Armazenamento)
```python
class TipoLocalArmazenamento(models.TextChoices):
    SECO = "SECO", "Despensa Seca (Grãos, Farinhas, Enlatados)"
    CAMARA_CONGELADOS = "CAMARA_CONGELADOS", "Câmara de Congelados (-18°C) - Carnes e Aves"
    CAMARA_RESFRIADOS = "CAMARA_RESFRIADOS", "Câmara de Resfriados (0°C a 4°C) - Laticínios e Embutidos"
    HORTIFRUTI = "HORTIFRUTI", "Área Climatizada de Hortifrúti (8°C a 12°C)"
    QUIMICOS = "QUIMICOS", "DML - Produtos de Limpeza e Sanitizantes"

class AlmoxarifadoLocal(models.Model):
    codigo = models.SlugField(max_length=30, unique=True)
    nome = models.CharField(max_length=100)
    tipo = models.CharField(max_length=30, choices=TipoLocalArmazenamento.choices)
    temperatura_monitorada = models.BooleanField(default=False)
    temperatura_alvo_celsius = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    capacidade_m3 = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    ativo = models.BooleanField(default=True)
```

#### B. Modelo `Fornecedor`
```python
class Fornecedor(models.Model):
    razao_social = models.CharField(max_length=200)
    nome_fantasia = models.CharField(max_length=150)
    cnpj = models.CharField(max_length=18, unique=True, db_index=True)
    inscricao_estadual = models.CharField(max_length=30, blank=True, default="")
    numero_contrato_licitacao = models.CharField(max_length=60, blank=True, default="")
    email_pedidos = models.EmailField()
    telefone_contato = models.CharField(max_length=30)
    lead_time_padrao_dias = models.PositiveSmallIntegerField(default=3)
    prazo_pagamento = models.CharField(max_length=50, default="30 dias da NF")
    ativo = models.BooleanField(default=True)
```

#### C. Modelo `LoteInsumo` (Rastreabilidade e FEFO)
```python
class StatusLote(models.TextChoices):
    ATIVO = "ATIVO", "Ativo / Liberado para Consumo"
    QUARENTENA = "QUARENTENA", "Em Quarentena / Análise de Qualidade"
    VENCIDO = "VENCIDO", "Vencido / Bloqueado"
    ESGOTADO = "ESGOTADO", "Totalmente Consumido"
    REJEITADO = "REJEITADO", "Rejeitado na Entrega"

class LoteInsumo(models.Model):
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="lotes")
    numero_lote = models.CharField(max_length=60, db_index=True)
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="lotes_fornecidos")
    local_armazenamento = models.ForeignKey(AlmoxarifadoLocal, on_delete=models.PROTECT, related_name="lotes_alocados")
    data_fabricacao = models.DateField(null=True, blank=True)
    data_validade = models.DateField(db_index=True)
    quantidade_inicial = models.DecimalField(max_digits=12, decimal_places=3)
    quantidade_atual = models.DecimalField(max_digits=12, decimal_places=3)
    custo_unitario_aquisicao = models.DecimalField(max_digits=10, decimal_places=4)
    status = models.CharField(max_length=20, choices=StatusLote.choices, default=StatusLote.ATIVO, db_index=True)
    numero_nota_fiscal = models.CharField(max_length=60, blank=True, default="")
    chave_acesso_nfe = models.CharField(max_length=44, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["insumo", "status", "data_validade"], name="idx_lote_fefo"),
        ]
```

#### D. Modelo `MovimentacaoEstoque` (Ledger Contábil de Estoque)
```python
class TipoMovimentacaoEstoque(models.TextChoices):
    ENTRADA_COMPRA = "ENTRADA_COMPRA", "Entrada por Nota Fiscal / Compra"
    ENTRADA_DOACAO = "ENTRADA_DOACAO", "Entrada por Doação / Termo de Fomento"
    SAIDA_COZINHA = "SAIDA_COZINHA", "Saída para Produção / Cozinha Central"
    SAIDA_AVARIA = "SAIDA_AVARIA", "Saída por Avaria / Quebra de Embalagem"
    SAIDA_VALIDADE = "SAIDA_VALIDADE", "Saída por Validade Vencida / Deterioração"
    SAIDA_DESCARTE_CONTAMINACAO = "SAIDA_DESCARTE_CONTAMINACAO", "Descarte por Não-Conformidade Sanitária"
    AJUSTE_INVENTARIO_SOBRA = "AJUSTE_INVENTARIO_SOBRA", "Ajuste de Balanço (Sobra de Contagem)"
    AJUSTE_INVENTARIO_FALTA = "AJUSTE_INVENTARIO_FALTA", "Ajuste de Balanço (Falta de Contagem)"
    TRANSFERENCIA_ENTRE_LOCAIS = "TRANSFERENCIA_ENTRE_LOCAIS", "Transferência entre Almoxarifados"

class MovimentacaoEstoque(models.Model):
    data_hora = models.DateTimeField(default=timezone.now, db_index=True)
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="movimentacoes")
    lote = models.ForeignKey(LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True, related_name="movimentacoes")
    local_origem = models.ForeignKey(AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name="saidas")
    local_destino = models.ForeignKey(AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name="entradas")
    tipo = models.CharField(max_length=35, choices=TipoMovimentacaoEstoque.choices, db_index=True)
    quantidade = models.DecimalField(max_digits=12, decimal_places=3, help_text="Sempre positiva.")
    saldo_anterior = models.DecimalField(max_digits=12, decimal_places=3)
    saldo_posterior = models.DecimalField(max_digits=12, decimal_places=3)
    custo_unitario_momento = models.DecimalField(max_digits=10, decimal_places=4)
    valor_total_movimento = models.DecimalField(max_digits=12, decimal_places=2)
    documento_fiscal = models.CharField(max_length=100, blank=True, default="")
    requisicao_origem = models.ForeignKey("RequisicaoProducao", on_delete=models.SET_NULL, null=True, blank=True)
    operador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    observacao_motivo = models.TextField(blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)
```

#### E. Modelo `RequisicaoProducao` (Envio de Insumos para a Cozinha)
Vincula a explosão de materiais do cardápio do dia com a saída do estoque:
```python
class StatusRequisicaoProducao(models.TextChoices):
    RASCUNHO = "RASCUNHO", "Planejada / Em Aberto"
    SEPARADA = "SEPARADA", "Separada no Almoxarifado"
    ENTREGUE = "ENTREGUE", "Recebida na Cozinha Central (Baixa Efetivada)"
    CANCELADA = "CANCELADA", "Cancelada"

class RequisicaoProducao(models.Model):
    codigo = models.CharField(max_length=40, unique=True)
    cardapio = models.ForeignKey(CardapioRefeicao, on_delete=models.PROTECT, related_name="requisicoes_estoque")
    data_refeicao = models.DateField(db_index=True)
    tipo_refeicao = models.CharField(max_length=20, choices=TipoRefeicao.choices)
    comensais_previstos = models.PositiveIntegerField(help_text="Projeção P85 do modelo de Machine Learning.")
    comensais_reais_atendidos = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=StatusRequisicaoProducao.choices, default=StatusRequisicaoProducao.RASCUNHO)
    nutricionista_responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requisicoes_solicitadas")
    almoxarife_atendente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="requisicoes_atendidas")
    criado_em = models.DateTimeField(auto_now_add=True)
    finalizado_em = models.DateTimeField(null=True, blank=True)

class ItemRequisicaoProducao(models.Model):
    requisicao = models.ForeignKey(RequisicaoProducao, on_delete=models.CASCADE, related_name="itens")
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT)
    lote_atendido = models.ForeignKey(LoteInsumo, on_delete=models.PROTECT, null=True, blank=True)
    quantidade_teorica_calculada = models.DecimalField(max_digits=12, decimal_places=3, help_text="Baseada na FTP x Comensais Previstos.")
    quantidade_efetivamente_entregue = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
```

#### F. Modelo `InventarioEstoque` (Contagem Física e Auditoria)
```python
class StatusInventario(models.TextChoices):
    ABERTO = "ABERTO", "Contagem em Andamento (Estoque Congelado)"
    CONCILIADO = "CONCILIADO", "Aguardando Aprovação de Ajuste"
    APROVADO = "APROVADO", "Finalizado com Lançamentos de Ajuste Gerados"
    CANCELADO = "CANCELADO", "Cancelado"

class InventarioEstoque(models.Model):
    codigo = models.CharField(max_length=40, unique=True)
    local = models.ForeignKey(AlmoxarifadoLocal, on_delete=models.PROTECT)
    data_abertura = models.DateTimeField(default=timezone.now)
    data_conclusao = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=StatusInventario.choices, default=StatusInventario.ABERTO)
    responsavel_abertura = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="inventarios_iniciados")
    responsavel_aprovacao = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="inventarios_aprovados")
    valor_total_divergencia = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

class ItemInventario(models.Model):
    inventario = models.ForeignKey(InventarioEstoque, on_delete=models.CASCADE, related_name="itens_contados")
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT)
    lote = models.ForeignKey(LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True)
    saldo_sistema_congelado = models.DecimalField(max_digits=12, decimal_places=3)
    saldo_fisico_contado = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    diferenca = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    custo_unitario_momento = models.DecimalField(max_digits=10, decimal_places=4)
```

---

## 5. Integração Tripla: Cardápios, Compras e Catracas

### 5.1. Fluxo Integrado de Ponta a Ponta

```mermaid
sequenceDiagram
    autonumber
    actor Nutri as Nutricionista
    participant Cardapio as Módulo de Cardápio
    participant IA as Forecast ML & Otimizador MILP
    participant Estoque as Sistema de Estoque
    participant Fornec as Fornecedores Licitados
    participant Catraca as Catracas do RU (Portaria)

    Nutri->>Cardapio: Planeja cardápio da próxima semana
    Cardapio->>IA: Solicita estimativa P85 de comensais
    IA-->>Cardapio: Projeção de comensais por turno
    Cardapio->>Estoque: Realiza Explosão de FTP (Bill of Materials)
    Estoque-->>Cardapio: Relatório de Disponibilidade x Saldo Atual
    
    alt Insumos Insuficientes
        Cardapio->>Fornec: Gera Ordem de Compra automatizada
        Fornec-->>Estoque: Entrega Mercadorias com NF-e
        Estoque->>Estoque: Recebimento: Cadastra Lotes (FEFO), Atualiza PMP e Saldo
    end

    Note over Cardapio,Estoque: No dia da refeição (06:00)
    Cardapio->>Estoque: Dispara Requisição de Produção
    Estoque->>Estoque: Baixa automática de insumos dos lotes mais antigos (FEFO)
    
    Note over Catraca,Estoque: Durante o Turno de Refeição
    Catraca->>Catraca: Alunos passam cartão (Check-in)
    Catraca->>Estoque: Apura total real de refeições servidas vs projetadas
    Estoque->>Estoque: Calcula desperdício residual ou sobras limpas
```

### 5.2. Algoritmo de Baixa Automática FEFO (`StockDeductionEngine`)
Ao requisitar um insumo para a cozinha, o sistema localiza os lotes ordenados por data de validade crescente:
```python
def debitar_insumo_fefo(insumo_id: int, quantidade_necessaria: Decimal, operador, requisicao=None) -> List[MovimentacaoEstoque]:
    with transaction.atomic():
        insumo = Insumo.objects.select_for_update().get(pk=insumo_id)
        if insumo.estoque_atual < quantidade_necessaria:
            raise EstoqueInsuficienteError(f"Estoque insuficiente de {insumo.nome}. Disponível: {insumo.estoque_atual}, Requerido: {quantidade_necessaria}")
        
        lotes = LoteInsumo.objects.select_for_update().filter(
            insumo=insumo,
            status=StatusLote.ATIVO,
            quantidade_atual__gt=0,
            data_validade__gte=timezone.now().date()
        ).order_by("data_validade", "id")

        qtd_restante = quantidade_necessaria
        movimentos = []

        for lote in lotes:
            if qtd_restante <= 0:
                break
            
            deducao = min(lote.quantidade_atual, qtd_restante)
            saldo_anterior_insumo = insumo.estoque_atual
            
            lote.quantidade_atual -= deducao
            if lote.quantidade_atual == 0:
                lote.status = StatusLote.ESGOTADO
            lote.save(update_fields=["quantidade_atual", "status", "atualizado_em"])

            insumo.estoque_atual -= deducao
            insumo.save(update_fields=["estoque_atual", "atualizado_em"])

            mov = MovimentacaoEstoque.objects.create(
                insumo=insumo,
                lote=lote,
                local_origem=lote.local_armazenamento,
                tipo=TipoMovimentacaoEstoque.SAIDA_COZINHA,
                quantidade=deducao,
                saldo_anterior=saldo_anterior_insumo,
                saldo_posterior=insumo.estoque_atual,
                custo_unitario_momento=lote.custo_unitario_aquisicao,
                valor_total_movimento=round(deducao * lote.custo_unitario_aquisicao, 2),
                requisicao_origem=requisicao,
                operador=operador,
                observacao_motivo=f"Baixa FEFO para atendimento de requisição {requisicao.codigo if requisicao else 'MANUAL'}."
            )
            movimentos.append(mov)
            qtd_restante -= deducao

        return movimentos
```

---

## 6. Especificação das Novas Telas do Módulo de Estoque (`/estoque/`)

### 6.1. Painel Geral de Almoxarifado (`/estoque/`)
- **Indicadores Executivos em Cards Minimalistas:**
  - Valor Financeiro Total Imobilizado em Estoque (R$).
  - Total de Itens abaixo do Estoque Mínimo (com badge de perigo vermelho pulsante).
  - Lotes com Validade Crítica nos próximos 7 dias (alerta preventivo de desperdício).
  - Total de Movimentações Registradas Hoje (Entradas vs Saídas).
- **Tabela de Insumos com Busca Rápida:**
  - SKU, Nome, Categoria, Unidade Base, Saldo Físico, Saldo Mínimo, Custo Unitário Médio (PMP), Ações (Ver Lotes, Extrato de Movimentações, Ajuste).

### 6.2. Entrada de Mercadorias / Nota Fiscal (`/estoque/entradas/nova/`)
- Formulário inteligente de conferência de entrega:
  - Seleção do Fornecedor Licitado.
  - Chave da NF-e (44 dígitos) e Número da Nota.
  - Grid dinâmico de itens: Insumo, Quantidade Entregue, Data de Validade do Fabricante, Lote do Fornecedor, Local de Alocação (ex: Câmara Fria 1) e Preço Unitário da Nota.
  - Cálculo automático em tempo real do novo PMP e atualização de saldo sob transação segura.

### 6.3. Registro de Perdas, Avarias e Descarte (`/estoque/avarias/nova/`)
- Registro obrigatório de descarte com justificativa:
  - Insumo e seleção do Lote específico afetado.
  - Quantidade avariada.
  - Tipo de Perda (Quebra de Embalagem, Vencimento, Falha de Refrigeração, Não-conformidade sensorial).
  - Laudo fotográfico opcional (upload) e assinatura do nutricionista responsável.

### 6.4. Requisições da Cozinha (`/estoque/requisicoes/`)
- Lista de requisições geradas automaticamente para cada turno de refeição.
- Botão **"CONFERIR E DISPENSAR INSUMOS (FEFO)"**: O sistema sugere exatamente de quais câmaras/prateleiras e lotes retirar cada ingrediente.

### 6.5. Auditoria & Balanço Físico (`/estoque/inventario/`)
- Módulo de contagem periódica:
  - Seleção do Almoxarifado (ex: Despensa Seca).
  - Bloqueio temporário de movimentações no local.
  - Interface de digitação cega (operador digita a quantidade física encontrada sem ver o valor teórico do sistema, evitando viés de confirmação).
  - Painel gerencial de divergência: realce de sobras e faltas em percentual e valor monetário.
  - Botão de aprovação gerencial que gera automaticamente os lançamentos contábeis compensatórios de inventário.

---

## 7. Nova Estrutura da Aba Administração (Governança Pura)

Após a migração dos sistemas de Cardápio e Estoque para seus hubs próprios, a **Aba Administração (`/administracao/`)** recupera sua clareza cirúrgica e foco em **Governança, Controle Operacional e Segurança**:

```html
<!-- Sub-navegação Redesenhada da Administração -->
<nav class="flex gap-2 overflow-x-auto pb-4 mb-6 text-sm font-semibold border-b border-zinc-200 dark:border-zinc-800">
    <a href="{% url 'core:admin_dashboard' %}" class="...">⚡ Painel Live (Catracas)</a>
    <a href="{% url 'core:admin_super_log' %}" class="...">🛡️ Super-Log de Auditoria</a>
    <a href="{% url 'core:admin_alunos' %}" class="...">🎓 Análise de Estudantes & Cotas</a>
    <a href="{% url 'core:admin_funcionarios' %}" class="...">👥 Operadores & Permissões</a>
    <a href="{% url 'core:admin_pontos' %}" class="...">🚧 Pontos de Entrada & Catracas</a>
</nav>
```

---

## 8. Matriz de Permissões e Segurança de Acesso

| Perfil / Grupo | Portaria | Central Créditos | Cardápios | Estoque & Almoxarifado | Administração & Auditoria |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Operador de Catraca** | Total (Validação) | Apenas Leitura | Apenas Visualizar Hoje | Bloqueado | Bloqueado |
| **Atendente de Créditos**| Bloqueado | Total (Cadastro/Recarga)| Apenas Visualizar Hoje | Bloqueado | Bloqueado |
| **Nutricionista / UAN**  | Bloqueado | Consulta Aluno | **Total** (FTP, IA, Menus)| Requisições / Consulta | Bloqueado |
| **Almoxarife / Estoquista**| Bloqueado | Bloqueado | Consulta Cardápio | **Total** (Entradas, Lotes, Baixas)| Bloqueado |
| **Gestor Geral / Administrador**| Total | Total | Total | Total | **Total** |

---

## 9. Plano de Implementação em Fases e Tarefas

```mermaid
gantt
    title Cronograma de Execução: Refactor de Cardápios & Novo Estoque
    dateFormat  YYYY-MM-DD
    section Fase 1: Arquitetura & Models
    Criação dos Models de Estoque (Lote, Movimentação, Almoxarifado, Fornecedor) :2026-11-01, 3d
    Migrações Django e Seed de Fornecedores/Locais :2026-11-04, 2d
    section Fase 2: Refactor Cardápios
    Isolamento do Hub /cardapios/ e Sub-nav :2026-11-06, 2d
    Migração das Views de Calendário, Fichas Técnicas, IA e Instagram :2026-11-08, 3d
    Limpeza da Aba Administração :2026-11-11, 1d
    section Fase 3: Motor de Estoque
    Serviço de Ledger e Motor FEFO (Entradas, Saídas, Avarias) :2026-11-12, 3d
    Integração FTP x Requisições de Cozinha Automáticas :2026-11-15, 3d
    section Fase 4: Telas de Almoxarifado
    Dashboard de Estoque e Telas de Entrada de NF-e :2026-11-18, 3d
    Interface de Inventário Físico e Ajustes :2026-11-21, 2d
    section Fase 5: Testes & Homologação
    Bateria de Testes Automatizados (80+ novos testes) :2026-11-23, 3d
    Homologação com Equipe de Nutrição e Almoxarifado :2026-11-26, 2d
```

### 9.1. Detalhamento dos Testes Automatizados a Implementar
1. `test_fefo_prioriza_lote_com_vencimento_proximo`: Garante que baixas automáticas sempre consomem primeiro os lotes mais próximos de expirar.
2. `test_pmp_recalculado_corretamente_na_entrada`: Garante precisão centesimal no custo médio ponderado.
3. `test_requisicao_producao_bloqueia_se_estoque_insuficiente`: Impede liberação de cardápio sem insumos garantidos.
4. `test_isolamento_de_rotas_e_permissoes`: Nutricionistas não acessam catracas operacionais; estoquistas não alteram saldos de alunos; operadores de portaria não deletam fichas técnicas.

---

## 10. Conclusão e Próximos Passos
Este projeto estabelece as fundações para que o **Bandex** funcione como um verdadeiro **ERP Universitário Integrado de Alimentação**, eliminando a poluição da aba administrativa e conferindo rastreabilidade contábil, sanitária e nutricional de nível industrial à operação diária do Restaurante Universitário.
