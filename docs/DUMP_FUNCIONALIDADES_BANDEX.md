# DUMP COMPLETO DE INFORMAÇÕES — SISTEMA BANDEX

> Documento exaustivo de referência técnica e funcional extraído diretamente do código-fonte.

## 1. MODELOS DE DADOS (`core/models.py`)

### `_ImmutableLedgerQuerySet` (models.QuerySet)

- Método/Propriedade `update()`
- Método/Propriedade `delete()`

### `_ImmutableLedgerManager` (models.Manager.from_queryset(_ImmutableLedgerQuerySet))

- Método/Propriedade `bulk_update(objs, fields, batch_size)`

### `ImmutableLedgerModel` (models.Model)

- Campo `objects`: `_ImmutableLedgerManager()`
- Método/Propriedade `save()`
- Método/Propriedade `delete()`

### `PerfilFuncionario` (models.Model)

Extensão do usuário para controle de permissões por módulo:
- Entrada no Bandejão (Catracas)
- Central de Créditos e Manutenção
- Administração & BI

- Campo `user`: `models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='perfil_funcionario')`
- Campo `nome_completo`: `models.CharField(max_length=150)`
- Campo `pode_acessar_catraca`: `models.BooleanField(default=False, verbose_name='Acesso à Entrada do Bandejão (Catracas)', help_text='Permite ao funcionário operar o termin`
- Campo `pode_acessar_central`: `models.BooleanField(default=False, verbose_name='Acesso à Central de Créditos', help_text='Permite cadastrar estudantes, tirar fotos e adici`
- Campo `pode_acessar_admin`: `models.BooleanField(default=False, verbose_name='Acesso à Administração & BI', help_text='Permite gerenciar turnos, cardápios, funcionários `
- Campo `pode_acessar_cardapios`: `models.BooleanField(default=False, verbose_name='Acesso a Cardápios & Nutrição', help_text='Permite planejar cardápios, gerenciar fichas téc`
- Campo `pode_acessar_estoque`: `models.BooleanField(default=False, verbose_name='Acesso ao Estoque & Almoxarifado', help_text='Permite gerenciar insumos, entradas com NF-e,`
- Campo `ativo`: `models.BooleanField(default=True)`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Método/Propriedade `__str__()`

### `Estudante` (models.Model)

Representa o estudante cadastrado no sistema Bandex.
A matrícula é rigorosamente tratada como string para garantir que '1' != '00000000001'.

- Campo `matricula`: `models.CharField(max_length=11, unique=True, db_index=True, validators=[validar_matricula_estrita], help_text='Matrícula com 1 a 11 dígitos `
- Campo `nome_completo`: `models.CharField(max_length=200, db_index=True)`
- Campo `pronome`: `models.CharField(max_length=40, default='Ele/Dele', blank=True, help_text='Ex: Ele/Dele, Ela/Dela, Elu/Delu')`
- Campo `foto`: `models.ImageField(upload_to=estudante_foto_upload_to, null=True, blank=True, help_text='Foto capturada pela webcam ou enviada na Central de `
- Campo `categoria`: `models.CharField(max_length=20, choices=CategoriaEstudante.choices, default=CategoriaEstudante.GERAL, db_index=True)`
- Campo `status_elegibilidade`: `models.CharField(max_length=20, choices=StatusElegibilidade.choices, default=StatusElegibilidade.ATIVO, db_index=True, help_text='Determina `
- Campo `motivo_inelegibilidade`: `models.CharField(max_length=255, blank=True, default='', help_text='Detalhamento complementar se status não for ATIVO.')`
- Campo `saldo`: `models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'), validators=[MinValueValidator(Decimal('0.00'))], help_text='Sa`
- Campo `permite_dois_almocos_por_janta`: `models.BooleanField(default=False, help_text='Autorização para retirar 2 almoços no mesmo dia em troca do jantar.')`
- Campo `permite_duas_jantas_por_almoco`: `models.BooleanField(default=False, help_text='Autorização para retirar 2 jantares no mesmo dia em troca do almoço de amanhã.')`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Campo `atualizado_em`: `models.DateTimeField(auto_now=True)`
- Método/Propriedade `__str__()`
- Método/Propriedade `save()`
- Método/Propriedade `is_isento()`
- Método/Propriedade `is_elegivel()`

### `PontoDeEntrada` (models.Model)

- Campo `codigo`: `models.SlugField(max_length=30, unique=True, help_text='Identificador único (ex: catraca-01, entrada-lateral).')`
- Campo `nome`: `models.CharField(max_length=100, help_text='Nome descritivo (ex: Catraca 01 - Principal).')`
- Campo `ativo`: `models.BooleanField(default=True)`
- Campo `ultimo_evento_id`: `models.BigIntegerField(default=0)`
- Campo `ultimo_evento_payload`: `models.JSONField(default=dict, blank=True)`
- Campo `ultimo_evento_em`: `models.DateTimeField(null=True, blank=True)`
- Método/Propriedade `__str__()`

### `ConfiguracaoOperacional` (models.Model)

- Campo `id`: `models.PositiveSmallIntegerField(primary_key=True, default=1)`
- Campo `cafe_aberto`: `models.BooleanField(default=False)`
- Campo `almoco_aberto`: `models.BooleanField(default=False)`
- Campo `jantar_aberto`: `models.BooleanField(default=False)`
- Campo `bloqueio_emergencia`: `models.BooleanField(default=False, help_text='Se True, bloqueia todas as catracas imediatamente independente dos turnos.')`
- Campo `atualizado_em`: `models.DateTimeField(auto_now=True)`
- Campo `atualizado_por`: `models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)`
- Método/Propriedade `__str__()`
- Método/Propriedade `get_refeicao_ativa()`

### `ComponenteCardapio` (models.Model)

- Campo `nome`: `models.CharField(max_length=120)`
- Campo `tipo`: `models.CharField(max_length=30, choices=TipoComponenteCardapio.choices, db_index=True)`
- Campo `categoria_proteica`: `models.CharField(max_length=50, blank=True, default='', db_index=True, help_text='Taxonomia da proteína para IA (ex: Bovina, Frango, Suína, `
- Campo `metodo_cocao`: `models.CharField(max_length=50, blank=True, default='', help_text='Método culinário principal (ex: Grelhado, Assado, Cozido, Frito).')`
- Campo `valor_energetico_kcal`: `models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(Decimal('0.00'))], help_text='Calorias (kcal) por porção p`
- Campo `ingredientes`: `models.TextField(blank=True, default='', verbose_name='Ingredientes por Porção', help_text='Ingredientes necessários por porção padrão servi`
- Campo `vezes_utilizado`: `models.PositiveIntegerField(default=0)`
- Campo `ultima_utilizacao`: `models.DateField(null=True, blank=True)`
- Campo `ativo`: `models.BooleanField(default=True)`
- Método/Propriedade `__str__()`

### `Insumo` (models.Model)

Representa a matéria-prima adquirida junto aos fornecedores institucionais.
Contém os coeficientes fundamentais de engenharia de alimentos e estoque.

- Campo `codigo_sku`: `models.CharField(max_length=60, unique=True, db_index=True)`
- Campo `nome`: `models.CharField(max_length=150, unique=True, db_index=True)`
- Campo `categoria`: `models.CharField(max_length=50, choices=CategoriaInsumo.choices, default=CategoriaInsumo.OUTROS, db_index=True)`
- Campo `unidade_base`: `models.CharField(max_length=10, choices=UnidadeBaseInsumo.choices, default=UnidadeBaseInsumo.KG)`
- Campo `fator_correcao`: `models.DecimalField(max_digits=6, decimal_places=3, default=Decimal('1.000'), validators=[MinValueValidator(Decimal('1.000'))], help_text='F`
- Campo `fator_coccao`: `models.DecimalField(max_digits=6, decimal_places=3, default=Decimal('1.000'), validators=[MinValueValidator(Decimal('0.010'))], help_text='F`
- Campo `custo_unitario`: `models.DecimalField(max_digits=10, decimal_places=4, default=Decimal('0.0000'), validators=[MinValueValidator(Decimal('0.0000'))], help_text`
- Campo `estoque_atual`: `models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'), validators=[MinValueValidator(Decimal('0.000'))], help_text='`
- Campo `estoque_minimo`: `models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'), validators=[MinValueValidator(Decimal('0.000'))], help_text='`
- Campo `lead_time_dias`: `models.PositiveSmallIntegerField(default=3, help_text='Tempo médio de reposição pelo fornecedor em dias.')`
- Campo `ativo`: `models.BooleanField(default=True)`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Campo `atualizado_em`: `models.DateTimeField(auto_now=True)`
- Método/Propriedade `__str__()`
- Método/Propriedade `is_abaixo_estoque_minimo()`
- Método/Propriedade `preco_medio_ponderado()`
- Método/Propriedade `preco_medio_ponderado(value)`

### `ComponenteIngrediente` (models.Model)

Ficha Técnica de Preparação (FTP): Vincula cada prato (ComponenteCardapio)
aos seus insumos constituintes com porções unitárias estritas por comensal.

- Campo `componente`: `models.ForeignKey(ComponenteCardapio, on_delete=models.CASCADE, related_name='itens_ficha_tecnica')`
- Campo `insumo`: `models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name='utilizado_em_componentes')`
- Campo `quantidade_liquida_porcao`: `models.DecimalField(max_digits=9, decimal_places=4, validators=[MinValueValidator(Decimal('0.0001'))], help_text='Quantidade líquida (pronta`
- Campo `quantidade_bruta_porcao`: `models.DecimalField(max_digits=9, decimal_places=4, validators=[MinValueValidator(Decimal('0.0001'))], help_text='Quantidade bruta requerida`
- Campo `descricao_original`: `models.CharField(max_length=200, blank=True, default='', help_text='Texto original da receita (ex: 60g de arroz agulhinha cru).')`
- Método/Propriedade `save()`
- Método/Propriedade `__str__()`

### `CalendarioAcademico` (models.Model)

Dimensão Temporal Universitária: Alimenta o modelo de Machine Learning com
as variáveis exógenas mais correlacionadas com a presença no Restaurante Universitário.

- Campo `data`: `models.DateField(primary_key=True)`
- Campo `is_letivo`: `models.BooleanField(default=True, db_index=True)`
- Campo `semana_semestre`: `models.PositiveSmallIntegerField(default=1, help_text='Número da semana no período letivo (1 a 18). 0 se férias/recesso.')`
- Campo `is_semana_provas`: `models.BooleanField(default=False, db_index=True)`
- Campo `is_recesso`: `models.BooleanField(default=False)`
- Campo `is_feriado`: `models.BooleanField(default=False)`
- Campo `is_emenda_feriado`: `models.BooleanField(default=False, help_text='Emenda ou ponte de feriado.')`
- Campo `descricao_evento`: `models.CharField(max_length=150, blank=True, default='')`
- Método/Propriedade `__str__()`

### `MetricaConsumoRefeicao` (models.Model)

Data Mart / Tabela Analítica de Rollup Diário:
Armazena o consolidado fechado de cada turno. Elimina a necessidade
de scanear milhões de linhas em LogAcessoBandejao para inferência da IA.

- Campo `data_refeicao`: `models.DateField(db_index=True)`
- Campo `tipo_refeicao`: `models.CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True)`
- Campo `cardapio`: `models.ForeignKey('CardapioRefeicao', on_delete=models.SET_NULL, null=True, blank=True, related_name='metricas_fechadas')`
- Campo `hash_cardapio`: `models.CharField(max_length=64, blank=True, default='', db_index=True)`
- Campo `categoria_proteina_principal`: `models.CharField(max_length=50, blank=True, default='', db_index=True)`
- Campo `total_checkins`: `models.PositiveIntegerField(default=0)`
- Campo `total_bolsistas`: `models.PositiveIntegerField(default=0)`
- Campo `total_pagantes`: `models.PositiveIntegerField(default=0)`
- Campo `desperdicio_total_kg`: `models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Método/Propriedade `__str__()`

### `CardapioRefeicao` (models.Model)

Cardápio servido em uma data e turno específicos.
O cálculo energético faz a média entre as proteínas disponíveis (principal + secundária opcional + opção vegana),
pois o estudante consome apenas uma das opções proteicas.

- Campo `data_refeicao`: `models.DateField(db_index=True)`
- Campo `tipo_refeicao`: `models.CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True)`
- Campo `proteina_principal`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_proteina', limit_choices_to={'tipo': TipoCompon`
- Campo `proteina_secundaria`: `models.ForeignKey(ComponenteCardapio, on_delete=models.SET_NULL, null=True, blank=True, related_name='cardapios_como_proteina_secundaria', l`
- Campo `opcao_vegana`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_vegano', limit_choices_to={'tipo': TipoComponen`
- Campo `guarnicao`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='cardapios_como_guarnicao', limit_choices_to={'tipo': TipoCompo`
- Campo `bebida`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, null=True, blank=True, related_name='cardapios_como_bebida', limit_choices_t`
- Campo `fruta`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, null=True, blank=True, related_name='cardapios_como_fruta', limit_choices_to`
- Campo `acompanhamentos`: `models.ManyToManyField(ComponenteCardapio, related_name='cardapios_acompanhamentos', blank=True)`
- Campo `saladas`: `models.ManyToManyField(ComponenteCardapio, related_name='cardapios_saladas', blank=True)`
- Campo `bebidas`: `models.ManyToManyField(ComponenteCardapio, related_name='cardapios_bebidas', blank=True)`
- Campo `sobremesas`: `models.ManyToManyField(ComponenteCardapio, related_name='cardapios_sobremesas', blank=True)`
- Campo `calorias_totais`: `models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'), help_text='Cálculo calórico: Média(Proteínas + Vegano) + Guarni`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Método/Propriedade `__str__()`
- Método/Propriedade `calcular_calorias_totais()`
- Método/Propriedade `gerar_snapshot_json()`

### `RefeicaoPreProgramada` (models.Model)

Refeição pré-programada (modelo/template) com composição de pratos pronta.
Permite copiar e aplicar instantaneamente para qualquer data e turno sem redigitar.

- Campo `nome`: `models.CharField(max_length=150, unique=True, help_text='Nome da refeição pré-programada (ex: Feijoada Tradicional).')`
- Campo `descricao`: `models.TextField(blank=True, default='', help_text='Observações ou detalhes do modelo.')`
- Campo `tipo_refeicao_padrao`: `models.CharField(max_length=20, choices=TipoRefeicao.choices, default=TipoRefeicao.ALMOCO, help_text='Turno padrão sugerido (Almoço, Jantar `
- Campo `proteina_principal`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='modelos_como_proteina', limit_choices_to={'tipo': TipoComponen`
- Campo `proteina_secundaria`: `models.ForeignKey(ComponenteCardapio, on_delete=models.SET_NULL, null=True, blank=True, related_name='modelos_como_proteina_secundaria', lim`
- Campo `opcao_vegana`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='modelos_como_vegano', limit_choices_to={'tipo': TipoComponente`
- Campo `guarnicao`: `models.ForeignKey(ComponenteCardapio, on_delete=models.PROTECT, related_name='modelos_como_guarnicao', limit_choices_to={'tipo': TipoCompone`
- Campo `acompanhamentos`: `models.ManyToManyField(ComponenteCardapio, related_name='modelos_acompanhamentos', blank=True)`
- Campo `saladas`: `models.ManyToManyField(ComponenteCardapio, related_name='modelos_saladas', blank=True)`
- Campo `bebidas`: `models.ManyToManyField(ComponenteCardapio, related_name='modelos_bebidas', blank=True)`
- Campo `sobremesas`: `models.ManyToManyField(ComponenteCardapio, related_name='modelos_sobremesas', blank=True)`
- Campo `ativo`: `models.BooleanField(default=True)`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Campo `atualizado_em`: `models.DateTimeField(auto_now=True)`
- Método/Propriedade `__str__()`
- Método/Propriedade `calcular_calorias_totais()`
- Método/Propriedade `to_dict()`

### `LogAcessoBandejao` (ImmutableLedgerModel)

- Campo `objects`: `_ImmutableLedgerManager()`
- Campo `data_hora`: `models.DateTimeField(default=timezone.now, db_index=True)`
- Campo `data_referencia`: `models.DateField(db_index=True)`
- Campo `matricula_lida`: `models.CharField(max_length=30, db_index=True)`
- Campo `estudante`: `models.ForeignKey(Estudante, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_acesso')`
- Campo `nome_estudante_snapshot`: `models.CharField(max_length=200, blank=True, default='')`
- Campo `categoria_estudante_snapshot`: `models.CharField(max_length=20, blank=True, default='')`
- Campo `ponto_entrada`: `models.ForeignKey(PontoDeEntrada, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs')`
- Campo `operador`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)`
- Campo `tipo_refeicao`: `models.CharField(max_length=20, db_index=True)`
- Campo `acesso_liberado`: `models.BooleanField(db_index=True)`
- Campo `codigo_decisao`: `models.CharField(max_length=60, choices=MotivoDecisaoAcesso.choices, db_index=True)`
- Campo `mensagem_decisao`: `models.CharField(max_length=255)`
- Campo `numero_entrada_no_turno`: `models.PositiveSmallIntegerField(default=0, help_text='0 se negado, 1 para refeição normal, 2 para refeição de troca.')`
- Campo `foi_refeicao_troca`: `models.BooleanField(default=False, db_index=True)`
- Campo `tipo_troca`: `models.CharField(max_length=40, choices=TipoTrocaRefeicao.choices, default=TipoTrocaRefeicao.NENHUMA)`
- Campo `valor_debitado`: `models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'), validators=[MinValueValidator(Decimal('0.00'))])`
- Campo `saldo_anterior_snapshot`: `models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)`
- Campo `saldo_posterior_snapshot`: `models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)`
- Campo `cardapio`: `models.ForeignKey(CardapioRefeicao, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_consumo')`
- Campo `calorias_consumidas`: `models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'), help_text='0.00 se negado ou se não havia cardápio cadastrado.'`
- Campo `cardapio_snapshot`: `models.JSONField(null=True, blank=True, help_text='Snapshot detalhado da refeição consumida SOMENTE quando acesso for liberado.')`
- Método/Propriedade `__str__()`

### `TransacaoFinanceira` (ImmutableLedgerModel)

- Campo `objects`: `_ImmutableLedgerManager()`
- Campo `estudante`: `models.ForeignKey(Estudante, on_delete=models.PROTECT, related_name='transacoes')`
- Campo `tipo`: `models.CharField(max_length=20, choices=TipoTransacao.choices)`
- Campo `valor`: `models.DecimalField(max_digits=10, decimal_places=2)`
- Campo `saldo_anterior`: `models.DecimalField(max_digits=10, decimal_places=2)`
- Campo `saldo_posterior`: `models.DecimalField(max_digits=10, decimal_places=2)`
- Campo `codigo_documento`: `models.CharField(max_length=120, db_index=True, blank=True, help_text='Código do comprovante/documento inserido na recarga.')`
- Campo `operador`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)`
- Campo `log_acesso_origem`: `models.OneToOneField(LogAcessoBandejao, on_delete=models.SET_NULL, null=True, blank=True, related_name='transacao_financeira')`
- Campo `transacao_origem`: `models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='estornos')`
- Campo `motivo`: `models.CharField(max_length=255, blank=True, default='')`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True, db_index=True)`
- Método/Propriedade `__str__()`

### `EstornoAcesso` (ImmutableLedgerModel)

Registro compensatório imutável para desfazer uma liberação acidental na catraca
sem alterar ou excluir o LogAcessoBandejao original.

- Campo `objects`: `_ImmutableLedgerManager()`
- Campo `log_acesso`: `models.OneToOneField(LogAcessoBandejao, on_delete=models.PROTECT, related_name='estorno')`
- Campo `transacao_estorno`: `models.OneToOneField(TransacaoFinanceira, on_delete=models.SET_NULL, null=True, blank=True, related_name='estorno_acesso')`
- Campo `motivo`: `models.CharField(max_length=255)`
- Campo `operador`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='estornos_acesso_realizados')`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Método/Propriedade `__str__()`

### `AlmoxarifadoLocal` (models.Model)

Local físico ou compartimento térmico de armazenamento de insumos (UAN).
Exemplos: Despensa Seca, Câmara Fria de Carnes (-18°C), Câmara de Laticínios.

- Campo `codigo`: `models.SlugField(max_length=30, unique=True, db_index=True)`
- Campo `nome`: `models.CharField(max_length=100)`
- Campo `tipo`: `models.CharField(max_length=30, choices=TipoLocalArmazenamento.choices)`
- Campo `temperatura_monitorada`: `models.BooleanField(default=False)`
- Campo `temperatura_alvo_celsius`: `models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text='Temperatura alvo em °C para câmaras frias.')`
- Campo `capacidade_m3`: `models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))`
- Campo `ativo`: `models.BooleanField(default=True)`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Campo `atualizado_em`: `models.DateTimeField(auto_now=True)`
- Método/Propriedade `__str__()`

### `Fornecedor` (models.Model)

Empresa licitada ou fornecedor credenciado para fornecimento de insumos alimentícios.

- Campo `razao_social`: `models.CharField(max_length=200)`
- Campo `nome_fantasia`: `models.CharField(max_length=150)`
- Campo `cnpj`: `models.CharField(max_length=18, unique=True, db_index=True)`
- Campo `inscricao_estadual`: `models.CharField(max_length=30, blank=True, default='')`
- Campo `numero_contrato_licitacao`: `models.CharField(max_length=60, blank=True, default='')`
- Campo `email_pedidos`: `models.EmailField(blank=True, default='')`
- Campo `telefone_contato`: `models.CharField(max_length=30, blank=True, default='')`
- Campo `lead_time_padrao_dias`: `models.PositiveSmallIntegerField(default=3, help_text='Prazo médio de entrega após confirmação do pedido.')`
- Campo `prazo_pagamento`: `models.CharField(max_length=50, default='30 dias da NF')`
- Campo `ativo`: `models.BooleanField(default=True)`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Campo `atualizado_em`: `models.DateTimeField(auto_now=True)`
- Método/Propriedade `__str__()`

### `LoteInsumo` (models.Model)

Lote físico de insumo recebido no almoxarifado.
Permite rastreabilidade sanitária e despacho por FEFO (First Expire, First Out).

- Campo `insumo`: `models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name='lotes')`
- Campo `numero_lote`: `models.CharField(max_length=60, db_index=True)`
- Campo `fornecedor`: `models.ForeignKey(Fornecedor, on_delete=models.PROTECT, null=True, blank=True, related_name='lotes_fornecidos')`
- Campo `local_armazenamento`: `models.ForeignKey(AlmoxarifadoLocal, on_delete=models.PROTECT, related_name='lotes_alocados')`
- Campo `data_fabricacao`: `models.DateField(null=True, blank=True)`
- Campo `data_validade`: `models.DateField(db_index=True)`
- Campo `quantidade_inicial`: `models.DecimalField(max_digits=12, decimal_places=3)`
- Campo `quantidade_atual`: `models.DecimalField(max_digits=12, decimal_places=3)`
- Campo `custo_unitario_aquisicao`: `models.DecimalField(max_digits=10, decimal_places=4)`
- Campo `status`: `models.CharField(max_length=20, choices=StatusLote.choices, default=StatusLote.ATIVO, db_index=True)`
- Campo `numero_nota_fiscal`: `models.CharField(max_length=60, blank=True, default='')`
- Campo `chave_acesso_nfe`: `models.CharField(max_length=44, blank=True, default='')`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Campo `atualizado_em`: `models.DateTimeField(auto_now=True)`
- Método/Propriedade `__str__()`
- Método/Propriedade `is_vencido()`

### `RequisicaoProducao` (models.Model)

Ordem de requisição de insumos para a Cozinha Central gerada a partir
do CardapioRefeicao e do cálculo de comensais (Forecast P85 / Projeção).

- Campo `codigo`: `models.CharField(max_length=40, unique=True, db_index=True)`
- Campo `cardapio`: `models.ForeignKey(CardapioRefeicao, on_delete=models.PROTECT, related_name='requisicoes_estoque')`
- Campo `data_refeicao`: `models.DateField(db_index=True)`
- Campo `tipo_refeicao`: `models.CharField(max_length=20, choices=TipoRefeicao.choices)`
- Campo `comensais_previstos`: `models.PositiveIntegerField(help_text='Projeção P85 do modelo de Machine Learning.')`
- Campo `comensais_reais_atendidos`: `models.PositiveIntegerField(null=True, blank=True)`
- Campo `status`: `models.CharField(max_length=20, choices=StatusRequisicaoProducao.choices, default=StatusRequisicaoProducao.RASCUNHO, db_index=True)`
- Campo `nutricionista_responsavel`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='requisicoes_solicitadas')`
- Campo `almoxarife_atendente`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='requisicoes_atendidas')`
- Campo `observacoes`: `models.TextField(blank=True, default='')`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Campo `finalizado_em`: `models.DateTimeField(null=True, blank=True)`
- Método/Propriedade `__str__()`

### `ItemRequisicaoProducao` (models.Model)

Item constituinte de uma Requisição de Produção com quantidades teóricas calculadas via FTP.

- Campo `requisicao`: `models.ForeignKey(RequisicaoProducao, on_delete=models.CASCADE, related_name='itens')`
- Campo `insumo`: `models.ForeignKey(Insumo, on_delete=models.PROTECT)`
- Campo `lote_atendido`: `models.ForeignKey(LoteInsumo, on_delete=models.PROTECT, null=True, blank=True)`
- Campo `quantidade_teorica_calculada`: `models.DecimalField(max_digits=12, decimal_places=3, help_text='Calculada por: Comensais x Peso Bruto por Porção (PBP).')`
- Campo `quantidade_efetivamente_entregue`: `models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)`
- Método/Propriedade `__str__()`

### `MovimentacaoEstoque` (ImmutableLedgerModel)

Ledger Contábil e Histórico Imutável de Movimentações de Estoque (Stock Ledger).
Toda entrada, saída, avaria, descarte ou ajuste gera uma linha auditada aqui.

- Campo `objects`: `_ImmutableLedgerManager()`
- Campo `data_hora`: `models.DateTimeField(default=timezone.now, db_index=True)`
- Campo `insumo`: `models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name='movimentacoes')`
- Campo `lote`: `models.ForeignKey(LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True, related_name='movimentacoes')`
- Campo `local_origem`: `models.ForeignKey(AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name='saidas')`
- Campo `local_destino`: `models.ForeignKey(AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name='entradas')`
- Campo `tipo`: `models.CharField(max_length=35, choices=TipoMovimentacaoEstoque.choices, db_index=True)`
- Campo `quantidade`: `models.DecimalField(max_digits=12, decimal_places=3, help_text='Quantidade absoluta positiva.')`
- Campo `saldo_anterior`: `models.DecimalField(max_digits=12, decimal_places=3)`
- Campo `saldo_posterior`: `models.DecimalField(max_digits=12, decimal_places=3)`
- Campo `custo_unitario_momento`: `models.DecimalField(max_digits=10, decimal_places=4)`
- Campo `valor_total_movimento`: `models.DecimalField(max_digits=12, decimal_places=2)`
- Campo `documento_fiscal`: `models.CharField(max_length=100, blank=True, default='')`
- Campo `requisicao_origem`: `models.ForeignKey(RequisicaoProducao, on_delete=models.SET_NULL, null=True, blank=True, related_name='movimentacoes')`
- Campo `operador`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)`
- Campo `observacao_motivo`: `models.TextField(blank=True, default='')`
- Campo `criado_em`: `models.DateTimeField(auto_now_add=True)`
- Método/Propriedade `__str__()`
- Método/Propriedade `tipo_movimentacao()`
- Método/Propriedade `numero_documento()`
- Método/Propriedade `custo_unitario_aplicado()`
- Método/Propriedade `saldo_lote_apos()`
- Método/Propriedade `is_entrada()`
- Método/Propriedade `is_saida()`
- Método/Propriedade `sinal_contabil()`
- Método/Propriedade `classe_cor_texto()`

### `InventarioEstoque` (models.Model)

Processo de Balanço / Auditoria de Estoque Físico com contagem cega e conciliação.

- Campo `codigo`: `models.CharField(max_length=40, unique=True, db_index=True)`
- Campo `local`: `models.ForeignKey(AlmoxarifadoLocal, on_delete=models.PROTECT, related_name='inventarios')`
- Campo `data_abertura`: `models.DateTimeField(default=timezone.now)`
- Campo `data_conclusao`: `models.DateTimeField(null=True, blank=True)`
- Campo `status`: `models.CharField(max_length=20, choices=StatusInventario.choices, default=StatusInventario.ABERTO, db_index=True)`
- Campo `modo_cego`: `models.BooleanField(default=True)`
- Campo `responsavel_abertura`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='inventarios_iniciados')`
- Campo `responsavel_aprovacao`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='inventarios_aprovados')`
- Campo `valor_total_divergencia`: `models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))`
- Campo `observacoes`: `models.TextField(blank=True, default='')`
- Método/Propriedade `__str__()`
- Método/Propriedade `itens()`

### `ItemInventario` (models.Model)

Contagem individual de item dentro de um inventário de estoque.

- Campo `inventario`: `models.ForeignKey(InventarioEstoque, on_delete=models.CASCADE, related_name='itens_contados')`
- Campo `insumo`: `models.ForeignKey(Insumo, on_delete=models.PROTECT)`
- Campo `lote`: `models.ForeignKey(LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True)`
- Campo `saldo_sistema_congelado`: `models.DecimalField(max_digits=12, decimal_places=3)`
- Campo `saldo_fisico_contado`: `models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True, validators=[MinValueValidator(Decimal('0.000'))])`
- Campo `diferenca`: `models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)`
- Campo `custo_unitario_momento`: `models.DecimalField(max_digits=10, decimal_places=4)`
- Método/Propriedade `__str__()`
- Método/Propriedade `quantidade_sistema()`
- Método/Propriedade `quantidade_sistema(val)`
- Método/Propriedade `quantidade_contada()`
- Método/Propriedade `quantidade_contada(val)`
- Método/Propriedade `divergencia_quantidade()`
- Método/Propriedade `valor_divergencia()`
- Método/Propriedade `calcular_divergencia()`

### `AuditEvent` (ImmutableLedgerModel)

Trilha de Auditoria Administrativa Imutável (UPG-13).

- Campo `operador`: `models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='audit_events')`
- Campo `acao`: `models.CharField(max_length=80, db_index=True)`
- Campo `alvo_modelo`: `models.CharField(max_length=80, blank=True, default='')`
- Campo `alvo_id`: `models.CharField(max_length=64, blank=True, default='')`
- Campo `detalhes`: `models.JSONField(default=dict, blank=True)`
- Campo `ip_origem`: `models.GenericIPAddressField(null=True, blank=True)`
- Campo `criado_em`: `models.DateTimeField(default=timezone.now, db_index=True)`
- Método/Propriedade `__str__()`

## 2. CAMADA DE SERVIÇOS (`core/services/`)

### `analytics_service.py`

#### Classe `AnalyticsService`
- `obter_metricas_tempo_real(data_alvo)`
  - Calcula os indicadores em tempo real para o Dashboard Administrativo (Módulo 3.1).
- `_obter_curva_horaria(logs_hoje)`
- `_obter_tendencia_7_dias(hoje)`
- `obter_dossie_aluno(estudante_id)`
  - Gera métricas analíticas e histórico detalhado aluno a aluno (Módulo 3.3).
- `gerar_csv_super_log(queryset)`
  - Gera o dataset do Log de Auditoria em streaming CSV (chunk por chunk) sem estourar memória.

### `audit_service.py`

#### Classe `AuditService`
- `registrar(operador, acao, alvo_modelo, alvo_id, detalhes, ip_origem)`

### `consumo_analytics_service.py`

#### Classe `ConsumoAnalyticsService`
- `gerar_hash_cardapio(cardapio)`
  - Gera um hash SHA-256 canônico e determinístico da composição do cardápio.
- `consolidar_turno(data_refeicao, tipo_refeicao, desperdicio_kg)`
  - Consolida o consumo de um turno específico na tabela analítica MetricaConsumoRefeicao.
- `backfill_logs_existentes()`
  - Executa a consolidação retroativa para todos os dias e turnos com logs em LogAcessoBandejao.
- `gerar_dataset_historico_completo(data_inicio, data_fim)`
  - Gera e consolida dados analíticos realistas no Data Mart para todo o período histórico

### `credit_service.py`

#### Classe `CreditService`
- `sanitizar_imagem_bytes(dados_binarios, max_bytes)`
  - Valida formato (JPEG/PNG/WEBP), dimensões máximas (anti-decompression bomb) e
- `processar_foto_base64(foto_base64, matricula)`
  - Converte uma string Base64 originada de HTML5 Canvas/Webcam
- `gerar_qrcode_cartao_base64(matricula)`
  - Gera o QR Code contendo a string exata da matrícula (sem alterar zeros à esquerda)
- `adicionar_saldo(matricula, valor, codigo_documento, operador)`
  - Adiciona saldo ao cartão do estudante a partir da sua matrícula.
- `estornar_transacao(transacao_id, operador, motivo)`
  - Estorna uma transação financeira (RECARGA ou DEBITO_REFEICAO) de forma 100% append-only,
- `ajustar_saldo(matricula, valor, operacao, codigo_documento, motivo, operador)`
  - Realiza ajuste manual auditado (CREDITO ou DEBITO) usando TipoTransacao.AJUSTE_ESTORNO.

### `demand_forecasting_service.py`

#### Classe `DemandForecastingService`
- `extrair_features_turno(data_refeicao, tipo_refeicao, categoria_proteina)`
  - Extrai o vetor completo de features temporais, acadêmicas e de lag histórico
- `carregar_modelo()`
  - Carrega os boosters LightGBM P50 e P85 a partir de formato texto nativo (sem pickle/joblib),
- `prever_demanda(data_refeicao, tipo_refeicao, categoria_proteina, cardapio)`
  - Executa a predição da quantidade de comensais para o turno informado.
- `obter_status_modelo()`

### `gate_service.py`

#### Classe `GateAccessService`
- `obter_preco_refeicao(tipo_refeicao)`
- `processar_leitura_catraca(matricula_raw, ponto_identificador, operador, data_hora_customizada, autorizado_operador, respeitar_debounce)`
  - Processa deterministicamente a leitura de QR Code em um ponto de entrada.
- `_registrar_resultado(ponto, operador, agora, hoje, matricula_lida, estudante, tipo_refeicao, liberado, codigo, mensagem, numero_entrada_turno, foi_troca, tipo_troca, valor_debitado, saldo_antes, saldo_depois, cardapio, requer_confirmacao_operador, mensagem_visor)`
  - Grava o log imutável e transação financeira (se houver débito),
- `estornar_acesso(log_id, operador, motivo, janela_minutos)`
  - Desfaz uma liberação acidental na catraca de forma 100% append-only:

### `instagram_menu_service.py`

#### Classe `InstagramMenuService`
- `_obter_fonte(nomes_arquivo, tamanho)`
- `_wrap_texto(texto, fonte, max_w, draw)`
- `_extrair_dados_refeicao(cardapio)`
- `gerar_imagem_cardapio_dia(data_refeicao)`
  - Gera a imagem de 1080x1350 com Almoço e Jantar do dia especificado.
- `gerar_bytes_imagem(data_refeicao)`
- `gerar_zip_semana(data_inicio)`
  - Gera um arquivo .zip contendo as 7 imagens do feed (Segunda a Domingo).
- `gerar_cardapios_semana_falsos(data_inicio)`
  - Gera e popula o banco de dados com cardápios ricos e realistas para os 7 dias

### `kitchen_requisition_service.py`

#### Classe `KitchenRequisitionService`
- `gerar_requisicao_de_cardapio(cardapio_id, nutricionista, comensais_previstos, split_proteina_animal, observacoes)`
  - Gera uma Requisição de Produção formal a partir de um CardapioRefeicao planejado.
- `consultar_disponibilidade_requisicao(requisicao_id)`
  - Confronta as quantidades teóricas requisitadas com os saldos dos lotes ativos não-vencidos.
- `dispensar_requisicao_producao(requisicao_id, almoxarife, conferir_saldo_antes)`
  - Realiza o atendimento e liberação física dos insumos da requisição para a cozinha.
- `cancelar_requisicao_producao(requisicao_id, operador, motivo)`

### `menu_optimization_service.py`

#### Classe `MenuOptimizationSolver`
- `__init__(data_inicio, data_fim, dias, turnos, apenas_dias_uteis, kcal_min, kcal_max, custo_max_per_capita, cooldown_proteina_dias, evitar_cocao_consecutiva, peso_aceitabilidade, peso_custo, peso_variedade)`
- `_gerar_slots()`
- `_carregar_componentes_e_metricas()`
  - Carrega componentes culinários ativos, calcula custos per capita da FTP e
- `_obter_proteinas_em_cooldown_recente(componentes)`
  - Inspeciona os cardápios registrados recentemente no banco de dados
- `otimizar()`
  - Executa a formulação MILP e resolve o problema matemático com SciPy HiGHS.
- `salvar_grade_aprovada(slots_aprovados, sobrescrever_existentes)`
  - Persiste no banco de dados a grade de cardápios revisada e aprovada pelo nutricionista.

### `menu_service.py`

#### Classe `MenuService`
- `calcular_calorias(proteina_kcal, vegano_kcal, guarnicao_kcal, acompanhamentos_kcal_list, saladas_kcal_list, bebida_kcal, fruta_kcal, proteina_secundaria_kcal, bebidas_kcal_list, sobremesas_kcal_list)`
  - Calcula o valor calórico da refeição com a média entre proteínas disponíveis (principal + secundária opcional + opção vegana).
- `salvar_ou_atualizar_cardapio(data_refeicao, tipo_refeicao, proteina_principal, opcao_vegana, guarnicao, acompanhamentos, saladas, proteina_secundaria, bebida, fruta, bebidas, sobremesas, cardapio_id)`
  - Cria ou atualiza o cardápio da refeição com suporte a autocomplete inteligente e múltiplos itens.
- `duplicar_semana(segunda_origem, segunda_destino, turnos, sobrescrever)`

### `procurement_service.py`

#### Classe `ProcurementService`
- `calcular_ordem_compras(data_inicio, data_fim, margem_seguranca, split_proteina_animal, usar_p85, conferencia_estoque)`
  - Calcula a explosão de Ficha Técnica (BOM) para todas as refeições no período informado.
- `atualizar_estoque_fisico(insumo_id, novo_estoque, operador)`
  - Atualiza o estoque atual de um insumo após conferência física.
- `gerar_planilha_excel(dados_compras)`
  - Gera uma planilha Excel (.xlsx) altamente profissional, formatada para envio
- `gerar_documento_pdf(dados_compras)`
  - Gera um documento PDF oficial em formato paisagem (Landscape A4)

### `report_pdf_service.py`

#### Classe `ReportPDFService`
- `gerar_dossie_aluno_pdf(dossie)`

### `stock_engine_service.py`

#### Classe `EstoqueException`
#### Classe `EstoqueInsuficienteError`
#### Classe `LoteInvalidoError`
#### Classe `RequisicaoJaDispensadaError`
#### Classe `InventarioBloqueadoError`
#### Classe `StockEngineService`
- `registrar_entrada_nf(fornecedor_id, numero_nota_fiscal, chave_acesso_nfe, data_emissao, itens, operador, observacoes)`
  - Registra a entrada de mercadorias no almoxarifado a partir de uma Nota Fiscal (NF-e).
- `debitar_insumo_fefo(insumo_id, quantidade_necessaria, operador, requisicao, motivo, tipo_movimentacao, quantidade)`
  - Executa a baixa automatizada de um insumo aplicando a regra sanitária FEFO (First Expire, First Out).
- `registrar_perda_avaria(insumo_id, quantidade, operador, lote_id, motivo, tipo_movimentacao)`
  - Registra descarte, avaria ou quebra de embalagem de um insumo,
- `transferir_lote_local(lote_id, novo_local_id, operador, motivo)`
  - Transfere a localização física de um lote entre almoxarifados/câmaras frias.
- `obter_resumo_kpis_almoxarifado()`
  - Retorna as métricas executivas consolidadas do estoque para exibição nos dashboards.
- `cancelar_inventario(inventario_id, operador, motivo)`

### `student_batch_service.py`

#### Classe `StudentBatchService`
- `_ler_linhas_csv(conteudo)`
- `_ler_linhas_xlsx(arquivo_upload)`
- `validar_planilha(arquivo_upload, max_bytes)`
- `aplicar_importacao(linhas_validas, operador)`
- `atualizar_elegibilidade_lote(estudante_ids, novo_status, motivo, operador)`

## 3. VIEWS E CONTROLLERS (`core/views/`)

### `core/views/admin_views.py`

- Classe `AdminDashboardLiveView(PermissaoAdminMixin, TemplateView)`
  - `get_context_data()`
- Classe `AlterarStatusTurnoAPIView(PermissaoAdminMixin, View)`
  - `post(request)`
- Classe `LiveMetricsAPIView(PermissaoAdminMixin, View)`
  - `get(request)`
- Classe `CardapioListCreateView(PermissaoCardapiosMixin, View)`
  - `get(request)`
- Classe `CardapioDuplicarSemanaView(PermissaoCardapiosMixin, View)`
  - `post(request)`
- Classe `CardapioDeleteView(PermissaoCardapiosMixin, View)`
  - `post(request, pk)`
- Classe `CardapioCadastrarView(PermissaoCardapiosMixin, View)`
  - `get(request, pk)`
  - `post(request, pk)`
- Classe `ComponenteBuscaAPIView(PermissaoCardapiosMixin, View)`
  - `get(request)`
- Classe `ComponenteRapidoAPIView(PermissaoCardapiosMixin, View)`
  - `post(request)`
- Classe `RefeicaoPreProgramadaListAPIView(PermissaoCardapiosMixin, View)`
  - `get(request)`
- Classe `RefeicaoPreProgramadaSalvarAPIView(PermissaoCardapiosMixin, View)`
  - `post(request)`
- Classe `RefeicaoPreProgramadaExcluirAPIView(PermissaoCardapiosMixin, View)`
  - `post(request, pk)`
- Classe `ComponenteCreateView(PermissaoCardapiosMixin, CreateView)`
  - `get_context_data()`
  - `form_valid(form)`
  - `form_invalid(form)`
- Classe `ComponenteListView(PermissaoCardapiosMixin, ListView)`
  - `get_queryset()`
  - `get_context_data()`
- Classe `ComponenteUpdateView(PermissaoCardapiosMixin, UpdateView)`
  - `get_context_data()`
  - `form_valid(form)`
- Classe `ComponenteToggleAtivoView(PermissaoCardapiosMixin, View)`
  - `post(request, pk)`
- Classe `CalendarioAcademicoView(PermissaoAdminMixin, View)`
  - `get(request)`
  - `post(request)`
- Classe `CalendarioAplicarPeriodoView(PermissaoAdminMixin, View)`
  - `post(request)`
- Classe `AnaliseAlunosListView(PermissaoAdminMixin, ListView)`
  - `get_queryset()`
  - `get_context_data()`
- Classe `EstudanteAcaoLoteView(PermissaoAdminMixin, View)`
  - `post(request)`
- Classe `DossieAlunoDetailView(PermissaoAdminMixin, DetailView)`
  - `get_context_data()`
- Classe `SuperLogAuditoriaView(PermissaoAdminMixin, ListView)`
  - `get_queryset()`
  - `get_context_data()`
- Classe `ExportarSuperLogCSVView(PermissaoAdminMixin, View)`
  - `get(request)`
- Classe `FuncionarioListView(PermissaoAdminMixin, ListView)`
  - `get_queryset()`
- Classe `FuncionarioCreateView(PermissaoAdminMixin, CreateView)`
  - `form_valid(form)`
- Classe `FuncionarioUpdateView(PermissaoAdminMixin, UpdateView)`
  - `dispatch(request)`
  - `get_form_kwargs()`
  - `form_valid(form)`
- Classe `PontoDeEntradaAdminListView(PermissaoAdminMixin, ListView)`
  - `get_queryset()`
- Classe `PontoDeEntradaCreateView(PermissaoAdminMixin, CreateView)`
  - `form_valid(form)`
- Classe `PontoDeEntradaUpdateView(PermissaoAdminMixin, UpdateView)`
  - `form_valid(form)`
- Classe `PontoDeEntradaToggleStatusView(PermissaoAdminMixin, View)`
  - `post(request, pk)`
- Classe `InstagramCardapioGeneratorView(PermissaoCardapiosMixin, TemplateView)`
  - `get_context_data()`
- Classe `InstagramCardapioImagemStreamView(PermissaoCardapiosMixin, View)`
  - `get(request)`
- Classe `InstagramCardapioZipStreamView(PermissaoCardapiosMixin, View)`
  - `get(request)`
- Classe `InstagramCardapioSeedSemanaAPIView(PermissaoCardapiosMixin, View)`
  - `post(request)`
- Classe `MenuOptimizationView(PermissaoCardapiosMixin, TemplateView)`
  - `get_context_data()`
- Classe `MenuOptimizationGenerateAPIView(PermissaoCardapiosMixin, View)`
  - `post(request)`
- Classe `MenuOptimizationApproveAPIView(PermissaoCardapiosMixin, View)`
  - `post(request)`
- Classe `ProcurementDashboardView(PermissaoEstoqueMixin, TemplateView)`
  - `get_context_data()`
- Classe `ProcurementCalculateAPIView(PermissaoEstoqueMixin, View)`
  - `post(request)`
- Classe `ProcurementUpdateStockAPIView(PermissaoEstoqueMixin, View)`
  - `post(request)`
- Classe `ProcurementExportExcelView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `ProcurementExportPDFView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `IASaudeDashboardView(PermissaoAdminMixin, View)`
  - `get(request)`
  - `post(request)`
- Classe `DossieAlunoPDFView(PermissaoAdminMixin, View)`
  - `get(request, pk)`

### `core/views/auth_views.py`

- Classe `BandexLoginView(auth_views.LoginView)`
  - `post(request)`

### `core/views/central_views.py`

- Classe `CentralCreditosHubView(PermissaoCentralMixin, ListView)`
  - `get_queryset()`
  - `get_context_data()`
- Classe `_EstudanteFotoMixin()`
  - `_salvar_estudante_com_foto(form)`
- Classe `EstudanteCreateView(PermissaoCentralMixin, _EstudanteFotoMixin, CreateView)`
  - `form_valid(form)`
- Classe `EstudanteUpdateView(PermissaoCentralMixin, _EstudanteFotoMixin, UpdateView)`
  - `form_valid(form)`
- Classe `CartaoQRCodeView(PermissaoCentralMixin, DetailView)`
  - `get_context_data()`
- Classe `AdicionarSaldoAPIView(PermissaoCentralMixin, View)`
  - `post(request)`
- Classe `ConsultarEstudanteAPIView(PermissaoCentralMixin, View)`
  - `get(request, matricula)`
- Classe `BuscarEstudantesAPIView(PermissaoCentralMixin, View)`
  - `get(request)`
- Classe `ExtratoEstudanteAPIView(PermissaoCentralMixin, View)`
  - `get(request, pk)`
- Classe `EstornarTransacaoAPIView(PermissaoAdminMixin, View)`
  - `post(request)`
- Classe `FechamentoCaixaView(PermissaoCentralMixin, View)`
  - `get(request)`
- Classe `FechamentoCaixaCSVView(PermissaoCentralMixin, View)`
  - `get(request)`
- Classe `EstudanteImportarView(PermissaoCentralMixin, View)`
  - `get(request)`
  - `post(request)`
- Classe `EstudanteModeloCSVView(PermissaoCentralMixin, View)`
  - `get(request)`
- Classe `EstudanteExportarCSVView(PermissaoCentralMixin, View)`
  - `get(request)`

### `core/views/estoque_views.py`

- Classe `EstoqueHubDashboardView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `EntradaNotaFiscalView(PermissaoEstoqueMixin, View)`
  - `get(request)`
  - `post(request)`
- Classe `RegistroAvariaView(PermissaoEstoqueMixin, View)`
  - `get(request)`
  - `post(request)`
- Classe `RequisicoesProducaoListView(PermissaoEstoqueMixin, View)`
  - `get(request)`
  - `post(request)`
- Classe `RequisicaoProducaoDetailView(PermissaoEstoqueMixin, View)`
  - `get(request, pk)`
  - `post(request, pk)`
- Classe `InsumoLotesDetailView(PermissaoEstoqueMixin, View)`
  - `get(request, pk)`
- Classe `InventarioEstoqueListView(PermissaoEstoqueMixin, View)`
  - `get(request)`
  - `post(request)`
- Classe `InventarioContagemView(PermissaoEstoqueMixin, View)`
  - `get(request, pk)`
  - `post(request, pk)`
- Classe `InsumoCatalogoListView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `LoteGlobalListView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `LoteTransferirView(PermissaoEstoqueMixin, View)`
  - `post(request, pk)`
- Classe `LoteQuarentenaView(PermissaoEstoqueMixin, View)`
  - `post(request, pk)`
- Classe `MovimentacoesGlobalListView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `EstoqueInsumosBuscaAPIView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `EstoqueLotesBuscaAPIView(PermissaoEstoqueMixin, View)`
  - `get(request)`
- Classe `RequisicaoRomaneioPrintView(PermissaoEstoqueMixin, View)`
  - `get(request, pk)`

### `core/views/gate_views.py`

- Classe `SelecionarPontoEntradaView(PermissaoCatracaMixin, ListView)`
  - `get_queryset()`
- Classe `OperadorCatracaView(PermissaoCatracaMixin, TemplateView)`
  - `get_context_data()`
- Classe `MonitorEstudanteView(TemplateView)`
  - `get_context_data()`
- Classe `ValidarEntradaAPIView(PermissaoCatracaMixin, View)`
  - `post(request)`
- Classe `EstadoPontoAPIView(View)`
  - `get(request, codigo_ponto)`
- Classe `HistoricoPontoAPIView(PermissaoCatracaMixin, View)`
  - `get(request, codigo_ponto)`
- Classe `EstornarAcessoAPIView(PermissaoCatracaMixin, View)`
  - `post(request, log_id)`

### `core/views/portal_views.py`

- Classe `HomePortalView(LoginRequiredMixin, TemplateView)`
  - `get_context_data()`

### `core/views/public_views.py`

- Classe `CardapioPublicoSemanaView(TemplateView)`
  - `get_context_data()`
- Classe `CardapioPublicoAPIView(View)`
  - `get(request)`

## 4. FORMULÁRIOS (`core/forms.py`)

- `FuncionarioCreateForm(forms.ModelForm)`
- `FuncionarioUpdateForm(forms.ModelForm)`
- `PontoDeEntradaForm(forms.ModelForm)`
- `EstudanteForm(forms.ModelForm)`
- `ComponenteCardapioForm(forms.ModelForm)`
- `ComponenteIngredienteForm(forms.ModelForm)`

## 5. ROTAS E ENDPOINTS (`core/urls.py`)

- `path("login/", BandexLoginView.as_view(), name="login"),`
- `path("logout/", auth_views.LogoutView.as_view(next_page="core:login"), name="logout"),`
- `path("", views.HomePortalView.as_view(), name="portal"),`
- `path("cardapio/", views.CardapioPublicoSemanaView.as_view(), name="cardapio_publico"),`
- `path("api/v1/publico/cardapio-semana/", views.CardapioPublicoAPIView.as_view(), name="api_cardapio_publico"),`
- `path("portaria/", views.SelecionarPontoEntradaView.as_view(), name="portaria_seletor"),`
- `path("portaria/operador/<slug:codigo_ponto>/", views.OperadorCatracaView.as_view(), name="portaria_operador"),`
- `path("portaria/visor/<slug:codigo_ponto>/", views.MonitorEstudanteView.as_view(), name="portaria_visor"),`
- `path("api/v1/portaria/validar/", views.ValidarEntradaAPIView.as_view(), name="api_validar_entrada"),`
- `path("api/v1/portaria/estado/<slug:codigo_ponto>/", views.EstadoPontoAPIView.as_view(), name="api_estado_ponto"),`
- `path("api/v1/portaria/historico/<slug:codigo_ponto>/", views.HistoricoPontoAPIView.as_view(), name="api_historico_ponto"),`
- `path("api/v1/portaria/estornar/<int:log_id>/", views.EstornarAcessoAPIView.as_view(), name="api_estornar_acesso"),`
- `path("central/", views.CentralCreditosHubView.as_view(), name="central_hub"),`
- `path("central/estudante/novo/", views.EstudanteCreateView.as_view(), name="estudante_create"),`
- `path("central/estudante/<int:pk>/editar/", views.EstudanteUpdateView.as_view(), name="estudante_update"),`
- `path("central/estudante/<int:pk>/cartao-qr/", views.CartaoQRCodeView.as_view(), name="cartao_qr"),`
- `path("api/v1/central/recarga/", views.AdicionarSaldoAPIView.as_view(), name="api_recarga_saldo"),`
- `path("api/v1/central/busca/", views.BuscarEstudantesAPIView.as_view(), name="api_buscar_estudantes"),`
- `path("api/v1/central/consulta/<str:matricula>/", views.ConsultarEstudanteAPIView.as_view(), name="api_consultar_estudante"),`
- `path("api/v1/central/estudante/<int:pk>/extrato/", views.ExtratoEstudanteAPIView.as_view(), name="api_extrato_estudante"),`
- `path("api/v1/central/estorno/", views.EstornarTransacaoAPIView.as_view(), name="api_estornar_transacao"),`
- `path("central/fechamento/", views.FechamentoCaixaView.as_view(), name="central_fechamento"),`
- `path("central/fechamento/exportar-csv/", views.FechamentoCaixaCSVView.as_view(), name="central_fechamento_csv"),`
- `path("central/estudantes/importar/", views.EstudanteImportarView.as_view(), name="central_estudantes_importar"),`
- `path("central/estudantes/modelo-csv/", views.EstudanteModeloCSVView.as_view(), name="central_estudantes_modelo_csv"),`
- `path("central/estudantes/exportar-csv/", views.EstudanteExportarCSVView.as_view(), name="central_estudantes_exportar_csv"),`
- `path("cardapios/", views.CardapioListCreateView.as_view(), name="cardapios_hub"),`
- `path("cardapios/novo/", views.CardapioCadastrarView.as_view(), name="cardapio_novo"),`
- `path("cardapios/<int:pk>/editar/", views.CardapioCadastrarView.as_view(), name="cardapio_editar"),`
- `path("cardapios/<int:pk>/excluir/", views.CardapioDeleteView.as_view(), name="cardapio_excluir"),`
- `path("cardapios/duplicar-semana/", views.CardapioDuplicarSemanaView.as_view(), name="cardapio_duplicar_semana"),`
- `path("cardapios/otimizador-ia/", views.MenuOptimizationView.as_view(), name="cardapios_ia"),`
- `path("cardapios/instagram/", views.InstagramCardapioGeneratorView.as_view(), name="instagram_generator"),`
- `path("cardapios/instagram/imagem/", views.InstagramCardapioImagemStreamView.as_view(), name="instagram_imagem"),`
- `path("cardapios/instagram/zip/", views.InstagramCardapioZipStreamView.as_view(), name="instagram_zip"),`
- `path("cardapios/componentes/", views.ComponenteListView.as_view(), name="componentes_list"),`
- `path("cardapios/componentes/novo/", views.ComponenteCreateView.as_view(), name="componente_create"),`
- `path("cardapios/componentes/<int:pk>/editar/", views.ComponenteUpdateView.as_view(), name="componente_update"),`
- `path("cardapios/componentes/<int:pk>/toggle/", views.ComponenteToggleAtivoView.as_view(), name="componente_toggle"),`
- `path("estoque/", views.EstoqueHubDashboardView.as_view(), name="estoque_hub"),`
- `path("estoque/entradas/nova/", views.EntradaNotaFiscalView.as_view(), name="estoque_entrada_nf"),`
- `path("estoque/avarias/nova/", views.RegistroAvariaView.as_view(), name="estoque_avaria_nova"),`
- `path("estoque/requisicoes/", views.RequisicoesProducaoListView.as_view(), name="estoque_requisicoes"),`
- `path("estoque/requisicoes/<int:pk>/", views.RequisicaoProducaoDetailView.as_view(), name="estoque_requisicao_detail"),`
- `path("estoque/insumos/", views.InsumoCatalogoListView.as_view(), name="estoque_insumos_list"),`
- `path("estoque/lotes/", views.LoteGlobalListView.as_view(), name="estoque_lotes_list"),`
- `path("estoque/lotes/<int:pk>/transferir/", views.LoteTransferirView.as_view(), name="estoque_lote_transferir"),`
- `path("estoque/lotes/<int:pk>/quarentena/", views.LoteQuarentenaView.as_view(), name="estoque_lote_quarentena"),`
- `path("estoque/movimentacoes/", views.MovimentacoesGlobalListView.as_view(), name="estoque_movimentacoes"),`
- `path("estoque/requisicoes/<int:pk>/romaneio/", views.RequisicaoRomaneioPrintView.as_view(), name="estoque_requisicao_romaneio"),`
- `path("api/v1/estoque/insumos/busca/", views.EstoqueInsumosBuscaAPIView.as_view(), name="api_estoque_insumos_busca"),`
- `path("api/v1/estoque/lotes/busca/", views.EstoqueLotesBuscaAPIView.as_view(), name="api_estoque_lotes_busca"),`
- `path("estoque/insumos/<int:pk>/lotes/", views.InsumoLotesDetailView.as_view(), name="estoque_insumo_lotes"),`
- `path("estoque/inventario/", views.InventarioEstoqueListView.as_view(), name="estoque_inventario"),`
- `path("estoque/inventario/<int:pk>/", views.InventarioContagemView.as_view(), name="estoque_inventario_contagem"),`
- `path("administracao/", views.AdminDashboardLiveView.as_view(), name="admin_dashboard"),`
- `path("administracao/alunos/", views.AnaliseAlunosListView.as_view(), name="admin_alunos"),`
- `path("administracao/alunos/acao-lote/", views.EstudanteAcaoLoteView.as_view(), name="admin_alunos_acao_lote"),`
- `path("administracao/alunos/<int:pk>/", views.DossieAlunoDetailView.as_view(), name="dossie_aluno"),`
- `path("administracao/super-log/", views.SuperLogAuditoriaView.as_view(), name="admin_super_log"),`
- `path("administracao/super-log/exportar-csv/", views.ExportarSuperLogCSVView.as_view(), name="exportar_super_log_csv"),`
- `path("administracao/compras/", views.ProcurementDashboardView.as_view(), name="admin_compras"),`
- `path("administracao/compras/exportar-excel/", views.ProcurementExportExcelView.as_view(), name="admin_compras_exportar_excel"),`
- `path("administracao/compras/exportar-pdf/", views.ProcurementExportPDFView.as_view(), name="admin_compras_exportar_pdf"),`
- `path("administracao/cardapios/", views.CardapioListCreateView.as_view(), name="admin_cardapios"),`
- `path("administracao/cardapios/novo/", views.CardapioCadastrarView.as_view(), name="admin_cardapio_novo"),`
- `path("administracao/cardapios/<int:pk>/editar/", views.CardapioCadastrarView.as_view(), name="admin_cardapio_editar"),`
- `path("administracao/cardapios/otimizador-ia/", views.MenuOptimizationView.as_view(), name="admin_cardapios_ia"),`
- `path("administracao/cardapios/instagram/", views.InstagramCardapioGeneratorView.as_view(), name="admin_instagram_generator"),`
- `path("administracao/cardapios/instagram/imagem/", views.InstagramCardapioImagemStreamView.as_view(), name="admin_instagram_imagem"),`
- `path("administracao/cardapios/instagram/zip/", views.InstagramCardapioZipStreamView.as_view(), name="admin_instagram_zip"),`
- `path("administracao/componentes/novo/", views.ComponenteCreateView.as_view(), name="admin_componente_create"),`
- `path("api/v1/administracao/turno/", views.AlterarStatusTurnoAPIView.as_view(), name="api_alterar_turno"),`
- `path("api/v1/administracao/live-metrics/", views.LiveMetricsAPIView.as_view(), name="api_live_metrics"),`
- `path("api/v1/administracao/componentes/busca/", views.ComponenteBuscaAPIView.as_view(), name="api_componentes_busca"),`
- `path("api/v1/administracao/componentes/rapido/", views.ComponenteRapidoAPIView.as_view(), name="api_componentes_rapido"),`
- `path("api/v1/administracao/modelos-cardapio/", views.RefeicaoPreProgramadaListAPIView.as_view(), name="api_modelos_list"),`
- `path("api/v1/administracao/modelos-cardapio/novo/", views.RefeicaoPreProgramadaSalvarAPIView.as_view(), name="api_modelo_salvar"),`
- `path("api/v1/administracao/modelos-cardapio/<int:pk>/excluir/", views.RefeicaoPreProgramadaExcluirAPIView.as_view(), name="api_modelo_excluir"),`
- `path("api/v1/administracao/cardapios/instagram/seed-semana/", views.InstagramCardapioSeedSemanaAPIView.as_view(), name="api_instagram_seed_semana"),`
- `path("api/v1/administracao/cardapios/otimizar-ia/", views.MenuOptimizationGenerateAPIView.as_view(), name="api_cardapios_otimizar_ia"),`
- `path("api/v1/administracao/cardapios/aprovar-ia/", views.MenuOptimizationApproveAPIView.as_view(), name="api_cardapios_aprovar_ia"),`
- `path("api/v1/administracao/compras/calcular/", views.ProcurementCalculateAPIView.as_view(), name="api_compras_calcular"),`
- `path("api/v1/administracao/compras/atualizar-estoque/", views.ProcurementUpdateStockAPIView.as_view(), name="api_compras_atualizar_estoque"),`
- `path("administracao/funcionarios/", views.FuncionarioListView.as_view(), name="admin_funcionarios"),`
- `path("administracao/funcionarios/novo/", views.FuncionarioCreateView.as_view(), name="admin_funcionario_create"),`
- `path("administracao/funcionarios/<int:pk>/editar/", views.FuncionarioUpdateView.as_view(), name="admin_funcionario_update"),`
- `path("administracao/pontos/", views.PontoDeEntradaAdminListView.as_view(), name="admin_pontos"),`
- `path("administracao/pontos/novo/", views.PontoDeEntradaCreateView.as_view(), name="admin_ponto_create"),`
- `path("administracao/pontos/<int:pk>/editar/", views.PontoDeEntradaUpdateView.as_view(), name="admin_ponto_update"),`
- `path("administracao/pontos/<int:pk>/toggle/", views.PontoDeEntradaToggleStatusView.as_view(), name="admin_ponto_toggle"),`
- `path("administracao/calendario/", views.CalendarioAcademicoView.as_view(), name="admin_calendario"),`
- `path("administracao/calendario/aplicar-periodo/", views.CalendarioAplicarPeriodoView.as_view(), name="admin_calendario_aplicar"),`
- `path("administracao/ia-saude/", views.IASaudeDashboardView.as_view(), name="admin_ia_saude"),`
- `path("administracao/alunos/<int:pk>/pdf/", views.DossieAlunoPDFView.as_view(), name="admin_aluno_pdf"),`

## 4. COMANDOS DE GERENCIAMENTO (`core/management/commands/`)

- `manage.py bootstrap_admin`
- `manage.py consolidar_data_mart`
- `manage.py gerar_cardapio_instagram`
- `manage.py lotear_database`
- `manage.py popular_fase1_insumos_e_fichas`
- `manage.py processar_lotes_vencidos`
- `manage.py seed_bandex`
- `manage.py seed_estoque_fase1`
- `manage.py treinar_modelo_demanda`

## 5. TEMPLATES HTML (`templates/`)

- `templates/administracao/_admin_nav.html`
- `templates/administracao/analise_alunos.html`
- `templates/administracao/calendario_academico.html`
- `templates/administracao/cardapio_cadastrar.html`
- `templates/administracao/cardapios_list.html`
- `templates/administracao/compras_suprimentos.html`
- `templates/administracao/dashboard_live.html`
- `templates/administracao/dossie_aluno.html`
- `templates/administracao/funcionario_form.html`
- `templates/administracao/funcionarios_list.html`
- `templates/administracao/ia_saude.html`
- `templates/administracao/instagram_generator.html`
- `templates/administracao/otimizador_cardapio_ia.html`
- `templates/administracao/ponto_form.html`
- `templates/administracao/pontos_list.html`
- `templates/administracao/super_log.html`
- `templates/auth/login.html`
- `templates/base.html`
- `templates/cardapios/_cardapios_nav.html`
- `templates/cardapios/componente_form.html`
- `templates/cardapios/componentes_list.html`
- `templates/central/cartao_qr.html`
- `templates/central/fechamento_caixa.html`
- `templates/central/form_estudante.html`
- `templates/central/importar_estudantes.html`
- `templates/central/index.html`
- `templates/estoque/_estoque_nav.html`
- `templates/estoque/avaria_form.html`
- `templates/estoque/dashboard.html`
- `templates/estoque/entrada_nf.html`
- `templates/estoque/insumo_lotes.html`
- `templates/estoque/insumos_list.html`
- `templates/estoque/inventario_contagem.html`
- `templates/estoque/inventario_list.html`
- `templates/estoque/lotes_list.html`
- `templates/estoque/movimentacoes_list.html`
- `templates/estoque/requisicao_detail.html`
- `templates/estoque/requisicao_romaneio_print.html`
- `templates/estoque/requisicoes_list.html`
- `templates/partials/_pagination.html`
- `templates/partials/_ui_feedback.html`
- `templates/portal.html`
- `templates/portaria/monitor_estudante.html`
- `templates/portaria/operador.html`
- `templates/portaria/seletor_ponto.html`
- `templates/publico/cardapio_semana.html`

## 6. SUÍTES DE TESTES AUTOMATIZADOS (`core/tests/`)

- `core/tests/test_analytics_avancado.py`
- `core/tests/test_audit_event.py`
- `core/tests/test_cardapio_refactor_fase2.py`
- `core/tests/test_cardapios_avancado.py`
- `core/tests/test_credits.py`
- `core/tests/test_deploy_render.py`
- `core/tests/test_estoque_fase1.py`
- `core/tests/test_estoque_fase3.py`
- `core/tests/test_estoque_fase4.py`
- `core/tests/test_estoque_fase5_e2e.py`
- `core/tests/test_fase6_suite.py`
- `core/tests/test_gate_rules.py`
- `core/tests/test_ia_fase1.py`
- `core/tests/test_ia_fase2.py`
- `core/tests/test_ia_fase3.py`
- `core/tests/test_ia_fase4.py`
- `core/tests/test_ia_fase5.py`
- `core/tests/test_instagram_generator.py`
- `core/tests/test_matricula.py`
- `core/tests/test_menu_kcal.py`
- `core/tests/test_public_menu.py`
- `core/tests/test_security_audit.py`
- `core/tests/test_student_batch.py`
- `core/tests/test_ui_standards.py`
- `core/tests/test_views.py`