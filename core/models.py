import uuid
from decimal import Decimal
from typing import Optional
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.constants import (
    CategoriaEstudante,
    StatusElegibilidade,
    TipoRefeicao,
    TipoComponenteCardapio,
    TipoTrocaRefeicao,
    TipoTransacao,
    MotivoDecisaoAcesso,
    CategoriaInsumo,
    UnidadeBaseInsumo,
    TipoLocalArmazenamento,
    StatusLote,
    TipoMovimentacaoEstoque,
    StatusRequisicaoProducao,
    StatusInventario,
)
from core.validators import validar_matricula_estrita


def estudante_foto_upload_to(instance, filename):
    return f"estudantes/fotos/{uuid.uuid4().hex}.jpg"


class _ImmutableLedgerQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Registros de auditoria/ledger são imutáveis e não podem ser alterados.")

    def delete(self):
        raise ValidationError("Registros de auditoria/ledger são imutáveis e não podem ser removidos.")


class _ImmutableLedgerManager(models.Manager.from_queryset(_ImmutableLedgerQuerySet)):
    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Registros de auditoria/ledger são imutáveis e não podem ser atualizados em lote.")


class ImmutableLedgerModel(models.Model):
    objects = _ImmutableLedgerManager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Registros de auditoria/ledger são imutáveis e não podem ser alterados.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Registros de auditoria/ledger são imutáveis e não podem ser removidos.")


class PerfilFuncionario(models.Model):
    """
    Extensão do usuário para controle de permissões por módulo:
    - Entrada no Bandejão (Catracas)
    - Central de Créditos e Manutenção
    - Administração & BI
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="perfil_funcionario",
    )
    nome_completo = models.CharField(max_length=150)
    pode_acessar_catraca = models.BooleanField(
        default=False,
        verbose_name="Acesso à Entrada do Bandejão (Catracas)",
        help_text="Permite ao funcionário operar o terminal de catracas.",
    )
    pode_acessar_central = models.BooleanField(
        default=False,
        verbose_name="Acesso à Central de Créditos",
        help_text="Permite cadastrar estudantes, tirar fotos e adicionar créditos.",
    )
    pode_acessar_admin = models.BooleanField(
        default=False,
        verbose_name="Acesso à Administração & BI",
        help_text="Permite gerenciar turnos, cardápios, funcionários e ver relatórios.",
    )
    pode_acessar_cardapios = models.BooleanField(
        default=False,
        verbose_name="Acesso a Cardápios & Nutrição",
        help_text="Permite planejar cardápios, gerenciar fichas técnicas e otimizador IA.",
    )
    pode_acessar_estoque = models.BooleanField(
        default=False,
        verbose_name="Acesso ao Estoque & Almoxarifado",
        help_text="Permite gerenciar insumos, entradas com NF-e, requisições e inventário.",
    )
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Perfil de Funcionário"
        verbose_name_plural = "Perfis de Funcionários"
        ordering = ["nome_completo"]

    def __str__(self) -> str:
        return f"{self.nome_completo} ({self.user.username})"


class Estudante(models.Model):
    """
    Representa o estudante cadastrado no sistema Bandex.
    A matrícula é rigorosamente tratada como string para garantir que '1' != '00000000001'.
    """
    matricula = models.CharField(
        max_length=11,
        unique=True,
        db_index=True,
        validators=[validar_matricula_estrita],
        help_text="Matrícula com 1 a 11 dígitos numéricos exatos, preservando zeros à esquerda.",
    )
    nome_completo = models.CharField(max_length=200, db_index=True)
    pronome = models.CharField(
        max_length=40,
        default="Ele/Dele",
        blank=True,
        help_text="Ex: Ele/Dele, Ela/Dela, Elu/Delu",
    )
    foto = models.ImageField(
        upload_to=estudante_foto_upload_to,
        null=True,
        blank=True,
        help_text="Foto capturada pela webcam ou enviada na Central de Créditos.",
    )
    categoria = models.CharField(
        max_length=20,
        choices=CategoriaEstudante.choices,
        default=CategoriaEstudante.GERAL,
        db_index=True,
    )
    status_elegibilidade = models.CharField(
        max_length=20,
        choices=StatusElegibilidade.choices,
        default=StatusElegibilidade.ATIVO,
        db_index=True,
        help_text="Determina se o estudante está ativo ou trancado/formado/suspenso.",
    )
    motivo_inelegibilidade = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Detalhamento complementar se status não for ATIVO.",
    )
    saldo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Saldo financeiro disponível no cartão do estudante.",
    )
    permite_dois_almocos_por_janta = models.BooleanField(
        default=False,
        help_text="Autorização para retirar 2 almoços no mesmo dia em troca do jantar.",
    )
    permite_duas_jantas_por_almoco = models.BooleanField(
        default=False,
        help_text="Autorização para retirar 2 jantares no mesmo dia em troca do almoço de amanhã.",
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Estudante"
        verbose_name_plural = "Estudantes"
        ordering = ["nome_completo"]
        constraints = [
            models.CheckConstraint(
                condition=Q(saldo__gte=Decimal("0.00")),
                name="chk_estudante_saldo_nao_negativo",
            )
        ]

    def __str__(self) -> str:
        return f"{self.nome_completo} ({self.matricula}) - {self.get_categoria_display()}"

    def save(self, *args, **kwargs) -> None:
        if self.categoria in (CategoriaEstudante.BOLSISTA, CategoriaEstudante.ALOJADO):
            self.permite_dois_almocos_por_janta = True
            self.permite_duas_jantas_por_almoco = True
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "categoria" in update_fields:
                kwargs["update_fields"] = list(
                    set(update_fields)
                    | {"permite_dois_almocos_por_janta", "permite_duas_jantas_por_almoco"}
                )
        super().save(*args, **kwargs)

    @property
    def is_isento(self) -> bool:
        return self.categoria in (CategoriaEstudante.BOLSISTA, CategoriaEstudante.ALOJADO)

    @property
    def is_elegivel(self) -> bool:
        return self.status_elegibilidade == StatusElegibilidade.ATIVO


class PontoDeEntrada(models.Model):
    codigo = models.SlugField(
        max_length=30,
        unique=True,
        help_text="Identificador único (ex: catraca-01, entrada-lateral).",
    )
    nome = models.CharField(max_length=100, help_text="Nome descritivo (ex: Catraca 01 - Principal).")
    ativo = models.BooleanField(default=True)
    ultimo_evento_id = models.BigIntegerField(default=0)
    ultimo_evento_payload = models.JSONField(default=dict, blank=True)
    ultimo_evento_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Ponto de Entrada"
        verbose_name_plural = "Pontos de Entrada"
        ordering = ["codigo"]

    def __str__(self) -> str:
        return f"{self.nome} ({self.codigo})"


class ConfiguracaoOperacional(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    cafe_aberto = models.BooleanField(default=False)
    almoco_aberto = models.BooleanField(default=False)
    jantar_aberto = models.BooleanField(default=False)
    bloqueio_emergencia = models.BooleanField(
        default=False,
        help_text="Se True, bloqueia todas as catracas imediatamente independente dos turnos.",
    )
    atualizado_em = models.DateTimeField(auto_now=True)
    atualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        verbose_name = "Configuração Operacional de Turnos"
        verbose_name_plural = "Configurações Operacionais de Turnos"

    def __str__(self) -> str:
        ativo = self.get_refeicao_ativa()
        return f"Turno Ativo: {ativo or 'FECHADO'} (Bloqueio Emergência: {self.bloqueio_emergencia})"

    def get_refeicao_ativa(self) -> Optional[str]:
        if self.bloqueio_emergencia:
            return None
        if self.cafe_aberto:
            return TipoRefeicao.CAFE
        if self.almoco_aberto:
            return TipoRefeicao.ALMOCO
        if self.jantar_aberto:
            return TipoRefeicao.JANTAR
        return None


class ComponenteCardapio(models.Model):
    nome = models.CharField(max_length=120)
    tipo = models.CharField(
        max_length=30,
        choices=TipoComponenteCardapio.choices,
        db_index=True,
    )
    categoria_proteica = models.CharField(
        max_length=50,
        blank=True,
        default="",
        db_index=True,
        help_text="Taxonomia da proteína para IA (ex: Bovina, Frango, Suína, Pescado, Ovos, Vegana).",
    )
    metodo_cocao = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Método culinário principal (ex: Grelhado, Assado, Cozido, Frito).",
    )
    valor_energetico_kcal = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Calorias (kcal) por porção padrão servida.",
    )
    ingredientes = models.TextField(
        blank=True,
        default="",
        verbose_name="Ingredientes por Porção",
        help_text="Ingredientes necessários por porção padrão servida (ex: 0.5ml de azeite, 60g de arroz cru, 0.3g de sal, 1.5g de alho).",
    )
    vezes_utilizado = models.PositiveIntegerField(default=0)
    ultima_utilizacao = models.DateField(null=True, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Componente de Cardápio"
        verbose_name_plural = "Componentes de Cardápio"
        ordering = ["tipo", "nome"]
        constraints = [
            models.UniqueConstraint(fields=["nome", "tipo"], name="unique_componente_por_tipo")
        ]

    def __str__(self) -> str:
        return f"{self.nome} [{self.get_tipo_display()}] - {self.valor_energetico_kcal} kcal"


class Insumo(models.Model):
    """
    Representa a matéria-prima adquirida junto aos fornecedores institucionais.
    Contém os coeficientes fundamentais de engenharia de alimentos e estoque.
    """
    codigo_sku = models.CharField(max_length=60, unique=True, db_index=True)
    nome = models.CharField(max_length=150, unique=True, db_index=True)
    categoria = models.CharField(
        max_length=50,
        choices=CategoriaInsumo.choices,
        default=CategoriaInsumo.OUTROS,
        db_index=True,
    )
    unidade_base = models.CharField(
        max_length=10,
        choices=UnidadeBaseInsumo.choices,
        default=UnidadeBaseInsumo.KG,
    )
    fator_correcao = models.DecimalField(
        max_digits=6,
        decimal_places=3,
        default=Decimal("1.000"),
        validators=[MinValueValidator(Decimal("1.000"))],
        help_text="FC = Peso Bruto / Peso Líquido (perda pré-preparo, cascas, aparas).",
    )
    fator_coccao = models.DecimalField(
        max_digits=6,
        decimal_places=3,
        default=Decimal("1.000"),
        validators=[MinValueValidator(Decimal("0.010"))],
        help_text="FCoc = Peso Cozido / Peso Cru (rendimento no preparo térmico).",
    )
    custo_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=Decimal("0.0000"),
        validators=[MinValueValidator(Decimal("0.0000"))],
        help_text="Custo unitário do insumo em R$ por unidade base.",
    )
    estoque_atual = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        default=Decimal("0.000"),
        validators=[MinValueValidator(Decimal("0.000"))],
        help_text="Estoque físico disponível no almoxarifado/câmaras.",
    )
    estoque_minimo = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        default=Decimal("0.000"),
        validators=[MinValueValidator(Decimal("0.000"))],
        help_text="Estoque de segurança mínimo.",
    )
    lead_time_dias = models.PositiveSmallIntegerField(
        default=3,
        help_text="Tempo médio de reposição pelo fornecedor em dias.",
    )
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Insumo de Almoxarifado"
        verbose_name_plural = "Insumos de Almoxarifado"
        ordering = ["categoria", "nome"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(fator_correcao__gte=Decimal("1.000"))
                    & Q(fator_coccao__gte=Decimal("0.010"))
                    & Q(custo_unitario__gte=Decimal("0.0000"))
                    & Q(estoque_atual__gte=Decimal("0.000"))
                    & Q(estoque_minimo__gte=Decimal("0.000"))
                ),
                name="chk_insumo_valores_validos",
            )
        ]

    def __str__(self) -> str:
        return f"{self.nome} ({self.codigo_sku}) - {self.estoque_atual} {self.unidade_base}"

    @property
    def is_abaixo_estoque_minimo(self) -> bool:
        return self.estoque_atual <= self.estoque_minimo

    @property
    def preco_medio_ponderado(self) -> Decimal:
        return self.custo_unitario

    @preco_medio_ponderado.setter
    def preco_medio_ponderado(self, value):
        self.custo_unitario = value


class ComponenteIngrediente(models.Model):
    """
    Ficha Técnica de Preparação (FTP): Vincula cada prato (ComponenteCardapio)
    aos seus insumos constituintes com porções unitárias estritas por comensal.
    """
    componente = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.CASCADE,
        related_name="itens_ficha_tecnica",
    )
    insumo = models.ForeignKey(
        Insumo,
        on_delete=models.PROTECT,
        related_name="utilizado_em_componentes",
    )
    quantidade_liquida_porcao = models.DecimalField(
        max_digits=9,
        decimal_places=4,
        validators=[MinValueValidator(Decimal("0.0001"))],
        help_text="Quantidade líquida (pronta para uso) por porção na unidade_base do insumo (kg, L ou un).",
    )
    quantidade_bruta_porcao = models.DecimalField(
        max_digits=9,
        decimal_places=4,
        validators=[MinValueValidator(Decimal("0.0001"))],
        help_text="Quantidade bruta requerida = Qtd Líquida * FC.",
    )
    descricao_original = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="Texto original da receita (ex: 60g de arroz agulhinha cru).",
    )

    class Meta:
        verbose_name = "Item da Ficha Técnica (FTP)"
        verbose_name_plural = "Itens da Ficha Técnica (FTP)"
        ordering = ["componente", "insumo"]
        constraints = [
            models.UniqueConstraint(
                fields=["componente", "insumo"],
                name="unique_componente_insumo_ftp",
            )
        ]

    def save(self, *args, **kwargs) -> None:
        if self.insumo_id and self.quantidade_liquida_porcao is not None:
            fc = self.insumo.fator_correcao or Decimal("1.000")
            self.quantidade_bruta_porcao = round(self.quantidade_liquida_porcao * fc, 4)
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "quantidade_liquida_porcao" in update_fields:
                kwargs["update_fields"] = list(set(update_fields) | {"quantidade_bruta_porcao"})
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.componente.nome} -> {self.insumo.nome} ({self.quantidade_liquida_porcao} {self.insumo.unidade_base})"


class CalendarioAcademico(models.Model):
    """
    Dimensão Temporal Universitária: Alimenta o modelo de Machine Learning com
    as variáveis exógenas mais correlacionadas com a presença no Restaurante Universitário.
    """
    data = models.DateField(primary_key=True)
    is_letivo = models.BooleanField(default=True, db_index=True)
    semana_semestre = models.PositiveSmallIntegerField(
        default=1,
        help_text="Número da semana no período letivo (1 a 18). 0 se férias/recesso.",
    )
    is_semana_provas = models.BooleanField(default=False, db_index=True)
    is_recesso = models.BooleanField(default=False)
    is_feriado = models.BooleanField(default=False)
    is_emenda_feriado = models.BooleanField(default=False, help_text="Emenda ou ponte de feriado.")
    descricao_evento = models.CharField(max_length=150, blank=True, default="")

    class Meta:
        verbose_name = "Calendário Acadêmico Analítico"
        verbose_name_plural = "Calendários Acadêmicos Analíticos"
        ordering = ["data"]

    def __str__(self) -> str:
        status = "Letivo" if self.is_letivo else "Não-Letivo"
        extra = f" ({self.descricao_evento})" if self.descricao_evento else ""
        return f"{self.data} - {status} Sem.{self.semana_semestre}{extra}"


class MetricaConsumoRefeicao(models.Model):
    """
    Data Mart / Tabela Analítica de Rollup Diário:
    Armazena o consolidado fechado de cada turno. Elimina a necessidade
    de scanear milhões de linhas em LogAcessoBandejao para inferência da IA.
    """
    data_refeicao = models.DateField(db_index=True)
    tipo_refeicao = models.CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True)
    cardapio = models.ForeignKey(
        "CardapioRefeicao",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="metricas_fechadas",
    )
    hash_cardapio = models.CharField(max_length=64, blank=True, default="", db_index=True)
    categoria_proteina_principal = models.CharField(max_length=50, blank=True, default="", db_index=True)
    total_checkins = models.PositiveIntegerField(default=0)
    total_bolsistas = models.PositiveIntegerField(default=0)
    total_pagantes = models.PositiveIntegerField(default=0)
    desperdicio_total_kg = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Métrica Consolidada de Refeição"
        verbose_name_plural = "Métricas Consolidadas de Refeições"
        ordering = ["-data_refeicao", "tipo_refeicao"]
        constraints = [
            models.UniqueConstraint(
                fields=["data_refeicao", "tipo_refeicao"],
                name="unique_metrica_data_turno",
            )
        ]

    def __str__(self) -> str:
        return f"Métrica {self.data_refeicao} [{self.get_tipo_refeicao_display()}]: {self.total_checkins} check-ins"


class CardapioRefeicao(models.Model):
    """
    Cardápio servido em uma data e turno específicos.
    O cálculo energético faz a média entre as proteínas disponíveis (principal + secundária opcional + opção vegana),
    pois o estudante consome apenas uma das opções proteicas.
    """
    data_refeicao = models.DateField(db_index=True)
    tipo_refeicao = models.CharField(max_length=20, choices=TipoRefeicao.choices, db_index=True)
    proteina_principal = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        related_name="cardapios_como_proteina",
        limit_choices_to={"tipo": TipoComponenteCardapio.PROTEINA},
    )
    proteina_secundaria = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cardapios_como_proteina_secundaria",
        limit_choices_to={"tipo": TipoComponenteCardapio.PROTEINA},
        help_text="Opcional: segunda proteína de origem animal disponível.",
    )
    opcao_vegana = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        related_name="cardapios_como_vegano",
        limit_choices_to={"tipo": TipoComponenteCardapio.VEGANO},
    )
    guarnicao = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        related_name="cardapios_como_guarnicao",
        limit_choices_to={"tipo": TipoComponenteCardapio.GUARNICAO},
    )
    bebida = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cardapios_como_bebida",
        limit_choices_to={"tipo": TipoComponenteCardapio.BEBIDA},
    )
    fruta = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cardapios_como_fruta",
        limit_choices_to={"tipo": TipoComponenteCardapio.FRUTA},
    )
    acompanhamentos = models.ManyToManyField(
        ComponenteCardapio,
        related_name="cardapios_acompanhamentos",
        blank=True,
    )
    saladas = models.ManyToManyField(
        ComponenteCardapio,
        related_name="cardapios_saladas",
        blank=True,
    )
    bebidas = models.ManyToManyField(
        ComponenteCardapio,
        related_name="cardapios_bebidas",
        blank=True,
    )
    sobremesas = models.ManyToManyField(
        ComponenteCardapio,
        related_name="cardapios_sobremesas",
        blank=True,
    )
    calorias_totais = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Cálculo calórico: Média(Proteínas + Vegano) + Guarnição + Acomp(n) + Saladas(n) + Bebidas(n) + Sobremesas(n)",
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Cardápio de Refeição"
        verbose_name_plural = "Cardápios de Refeições"
        ordering = ["-data_refeicao", "tipo_refeicao"]
        constraints = [
            models.UniqueConstraint(
                fields=["data_refeicao", "tipo_refeicao"],
                name="unique_cardapio_data_turno",
            )
        ]

    def __str__(self) -> str:
        return f"Cardápio {self.get_tipo_refeicao_display()} de {self.data_refeicao} ({self.calorias_totais} kcal)"

    def calcular_calorias_totais(self) -> Decimal:
        """
        Fórmula: Média(Proteínas + Vegano) + Guarnição + Sum(Acompanhamentos) + Sum(Saladas) + Sum(Bebidas) + Sum(Sobremesas)
        """
        proteinas = [self.proteina_principal.valor_energetico_kcal, self.opcao_vegana.valor_energetico_kcal]
        if self.proteina_secundaria:
            proteinas.append(self.proteina_secundaria.valor_energetico_kcal)
        media_proteica = sum(proteinas) / Decimal(str(len(proteinas)))

        guarnicao_kcal = self.guarnicao.valor_energetico_kcal if self.guarnicao else Decimal("0.00")

        if self.pk:
            soma_acompanhamentos = sum(
                (item.valor_energetico_kcal for item in self.acompanhamentos.all()), Decimal("0.00")
            )
            soma_saladas = sum(
                (item.valor_energetico_kcal for item in self.saladas.all()), Decimal("0.00")
            )
            bebidas_list = list(self.bebidas.all())
            sobremesas_list = list(self.sobremesas.all())
        else:
            soma_acompanhamentos = Decimal("0.00")
            soma_saladas = Decimal("0.00")
            bebidas_list = []
            sobremesas_list = []

        if bebidas_list:
            soma_bebidas = sum((item.valor_energetico_kcal for item in bebidas_list), Decimal("0.00"))
        elif self.bebida:
            soma_bebidas = self.bebida.valor_energetico_kcal
        else:
            soma_bebidas = Decimal("0.00")

        if sobremesas_list:
            soma_sobremesas = sum((item.valor_energetico_kcal for item in sobremesas_list), Decimal("0.00"))
        elif self.fruta:
            soma_sobremesas = self.fruta.valor_energetico_kcal
        else:
            soma_sobremesas = Decimal("0.00")

        total = media_proteica + guarnicao_kcal + soma_acompanhamentos + soma_saladas + soma_bebidas + soma_sobremesas
        return round(total, 2)

    def gerar_snapshot_json(self) -> dict:
        bebidas_list = [
            {"nome": item.nome, "kcal": str(item.valor_energetico_kcal), "ingredientes": item.ingredientes}
            for item in self.bebidas.all()
        ]
        if not bebidas_list and self.bebida:
            bebidas_list = [{"nome": self.bebida.nome, "kcal": str(self.bebida.valor_energetico_kcal), "ingredientes": self.bebida.ingredientes}]

        sobremesas_list = [
            {"nome": item.nome, "kcal": str(item.valor_energetico_kcal), "ingredientes": item.ingredientes}
            for item in self.sobremesas.all()
        ]
        if not sobremesas_list and self.fruta:
            sobremesas_list = [{"nome": self.fruta.nome, "kcal": str(self.fruta.valor_energetico_kcal), "ingredientes": self.fruta.ingredientes}]

        snapshot = {
            "cardapio_id": self.pk,
            "data_refeicao": str(self.data_refeicao),
            "tipo_refeicao": self.tipo_refeicao,
            "calorias_totais": str(self.calorias_totais),
            "proteina_principal": {
                "nome": self.proteina_principal.nome,
                "kcal": str(self.proteina_principal.valor_energetico_kcal),
                "ingredientes": self.proteina_principal.ingredientes,
            },
            "opcao_vegana": {
                "nome": self.opcao_vegana.nome,
                "kcal": str(self.opcao_vegana.valor_energetico_kcal),
                "ingredientes": self.opcao_vegana.ingredientes,
            },
            "guarnicao": {
                "nome": self.guarnicao.nome,
                "kcal": str(self.guarnicao.valor_energetico_kcal),
                "ingredientes": self.guarnicao.ingredientes,
            },
            "acompanhamentos": [
                {"nome": item.nome, "kcal": str(item.valor_energetico_kcal), "ingredientes": item.ingredientes}
                for item in self.acompanhamentos.all()
            ],
            "saladas": [
                {"nome": item.nome, "kcal": str(item.valor_energetico_kcal), "ingredientes": item.ingredientes}
                for item in self.saladas.all()
            ],
            "bebidas": bebidas_list,
            "sobremesas": sobremesas_list,
            "bebida": bebidas_list[0] if bebidas_list else {"nome": "-", "kcal": "0.00", "ingredientes": ""},
            "fruta": sobremesas_list[0] if sobremesas_list else {"nome": "-", "kcal": "0.00", "ingredientes": ""},
        }
        if self.proteina_secundaria:
            snapshot["proteina_secundaria"] = {
                "nome": self.proteina_secundaria.nome,
                "kcal": str(self.proteina_secundaria.valor_energetico_kcal),
                "ingredientes": self.proteina_secundaria.ingredientes,
            }
        return snapshot


class RefeicaoPreProgramada(models.Model):
    """
    Refeição pré-programada (modelo/template) com composição de pratos pronta.
    Permite copiar e aplicar instantaneamente para qualquer data e turno sem redigitar.
    """
    nome = models.CharField(max_length=150, unique=True, help_text="Nome da refeição pré-programada (ex: Feijoada Tradicional).")
    descricao = models.TextField(blank=True, default="", help_text="Observações ou detalhes do modelo.")
    tipo_refeicao_padrao = models.CharField(
        max_length=20,
        choices=TipoRefeicao.choices,
        default=TipoRefeicao.ALMOCO,
        help_text="Turno padrão sugerido (Almoço, Jantar ou Café).",
    )
    proteina_principal = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        related_name="modelos_como_proteina",
        limit_choices_to={"tipo": TipoComponenteCardapio.PROTEINA},
    )
    proteina_secundaria = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="modelos_como_proteina_secundaria",
        limit_choices_to={"tipo": TipoComponenteCardapio.PROTEINA},
        help_text="Opcional: segunda proteína de origem animal.",
    )
    opcao_vegana = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        related_name="modelos_como_vegano",
        limit_choices_to={"tipo": TipoComponenteCardapio.VEGANO},
    )
    guarnicao = models.ForeignKey(
        ComponenteCardapio,
        on_delete=models.PROTECT,
        related_name="modelos_como_guarnicao",
        limit_choices_to={"tipo": TipoComponenteCardapio.GUARNICAO},
    )
    acompanhamentos = models.ManyToManyField(
        ComponenteCardapio,
        related_name="modelos_acompanhamentos",
        blank=True,
    )
    saladas = models.ManyToManyField(
        ComponenteCardapio,
        related_name="modelos_saladas",
        blank=True,
    )
    bebidas = models.ManyToManyField(
        ComponenteCardapio,
        related_name="modelos_bebidas",
        blank=True,
    )
    sobremesas = models.ManyToManyField(
        ComponenteCardapio,
        related_name="modelos_sobremesas",
        blank=True,
    )
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Refeição Pré-Programada"
        verbose_name_plural = "Refeições Pré-Programadas"
        ordering = ["nome"]

    def __str__(self) -> str:
        return self.nome

    def calcular_calorias_totais(self) -> Decimal:
        proteinas = [self.proteina_principal.valor_energetico_kcal, self.opcao_vegana.valor_energetico_kcal]
        if self.proteina_secundaria:
            proteinas.append(self.proteina_secundaria.valor_energetico_kcal)
        media_proteica = sum(proteinas) / Decimal(str(len(proteinas)))

        guarnicao_kcal = self.guarnicao.valor_energetico_kcal if self.guarnicao else Decimal("0.00")

        soma_acomp = Decimal("0.00")
        soma_saladas = Decimal("0.00")
        soma_bebidas = Decimal("0.00")
        soma_sobremesas = Decimal("0.00")
        if self.pk:
            soma_acomp = sum((item.valor_energetico_kcal for item in self.acompanhamentos.all()), Decimal("0.00"))
            soma_saladas = sum((item.valor_energetico_kcal for item in self.saladas.all()), Decimal("0.00"))
            soma_bebidas = sum((item.valor_energetico_kcal for item in self.bebidas.all()), Decimal("0.00"))
            soma_sobremesas = sum((item.valor_energetico_kcal for item in self.sobremesas.all()), Decimal("0.00"))

        return round(media_proteica + guarnicao_kcal + soma_acomp + soma_saladas + soma_bebidas + soma_sobremesas, 2)

    def to_dict(self) -> dict:
        return {
            "id": self.pk,
            "nome": self.nome,
            "descricao": self.descricao,
            "tipo_refeicao_padrao": self.tipo_refeicao_padrao,
            "tipo_refeicao_display": self.get_tipo_refeicao_padrao_display(),
            "calorias_totais": float(self.calcular_calorias_totais()),
            "proteina_principal": {
                "id": self.proteina_principal.pk,
                "nome": self.proteina_principal.nome,
                "kcal": float(self.proteina_principal.valor_energetico_kcal),
                "ingredientes": self.proteina_principal.ingredientes,
            } if self.proteina_principal else None,
            "proteina_secundaria": {
                "id": self.proteina_secundaria.pk,
                "nome": self.proteina_secundaria.nome,
                "kcal": float(self.proteina_secundaria.valor_energetico_kcal),
                "ingredientes": self.proteina_secundaria.ingredientes,
            } if self.proteina_secundaria else None,
            "opcao_vegana": {
                "id": self.opcao_vegana.pk,
                "nome": self.opcao_vegana.nome,
                "kcal": float(self.opcao_vegana.valor_energetico_kcal),
                "ingredientes": self.opcao_vegana.ingredientes,
            } if self.opcao_vegana else None,
            "guarnicao": {
                "id": self.guarnicao.pk,
                "nome": self.guarnicao.nome,
                "kcal": float(self.guarnicao.valor_energetico_kcal),
                "ingredientes": self.guarnicao.ingredientes,
            } if self.guarnicao else None,
            "acompanhamentos": [
                {"id": a.pk, "nome": a.nome, "kcal": float(a.valor_energetico_kcal), "ingredientes": a.ingredientes}
                for a in self.acompanhamentos.all()
            ],
            "saladas": [
                {"id": s.pk, "nome": s.nome, "kcal": float(s.valor_energetico_kcal), "ingredientes": s.ingredientes}
                for s in self.saladas.all()
            ],
            "bebidas": [
                {"id": b.pk, "nome": b.nome, "kcal": float(b.valor_energetico_kcal), "ingredientes": b.ingredientes}
                for b in self.bebidas.all()
            ],
            "sobremesas": [
                {"id": f.pk, "nome": f.nome, "kcal": float(f.valor_energetico_kcal), "ingredientes": f.ingredientes}
                for f in self.sobremesas.all()
            ],
        }


class LogAcessoBandejao(ImmutableLedgerModel):
    objects = _ImmutableLedgerManager()
    data_hora = models.DateTimeField(default=timezone.now, db_index=True)
    data_referencia = models.DateField(db_index=True)
    matricula_lida = models.CharField(max_length=30, db_index=True)
    estudante = models.ForeignKey(
        Estudante,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs_acesso",
    )
    nome_estudante_snapshot = models.CharField(max_length=200, blank=True, default="")
    categoria_estudante_snapshot = models.CharField(max_length=20, blank=True, default="")
    ponto_entrada = models.ForeignKey(
        PontoDeEntrada,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs",
    )
    operador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    tipo_refeicao = models.CharField(max_length=20, db_index=True)
    acesso_liberado = models.BooleanField(db_index=True)
    codigo_decisao = models.CharField(
        max_length=60,
        choices=MotivoDecisaoAcesso.choices,
        db_index=True,
    )
    mensagem_decisao = models.CharField(max_length=255)
    numero_entrada_no_turno = models.PositiveSmallIntegerField(
        default=0,
        help_text="0 se negado, 1 para refeição normal, 2 para refeição de troca.",
    )
    foi_refeicao_troca = models.BooleanField(default=False, db_index=True)
    tipo_troca = models.CharField(
        max_length=40,
        choices=TipoTrocaRefeicao.choices,
        default=TipoTrocaRefeicao.NENHUMA,
    )
    valor_debitado = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    saldo_anterior_snapshot = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    saldo_posterior_snapshot = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    cardapio = models.ForeignKey(
        CardapioRefeicao,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs_consumo",
    )
    calorias_consumidas = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="0.00 se negado ou se não havia cardápio cadastrado.",
    )
    cardapio_snapshot = models.JSONField(
        null=True,
        blank=True,
        help_text="Snapshot detalhado da refeição consumida SOMENTE quando acesso for liberado.",
    )

    class Meta:
        verbose_name = "Log de Acesso ao Bandejão"
        verbose_name_plural = "Logs de Acessos ao Bandejão"
        ordering = ["-data_hora"]
        indexes = [
            models.Index(
                fields=["estudante", "data_referencia", "tipo_refeicao", "acesso_liberado"],
                name="idx_log_est_data_ref_lib",
            ),
            models.Index(
                fields=["data_referencia", "tipo_refeicao", "acesso_liberado"],
                name="idx_log_data_turno_lib",
            ),
            models.Index(fields=["-data_hora"], name="idx_log_data_hora_desc"),
        ]

    def __str__(self) -> str:
        status = "LIBERADO" if self.acesso_liberado else "BLOQUEADO"
        return f"[{self.data_hora:%d/%m/%Y %H:%M:%S}] {self.matricula_lida} - {status} ({self.codigo_decisao})"


class TransacaoFinanceira(ImmutableLedgerModel):
    objects = _ImmutableLedgerManager()
    estudante = models.ForeignKey(
        Estudante,
        on_delete=models.PROTECT,
        related_name="transacoes",
    )
    tipo = models.CharField(max_length=20, choices=TipoTransacao.choices)
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    saldo_anterior = models.DecimalField(max_digits=10, decimal_places=2)
    saldo_posterior = models.DecimalField(max_digits=10, decimal_places=2)
    codigo_documento = models.CharField(
        max_length=120,
        db_index=True,
        blank=True,
        help_text="Código do comprovante/documento inserido na recarga.",
    )
    operador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    log_acesso_origem = models.OneToOneField(
        LogAcessoBandejao,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transacao_financeira",
    )
    transacao_origem = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="estornos",
    )
    motivo = models.CharField(max_length=255, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Transação Financeira"
        verbose_name_plural = "Transações Financeiras"
        ordering = ["-criado_em"]
        constraints = [
            models.UniqueConstraint(
                fields=["codigo_documento"],
                condition=Q(tipo=TipoTransacao.RECARGA) & ~Q(codigo_documento=""),
                name="uniq_recarga_codigo_documento",
            ),
            models.CheckConstraint(
                condition=Q(valor__gt=Decimal("0.00")),
                name="chk_transacao_valor_positivo",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_tipo_display()}: R$ {self.valor} para {self.estudante.matricula} em {self.criado_em:%d/%m/%Y %H:%M}"


class EstornoAcesso(ImmutableLedgerModel):
    """
    Registro compensatório imutável para desfazer uma liberação acidental na catraca
    sem alterar ou excluir o LogAcessoBandejao original.
    """
    objects = _ImmutableLedgerManager()
    log_acesso = models.OneToOneField(
        LogAcessoBandejao,
        on_delete=models.PROTECT,
        related_name="estorno",
    )
    transacao_estorno = models.OneToOneField(
        TransacaoFinanceira,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="estorno_acesso",
    )
    motivo = models.CharField(max_length=255)
    operador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="estornos_acesso_realizados",
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Estorno de Acesso"
        verbose_name_plural = "Estornos de Acesso"
        ordering = ["-criado_em"]

    def __str__(self) -> str:
        return f"Estorno Log #{self.log_acesso_id} por {self.operador}"


# ==============================================================================
# MÓDULO DE ESTOQUE, ALMOXARIFADO E SUPRIMENTOS (FASE 1 - STOCK LEDGER & BOM)
# ==============================================================================


class AlmoxarifadoLocal(models.Model):
    """
    Local físico ou compartimento térmico de armazenamento de insumos (UAN).
    Exemplos: Despensa Seca, Câmara Fria de Carnes (-18°C), Câmara de Laticínios.
    """
    codigo = models.SlugField(max_length=30, unique=True, db_index=True)
    nome = models.CharField(max_length=100)
    tipo = models.CharField(max_length=30, choices=TipoLocalArmazenamento.choices)
    temperatura_monitorada = models.BooleanField(default=False)
    temperatura_alvo_celsius = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True,
        help_text="Temperatura alvo em °C para câmaras frias."
    )
    capacidade_m3 = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Local de Armazenamento"
        verbose_name_plural = "Locais de Armazenamento"
        ordering = ["tipo", "nome"]

    def __str__(self) -> str:
        return f"{self.nome} ({self.get_tipo_display()})"


class Fornecedor(models.Model):
    """
    Empresa licitada ou fornecedor credenciado para fornecimento de insumos alimentícios.
    """
    razao_social = models.CharField(max_length=200)
    nome_fantasia = models.CharField(max_length=150)
    cnpj = models.CharField(max_length=18, unique=True, db_index=True)
    inscricao_estadual = models.CharField(max_length=30, blank=True, default="")
    numero_contrato_licitacao = models.CharField(max_length=60, blank=True, default="")
    email_pedidos = models.EmailField(blank=True, default="")
    telefone_contato = models.CharField(max_length=30, blank=True, default="")
    lead_time_padrao_dias = models.PositiveSmallIntegerField(
        default=3,
        help_text="Prazo médio de entrega após confirmação do pedido."
    )
    prazo_pagamento = models.CharField(max_length=50, default="30 dias da NF")
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Fornecedor"
        verbose_name_plural = "Fornecedores"
        ordering = ["nome_fantasia"]

    def __str__(self) -> str:
        return f"{self.nome_fantasia} (CNPJ: {self.cnpj})"


class LoteInsumo(models.Model):
    """
    Lote físico de insumo recebido no almoxarifado.
    Permite rastreabilidade sanitária e despacho por FEFO (First Expire, First Out).
    """
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="lotes")
    numero_lote = models.CharField(max_length=60, db_index=True)
    fornecedor = models.ForeignKey(
        Fornecedor, on_delete=models.PROTECT, null=True, blank=True, related_name="lotes_fornecidos"
    )
    local_armazenamento = models.ForeignKey(
        AlmoxarifadoLocal, on_delete=models.PROTECT, related_name="lotes_alocados"
    )
    data_fabricacao = models.DateField(null=True, blank=True)
    data_validade = models.DateField(db_index=True)
    quantidade_inicial = models.DecimalField(max_digits=12, decimal_places=3)
    quantidade_atual = models.DecimalField(max_digits=12, decimal_places=3)
    custo_unitario_aquisicao = models.DecimalField(max_digits=10, decimal_places=4)
    status = models.CharField(
        max_length=20, choices=StatusLote.choices, default=StatusLote.ATIVO, db_index=True
    )
    numero_nota_fiscal = models.CharField(max_length=60, blank=True, default="")
    chave_acesso_nfe = models.CharField(max_length=44, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Lote de Insumo"
        verbose_name_plural = "Lotes de Insumos"
        ordering = ["data_validade", "id"]
        indexes = [
            models.Index(fields=["insumo", "status", "data_validade"], name="idx_lote_fefo"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(quantidade_inicial__gt=Decimal("0.000"))
                    & Q(quantidade_atual__gte=Decimal("0.000"))
                    & Q(custo_unitario_aquisicao__gte=Decimal("0.0000"))
                ),
                name="chk_lote_valores_validos",
            )
        ]

    def __str__(self) -> str:
        return f"Lote {self.numero_lote} - {self.insumo.nome} (Val: {self.data_validade:%d/%m/%Y}) - {self.quantidade_atual} {self.insumo.unidade_base}"

    @property
    def is_vencido(self) -> bool:
        return self.data_validade < timezone.localdate()


class RequisicaoProducao(models.Model):
    """
    Ordem de requisição de insumos para a Cozinha Central gerada a partir
    do CardapioRefeicao e do cálculo de comensais (Forecast P85 / Projeção).
    """
    codigo = models.CharField(max_length=40, unique=True, db_index=True)
    cardapio = models.ForeignKey(
        CardapioRefeicao, on_delete=models.PROTECT, related_name="requisicoes_estoque"
    )
    data_refeicao = models.DateField(db_index=True)
    tipo_refeicao = models.CharField(max_length=20, choices=TipoRefeicao.choices)
    comensais_previstos = models.PositiveIntegerField(
        help_text="Projeção P85 do modelo de Machine Learning."
    )
    comensais_reais_atendidos = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=StatusRequisicaoProducao.choices,
        default=StatusRequisicaoProducao.RASCUNHO, db_index=True
    )
    nutricionista_responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requisicoes_solicitadas"
    )
    almoxarife_atendente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="requisicoes_atendidas"
    )
    observacoes = models.TextField(blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)
    finalizado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Requisição de Produção"
        verbose_name_plural = "Requisições de Produção"
        ordering = ["-data_refeicao", "-criado_em"]

    def __str__(self) -> str:
        return f"Req {self.codigo} - {self.data_refeicao} [{self.get_tipo_refeicao_display()}] ({self.get_status_display()})"


class ItemRequisicaoProducao(models.Model):
    """
    Item constituinte de uma Requisição de Produção com quantidades teóricas calculadas via FTP.
    """
    requisicao = models.ForeignKey(RequisicaoProducao, on_delete=models.CASCADE, related_name="itens")
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT)
    lote_atendido = models.ForeignKey(LoteInsumo, on_delete=models.PROTECT, null=True, blank=True)
    quantidade_teorica_calculada = models.DecimalField(
        max_digits=12, decimal_places=3,
        help_text="Calculada por: Comensais x Peso Bruto por Porção (PBP)."
    )
    quantidade_efetivamente_entregue = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True
    )

    class Meta:
        verbose_name = "Item de Requisição de Produção"
        verbose_name_plural = "Itens de Requisição de Produção"
        constraints = [
            models.UniqueConstraint(
                fields=["requisicao", "insumo"],
                name="uniq_item_requisicao_insumo",
            ),
            models.CheckConstraint(
                condition=(
                    Q(quantidade_teorica_calculada__gte=Decimal("0.000"))
                    & (
                        Q(quantidade_efetivamente_entregue__isnull=True)
                        | Q(quantidade_efetivamente_entregue__gte=Decimal("0.000"))
                    )
                ),
                name="chk_item_req_quantidades_nao_negativas",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.insumo.nome}: {self.quantidade_teorica_calculada} {self.insumo.unidade_base}"


class MovimentacaoEstoque(ImmutableLedgerModel):
    """
    Ledger Contábil e Histórico Imutável de Movimentações de Estoque (Stock Ledger).
    Toda entrada, saída, avaria, descarte ou ajuste gera uma linha auditada aqui.
    """
    objects = _ImmutableLedgerManager()
    data_hora = models.DateTimeField(default=timezone.now, db_index=True)
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="movimentacoes")
    lote = models.ForeignKey(
        LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True, related_name="movimentacoes"
    )
    local_origem = models.ForeignKey(
        AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name="saidas"
    )
    local_destino = models.ForeignKey(
        AlmoxarifadoLocal, on_delete=models.SET_NULL, null=True, blank=True, related_name="entradas"
    )
    tipo = models.CharField(max_length=35, choices=TipoMovimentacaoEstoque.choices, db_index=True)
    quantidade = models.DecimalField(max_digits=12, decimal_places=3, help_text="Quantidade absoluta positiva.")
    saldo_anterior = models.DecimalField(max_digits=12, decimal_places=3)
    saldo_posterior = models.DecimalField(max_digits=12, decimal_places=3)
    custo_unitario_momento = models.DecimalField(max_digits=10, decimal_places=4)
    valor_total_movimento = models.DecimalField(max_digits=12, decimal_places=2)
    documento_fiscal = models.CharField(max_length=100, blank=True, default="")
    requisicao_origem = models.ForeignKey(
        RequisicaoProducao, on_delete=models.SET_NULL, null=True, blank=True, related_name="movimentacoes"
    )
    operador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    observacao_motivo = models.TextField(blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Movimentação de Estoque"
        verbose_name_plural = "Movimentações de Estoque"
        ordering = ["-data_hora"]
        indexes = [
            models.Index(fields=["insumo", "-data_hora"], name="idx_mov_insumo_data"),
            models.Index(fields=["tipo", "-data_hora"], name="idx_mov_tipo_data"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(quantidade__gt=Decimal("0.000"))
                    & Q(custo_unitario_momento__gte=Decimal("0.0000"))
                    & Q(valor_total_movimento__gte=Decimal("0.00"))
                ),
                name="chk_mov_estoque_valores_validos",
            )
        ]

    def __str__(self) -> str:
        return f"[{self.data_hora:%d/%m/%Y %H:%M}] {self.get_tipo_display()} - {self.insumo.nome}: {self.quantidade} {self.insumo.unidade_base}"

    @property
    def tipo_movimentacao(self) -> str:
        return self.tipo

    @property
    def numero_documento(self) -> str:
        return self.documento_fiscal

    @property
    def custo_unitario_aplicado(self):
        return self.custo_unitario_momento

    @property
    def saldo_lote_apos(self):
        return self.lote.quantidade_atual if self.lote else self.saldo_posterior

    @property
    def is_entrada(self) -> bool:
        return self.tipo in (
            TipoMovimentacaoEstoque.ENTRADA_NF,
            TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_SOBRA,
            TipoMovimentacaoEstoque.ESTORNO_SAIDA,
        )

    @property
    def is_saida(self) -> bool:
        return self.tipo in (
            TipoMovimentacaoEstoque.SAIDA_PRODUCAO,
            TipoMovimentacaoEstoque.PERDA_AVARIA,
            TipoMovimentacaoEstoque.SAIDA_VALIDADE,
            TipoMovimentacaoEstoque.SAIDA_DESCARTE_CONTAMINACAO,
            TipoMovimentacaoEstoque.AJUSTE_INVENTARIO_QUEBRA,
        )

    @property
    def sinal_contabil(self) -> str:
        if self.is_entrada:
            return "+"
        if self.is_saida:
            return "-"
        return "⇄"

    @property
    def classe_cor_texto(self) -> str:
        if self.is_entrada:
            return "text-emerald-600 dark:text-emerald-400"
        if self.is_saida:
            return "text-rose-600 dark:text-rose-400"
        return "text-sky-600 dark:text-sky-400"


class InventarioEstoque(models.Model):
    """
    Processo de Balanço / Auditoria de Estoque Físico com contagem cega e conciliação.
    """
    codigo = models.CharField(max_length=40, unique=True, db_index=True)
    local = models.ForeignKey(AlmoxarifadoLocal, on_delete=models.PROTECT, related_name="inventarios")
    data_abertura = models.DateTimeField(default=timezone.now)
    data_conclusao = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=StatusInventario.choices, default=StatusInventario.ABERTO, db_index=True
    )
    modo_cego = models.BooleanField(default=True)
    responsavel_abertura = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="inventarios_iniciados"
    )
    responsavel_aprovacao = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="inventarios_aprovados"
    )
    valor_total_divergencia = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    observacoes = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "Inventário de Estoque"
        verbose_name_plural = "Inventários de Estoque"
        ordering = ["-data_abertura"]
        constraints = [
            models.UniqueConstraint(
                fields=["local"],
                condition=Q(status=StatusInventario.ABERTO),
                name="uniq_inventario_aberto_por_local",
            )
        ]

    def __str__(self) -> str:
        return f"Inventário {self.codigo} - {self.local.nome} ({self.get_status_display()})"

    @property
    def itens(self):
        return self.itens_contados


class ItemInventario(models.Model):
    """
    Contagem individual de item dentro de um inventário de estoque.
    """
    inventario = models.ForeignKey(InventarioEstoque, on_delete=models.CASCADE, related_name="itens_contados")
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT)
    lote = models.ForeignKey(LoteInsumo, on_delete=models.SET_NULL, null=True, blank=True)
    saldo_sistema_congelado = models.DecimalField(max_digits=12, decimal_places=3)
    saldo_fisico_contado = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.000"))],
    )
    diferenca = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    custo_unitario_momento = models.DecimalField(max_digits=10, decimal_places=4)

    class Meta:
        verbose_name = "Item de Inventário"
        verbose_name_plural = "Itens de Inventário"
        constraints = [
            models.UniqueConstraint(
                fields=["inventario", "insumo", "lote"],
                name="uniq_item_inventario_lote",
            )
        ]

    def __str__(self) -> str:
        return f"{self.insumo.nome} (Sistema: {self.saldo_sistema_congelado} | Contado: {self.saldo_fisico_contado})"

    @property
    def quantidade_sistema(self) -> Decimal:
        return self.saldo_sistema_congelado

    @quantidade_sistema.setter
    def quantidade_sistema(self, val: Decimal):
        self.saldo_sistema_congelado = val

    @property
    def quantidade_contada(self) -> Decimal:
        return self.saldo_fisico_contado if self.saldo_fisico_contado is not None else self.saldo_sistema_congelado

    @quantidade_contada.setter
    def quantidade_contada(self, val: Decimal):
        self.saldo_fisico_contado = val

    @property
    def divergencia_quantidade(self) -> Decimal:
        if self.saldo_fisico_contado is not None:
            return self.saldo_fisico_contado - self.saldo_sistema_congelado
        return Decimal("0.000")

    @property
    def valor_divergencia(self) -> Decimal:
        return round(self.divergencia_quantidade * self.custo_unitario_momento, 2)

    def calcular_divergencia(self):
        if self.saldo_fisico_contado is not None:
            self.diferenca = self.saldo_fisico_contado - self.saldo_sistema_congelado
        else:
            self.diferenca = Decimal("0.000")



class AuditEvent(ImmutableLedgerModel):
    """
    Trilha de Auditoria Administrativa Imutável (UPG-13).
    """
    operador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    acao = models.CharField(max_length=80, db_index=True)
    alvo_modelo = models.CharField(max_length=80, blank=True, default="")
    alvo_id = models.CharField(max_length=64, blank=True, default="")
    detalhes = models.JSONField(default=dict, blank=True)
    ip_origem = models.GenericIPAddressField(null=True, blank=True)
    criado_em = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "Evento de Auditoria"
        verbose_name_plural = "Eventos de Auditoria"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"[{self.criado_em:%d/%m/%Y %H:%M}] {self.acao} ({self.alvo_modelo}:{self.alvo_id})"
