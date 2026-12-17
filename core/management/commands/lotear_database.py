"""
Comando de gerenciamento Django para povoamento massivo da base de dados do Bandex.

Uso:
    python manage.py lotear_database [--alunos 10000] [--meses 4] [--limpar-anteriores]
"""

import random
import time
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from core.constants import (
    CategoriaEstudante,
    StatusElegibilidade,
    TipoRefeicao,
    TipoComponenteCardapio,
    TipoTrocaRefeicao,
    TipoTransacao,
    MotivoDecisaoAcesso,
    PRECO_CAFE,
    PRECO_ALMOCO,
    PRECO_JANTAR,
)
from core.models import (
    PontoDeEntrada,
    ComponenteCardapio,
    CardapioRefeicao,
    Estudante,
    TransacaoFinanceira,
    LogAcessoBandejao,
    CalendarioAcademico,
    MetricaConsumoRefeicao,
)
from core.services.consumo_analytics_service import ConsumoAnalyticsService


# ------------------------------------------------------------------------------
# 2. GERADORES DE NOMES REALISTAS BRASILEIROS
# ------------------------------------------------------------------------------
NOMES_MASCULINOS = [
    "Lucas", "Gabriel", "Matheus", "Pedro", "Guilherme", "Gustavo", "Felipe", "Leonardo",
    "Arthur", "Enzo", "Bruno", "Vinicius", "Rodrigo", "Marcelo", "Rafael", "Thiago",
    "Caio", "Diego", "João", "Bernardo", "Luiz", "Vitor", "Eduardo", "Henrique",
    "Murilo", "Cauã", "Daniel", "André", "Renan", "Igor", "Samuel", "Danilo",
    "Fernando", "Fábio", "Alexandre", "Leandro", "Otávio", "César", "Breno", "Davi",
    "Lorenzo", "Samuel", "Heitor", "Benjamin", "Nicolas", "Hugo", "Alvaro", "Vicente",
    "Joaquim", "Yuri", "Emanuel", "Douglas", "Ruan", "Anderson", "Cristiano", "Marcio",
]

NOMES_FEMININOS = [
    "Mariana", "Beatriz", "Ana", "Julia", "Larissa", "Camila", "Isabella", "Leticia",
    "Amanda", "Fernanda", "Gabriela", "Bruna", "Luiza", "Carolina", "Rafaela", "Juliana",
    "Maria", "Sofia", "Helena", "Alice", "Laura", "Valentina", "Manuela", "Giovanna",
    "Yasmin", "Clara", "Rebeca", "Bianca", "Lorena", "Nicole", "Natália", "Isadora",
    "Lívia", "Melissa", "Cecília", "Mirella", "Talita", "Aline", "Débora", "Priscila",
    "Flávia", "Patrícia", "Sabrina", "Vanessa", "Renata", "Carla", "Daniela", "Milena",
    "Tatiane", "Paloma", "Agatha", "Antonella", "Aléxia", "Malu", "Esther", "Emanuelle",
]

SOBRENOMES = [
    "Silva", "Santos", "Oliveira", "Souza", "Rodrigues", "Ferreira", "Alves", "Pereira",
    "Lima", "Gomes", "Costa", "Ribeiro", "Martins", "Carvalho", "Almeida", "Lopes",
    "Soares", "Fernandes", "Vieira", "Barbosa", "Rocha", "Dias", "Nascimento", "Andrade",
    "Moreira", "Nunes", "Marques", "Machado", "Mendes", "Freitas", "Cardoso", "Ramos",
    "Gonçalves", "Santana", "Teixeira", "Araújo", "Melo", "Barros", "Monteiro", "Moraes",
    "Cavalcanti", "Pinto", "Castro", "Campos", "Cardoso", "Miranda", "Farias", "Fonseca",
    "Borges", "Duarte", "Guedes", "Bezerra", "Reis", "Guimarães", "Batista", "Pacheco",
    "Tavares", "Vasconcelos", "Leal", "Sales", "Vargas", "Assis", "Aguiar", "Magalhães",
]


def gerar_nome_completo() -> Tuple[str, str]:
    """Gera um nome completo brasileiro realista e o pronome correspondente."""
    if random.random() < 0.50:
        primeiro_nome = random.choice(NOMES_MASCULINOS)
        pronome = "Ele/Dele" if random.random() > 0.05 else "Elu/Delu"
    else:
        primeiro_nome = random.choice(NOMES_FEMININOS)
        pronome = "Ela/Dela" if random.random() > 0.05 else "Elu/Delu"

    sobrenome1 = random.choice(SOBRENOMES)
    sobrenome2 = random.choice(SOBRENOMES)
    while sobrenome2 == sobrenome1:
        sobrenome2 = random.choice(SOBRENOMES)

    if random.random() < 0.40:
        sobrenome3 = random.choice(SOBRENOMES)
        nome_completo = f"{primeiro_nome} {sobrenome1} {sobrenome2} {sobrenome3}"
    else:
        nome_completo = f"{primeiro_nome} {sobrenome1} {sobrenome2}"

    return nome_completo, pronome


# ------------------------------------------------------------------------------
# 3. GERENCIADOR DE OTIMIZAÇÕES SQLITE
# ------------------------------------------------------------------------------
def otimizar_conexao_sqlite():
    """Aplica apenas PRAGMAs seguros de timeout para SQLite em ambiente dev/teste."""
    if connection.vendor != "sqlite":
        return
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA busy_timeout = 20000;")
        cursor.execute("PRAGMA temp_store = MEMORY;")


def restaurar_conexao_sqlite():
    """Restaura PRAGMAs seguros para integridade padrão."""
    if connection.vendor != "sqlite":
        return
    try:
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA synchronous = NORMAL;")
            cursor.execute("PRAGMA journal_mode = WAL;")
    except Exception:
        pass


# ------------------------------------------------------------------------------
# 4. CARGA E PREPARAÇÃO DE INFRAESTRUTURA BÁSICA
# ------------------------------------------------------------------------------
def preparar_pontos_e_operadores() -> Tuple[List[PontoDeEntrada], User]:
    """Garante a existência das catracas físicas e do operador de plantão."""
    catracas_defs = [
        ("catraca-01", "Catraca 01 - Entrada Principal Norte"),
        ("catraca-02", "Catraca 02 - Entrada Principal Sul"),
        ("catraca-03", "Catraca 03 - Entrada Lateral / Acessibilidade"),
        ("catraca-04", "Catraca 04 - Entrada Bloco B"),
    ]
    pontos = []
    for cod, nome in catracas_defs:
        p, _ = PontoDeEntrada.objects.get_or_create(
            codigo=cod,
            defaults={"nome": nome, "ativo": True},
        )
        pontos.append(p)

    user_op, _ = User.objects.get_or_create(
        username="operador",
        defaults={"is_staff": False, "first_name": "Operador", "last_name": "Portaria"},
    )
    return pontos, user_op


# ------------------------------------------------------------------------------
# 5. GERADOR MASSIVO DE ESTUDANTES (~10.000)
# ------------------------------------------------------------------------------
class SimulatedStudent:
    """Wrapper em memória para simulação ultrarrápida de transações e acessos."""
    __slots__ = (
        "pk", "matricula", "nome_completo", "categoria", "status_elegibilidade",
        "saldo", "permite_dois_almocos_por_janta", "permite_duas_jantas_por_almoco",
        "prob_presenca",
    )

    def __init__(self, pk: int, matricula: str, nome_completo: str, cat: str, status: str,
                 saldo: Decimal, perm_alm: bool, perm_jnt: bool, prob: float):
        self.pk = pk
        self.matricula = matricula
        self.nome_completo = nome_completo
        self.categoria = cat
        self.status_elegibilidade = status
        self.saldo = saldo
        self.permite_dois_almocos_por_janta = perm_alm
        self.permite_duas_jantas_por_almoco = perm_jnt
        self.prob_presenca = prob


def gerar_estudantes_massivos(meta_total: int = 10000, batch_size: int = 2500) -> List[SimulatedStudent]:
    """
    Garante que a base possua pelo menos `meta_total` estudantes, inserindo
    em lotes se necessário. Retorna a lista de objetos simulados para o motor diário.
    """
    print(f"\n[1/5] Verificando base de Estudantes (Meta: {meta_total:,} alunos)...")
    total_existente = Estudante.objects.count()
    faltam = meta_total - total_existente

    if faltam > 0:
        print(f" -> Criando {faltam:,} novos estudantes com dados demográficos e benefícios...")
        maior_matr = 20240000
        ultimo = Estudante.objects.order_by("-matricula").first()
        if ultimo and ultimo.matricula.isdigit():
            val = int(ultimo.matricula)
            if val >= maior_matr:
                maior_matr = val + 1

        novos_estudantes: List[Estudante] = []
        for i in range(faltam):
            matr = str(maior_matr + i)
            nome, pronome = gerar_nome_completo()

            # Distribuição de Categoria: 75% Geral, 20% Bolsista, 5% Alojado
            r_cat = random.random()
            if r_cat < 0.75:
                categoria = CategoriaEstudante.GERAL
                saldo = Decimal(str(random.choice([0.00, 5.00, 10.00, 15.00, 20.00, 30.00, 50.00, 80.00])))
            elif r_cat < 0.95:
                categoria = CategoriaEstudante.BOLSISTA
                saldo = Decimal("0.00")
            else:
                categoria = CategoriaEstudante.ALOJADO
                saldo = Decimal("0.00")

            # Distribuição de Elegibilidade: 96% Ativo, 2% Trancado, 1% Formado, 1% Suspenso
            r_stat = random.random()
            if r_stat < 0.96:
                status = StatusElegibilidade.ATIVO
                motivo = ""
            elif r_stat < 0.98:
                status = StatusElegibilidade.TRANCADO
                motivo = "Trancamento regular do semestre 2026/2"
            elif r_stat < 0.99:
                status = StatusElegibilidade.FORMADO
                motivo = "Colação de grau concluída"
            else:
                status = StatusElegibilidade.SUSPENSO
                motivo = "Benefício PRAE suspenso por documentação pendente"

            perm_alm = random.random() < 0.08
            perm_jnt = random.random() < 0.05

            novos_estudantes.append(Estudante(
                matricula=matr,
                nome_completo=nome,
                pronome=pronome,
                categoria=categoria,
                status_elegibilidade=status,
                motivo_inelegibilidade=motivo,
                saldo=saldo,
                permite_dois_almocos_por_janta=perm_alm,
                permite_duas_jantas_por_almoco=perm_jnt,
            ))

            if len(novos_estudantes) >= batch_size:
                Estudante.objects.bulk_create(novos_estudantes, batch_size=batch_size)
                print(f"    * Inseridos {i + 1:,}/{faltam:,} estudantes...")
                novos_estudantes = []

        if novos_estudantes:
            Estudante.objects.bulk_create(novos_estudantes, batch_size=batch_size)
            print(f"    * Inseridos {faltam:,}/{faltam:,} estudantes.")

    # Carrega todos os estudantes para simulação em memória ultrarrápida
    print(" -> Carregando perfil de consumo e elegibilidade dos estudantes para memória...")
    estudantes_simulados: List[SimulatedStudent] = []
    qs = Estudante.objects.all().values(
        "id", "matricula", "nome_completo", "categoria", "status_elegibilidade",
        "saldo", "permite_dois_almocos_por_janta", "permite_duas_jantas_por_almoco"
    )

    for row in qs:
        # Peso de presença diária baseado em perfil
        if row["status_elegibilidade"] != StatusElegibilidade.ATIVO:
            prob = 0.005  # Tentativas raras de bloqueio
        elif row["categoria"] in (CategoriaEstudante.BOLSISTA, CategoriaEstudante.ALOJADO):
            prob = 0.88   # Bolsistas/Alojados almoçam quase todos os dias
        else:
            prob = random.choice([0.70, 0.55, 0.40, 0.25, 0.15])  # Cohorts de pagantes

        estudantes_simulados.append(SimulatedStudent(
            pk=row["id"],
            matricula=row["matricula"],
            nome_completo=row["nome_completo"],
            cat=row["categoria"],
            status=row["status_elegibilidade"],
            saldo=Decimal(str(row["saldo"])),
            perm_alm=row["permite_dois_almocos_por_janta"],
            perm_jnt=row["permite_duas_jantas_por_almoco"],
            prob=prob,
        ))

    print(f" -> Total de estudantes prontos para simulação: {len(estudantes_simulados):,}")
    return estudantes_simulados


# ------------------------------------------------------------------------------
# 6. ASSEGURAR CARDÁPIOS HISTÓRICOS (~4 MESES)
# ------------------------------------------------------------------------------
def assegurar_cardapios_periodo(data_inicio: date, data_fim: date) -> Dict[Tuple[date, str], CardapioRefeicao]:
    """
    Garante que para todos os dias do período de 4 meses existam cardápios
    para Café, Almoço e Jantar. Pré-calcula snapshots JSON e Kcal em memória.
    """
    print(f"\n[2/5] Assegurando Cardápios completos de {data_inicio} até {data_fim}...")
    componentes = list(ComponenteCardapio.objects.filter(ativo=True))
    if not componentes:
        raise RuntimeError("Nenhum ComponenteCardapio encontrado. Execute seed_bandex primeiro!")

    proteinas = [c for c in componentes if c.tipo == TipoComponenteCardapio.PROTEINA]
    veganos = [c for c in componentes if c.tipo == TipoComponenteCardapio.VEGANO]
    guarnicoes = [c for c in componentes if c.tipo == TipoComponenteCardapio.GUARNICAO]
    acompanhamentos = [c for c in componentes if c.tipo == TipoComponenteCardapio.ACOMPANHAMENTO]
    saladas = [c for c in componentes if c.tipo == TipoComponenteCardapio.SALADA]
    bebidas = [c for c in componentes if c.tipo == TipoComponenteCardapio.BEBIDA]
    frutas = [c for c in componentes if c.tipo == TipoComponenteCardapio.FRUTA]

    # Defaults de fallback
    prot_def = proteinas[0] if proteinas else componentes[0]
    veg_def = veganos[0] if veganos else componentes[0]
    guarn_def = guarnicoes[0] if guarnicoes else componentes[0]
    beb_def = bebidas[0] if bebidas else None
    frut_def = frutas[0] if frutas else None

    # Mapeamento existente
    cardapios_existentes = {
        (c.data_refeicao, c.tipo_refeicao): c
        for c in CardapioRefeicao.objects.filter(data_refeicao__range=[data_inicio, data_fim]).prefetch_related(
            "acompanhamentos", "saladas", "bebidas", "sobremesas",
            "proteina_principal", "proteina_secundaria", "opcao_vegana", "guarnicao", "bebida", "fruta"
        )
    }

    novos_cardapios = []
    dias_totais = (data_fim - data_inicio).days + 1
    curr = data_inicio

    for _ in range(dias_totais):
        for turno in [TipoRefeicao.CAFE, TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR]:
            if (curr, turno) not in cardapios_existentes:
                p_princ = random.choice(proteinas) if proteinas else prot_def
                p_veg = random.choice(veganos) if veganos else veg_def
                guarn = random.choice(guarnicoes) if guarnicoes else guarn_def
                beb = random.choice(bebidas) if bebidas else beb_def
                frut = random.choice(frutas) if frutas else frut_def

                media_prot = (p_princ.valor_energetico_kcal + p_veg.valor_energetico_kcal) / Decimal("2")
                kcal = media_prot + guarn.valor_energetico_kcal + Decimal("320.00")

                novo_card = CardapioRefeicao(
                    data_refeicao=curr,
                    tipo_refeicao=turno,
                    proteina_principal=p_princ,
                    opcao_vegana=p_veg,
                    guarnicao=guarn,
                    bebida=beb,
                    fruta=frut,
                    calorias_totais=round(kcal, 2),
                )
                novos_cardapios.append(novo_card)
        curr += timedelta(days=1)

    if novos_cardapios:
        print(f" -> Criando {len(novos_cardapios)} cardápios que estavam ausentes no período...")
        CardapioRefeicao.objects.bulk_create(novos_cardapios, batch_size=500)
        # Recarrega o mapa completo
        cardapios_existentes = {
            (c.data_refeicao, c.tipo_refeicao): c
            for c in CardapioRefeicao.objects.filter(data_refeicao__range=[data_inicio, data_fim]).prefetch_related(
                "acompanhamentos", "saladas", "bebidas", "sobremesas",
                "proteina_principal", "proteina_secundaria", "opcao_vegana", "guarnicao", "bebida", "fruta"
            )
        }

    print(f" -> Cardápios disponíveis no período: {len(cardapios_existentes):,} refeições mapeadas.")
    return cardapios_existentes


# ------------------------------------------------------------------------------
# 7. ASSEGURAR CALENDÁRIO ACADÊMICO ANALÍTICO
# ------------------------------------------------------------------------------
def assegurar_calendario_academico(data_inicio: date, data_fim: date):
    """Popula os metadados acadêmicos (semana letiva, feriados, provas)."""
    print(f"\n[3/5] Gerando metadados do Calendário Acadêmico...")
    cal_existentes = set(
        CalendarioAcademico.objects.filter(data__range=[data_inicio, data_fim]).values_list("data", flat=True)
    )

    novos_cals = []
    curr = data_inicio
    dias_totais = (data_fim - data_inicio).days + 1

    # Feriados nacionais 2026 conhecidos no período
    feriados = {
        date(2026, 9, 7): "Independência do Brasil",
        date(2026, 10, 12): "Nossa Senhora Aparecida",
        date(2026, 10, 28): "Dia do Servidor Público",
    }

    for _ in range(dias_totais):
        if curr not in cal_existentes:
            weekday = curr.weekday()
            is_weekend = weekday >= 5

            # Recesso de Julho (01/07 a 26/07)
            is_recesso = date(2026, 7, 1) <= curr <= date(2026, 7, 26)
            is_feriado = curr in feriados
            desc_feriado = feriados.get(curr, "")

            # 2º Semestre Letivo inicia em 27/07/2026
            if curr >= date(2026, 7, 27) and not is_recesso:
                dias_letivos = (curr - date(2026, 7, 27)).days
                semana_semestre = min(18, max(1, (dias_letivos // 7) + 1))
                is_letivo = not is_weekend and not is_feriado
            else:
                semana_semestre = 0
                is_letivo = False

            # Semana de Provas P1: Semana 9 (fim de setembro)
            is_provas = semana_semestre == 9 and not is_weekend

            novos_cals.append(CalendarioAcademico(
                data=curr,
                is_letivo=is_letivo,
                semana_semestre=semana_semestre,
                is_semana_provas=is_provas,
                is_recesso=is_recesso,
                is_feriado=is_feriado,
                is_emenda_feriado=False,
                descricao_evento=desc_feriado if is_feriado else ("Semana P1" if is_provas else ""),
            ))
        curr += timedelta(days=1)

    if novos_cals:
        CalendarioAcademico.objects.bulk_create(novos_cals, batch_size=1000)
        print(f" -> Criados {len(novos_cals)} dias no Calendário Acadêmico.")
    else:
        print(" -> Calendário Acadêmico já estava atualizado.")


# ------------------------------------------------------------------------------
# 8. MOTOR DE SIMULAÇÃO DIÁRIA DE ACESSOS E TRANSAÇÕES
# ------------------------------------------------------------------------------
def simular_historico_acessos(
    estudantes: List[SimulatedStudent],
    cardapios_map: Dict[Tuple[date, str], CardapioRefeicao],
    pontos: List[PontoDeEntrada],
    operador: User,
    data_inicio: date,
    data_fim: date,
    batch_size: int = 2500,
):
    """
    Simula 4 meses de utilização do bandejão com volume real (~3.000 a 5.000 acessos/dia),
    distribuição por turnos, picos de horário, débitos e recargas de saldo.
    """
    print(f"\n[4/5] Executando simulação de histórico de acessos e transações financeiras...")
    print(f" -> Período: {data_inicio} até {data_fim} (Total: {(data_fim - data_inicio).days + 1} dias)")
    print(f" -> Alunos ativos na simulação: {len(estudantes):,}")

    # Pré-cálculo de snapshots dos cardápios para inserção instantânea
    snapshots_cache: Dict[int, dict] = {}
    calorias_cache: Dict[int, Decimal] = {}
    hashes_cache: Dict[int, str] = {}
    proteina_cat_cache: Dict[int, str] = {}

    for c in cardapios_map.values():
        snapshots_cache[c.id] = c.gerar_snapshot_json()
        calorias_cache[c.id] = c.calorias_totais
        hashes_cache[c.id] = ConsumoAnalyticsService.gerar_hash_cardapio(c)
        cat_p = ""
        if c.proteina_principal:
            cat_p = c.proteina_principal.categoria_proteica or c.proteina_principal.nome
        proteina_cat_cache[c.id] = cat_p

    # Temporariamente desabilita auto_now_add em TransacaoFinanceira para gravar timestamp retroativo
    tf_criado_em_field = TransacaoFinanceira._meta.get_field("criado_em")
    tf_criado_em_field.auto_now_add = False

    t_inicio_simulacao = time.time()
    total_logs_inseridos = 0
    total_transacoes_inseridas = 0

    curr_date = data_inicio
    dias_totais = (data_fim - data_inicio).days + 1
    dia_idx = 0

    buffer_logs: List[LogAcessoBandejao] = []
    buffer_transacoes: List[TransacaoFinanceira] = []
    metricas_consolidadas: List[MetricaConsumoRefeicao] = []

    # Configurações de horários por turno
    horarios_turnos = {
        TipoRefeicao.CAFE: (6, 45, 8, 30, PRECO_CAFE),
        TipoRefeicao.ALMOCO: (11, 0, 14, 0, PRECO_ALMOCO),
        TipoRefeicao.JANTAR: (17, 30, 20, 0, PRECO_JANTAR),
    }

    try:
        while curr_date <= data_fim:
            dia_idx += 1
            weekday = curr_date.weekday()
            is_weekend = weekday >= 5
            is_recesso = date(2026, 7, 1) <= curr_date <= date(2026, 7, 26)

            # Volume do dia conforme período acadêmico
            if is_weekend:
                fator_presenca = 0.22
            elif is_recesso:
                fator_presenca = 0.50
            else:
                fator_presenca = 1.00

            # Métricas do dia para o Data Mart
            contadores_dia = {
                TipoRefeicao.CAFE: {"checkins": 0, "bolsistas": 0, "pagantes": 0},
                TipoRefeicao.ALMOCO: {"checkins": 0, "bolsistas": 0, "pagantes": 0},
                TipoRefeicao.JANTAR: {"checkins": 0, "bolsistas": 0, "pagantes": 0},
            }

            for turno in [TipoRefeicao.CAFE, TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR]:
                h_ini, m_ini, h_fim, m_fim, preco = horarios_turnos[turno]
                cardapio = cardapios_map.get((curr_date, turno))
                c_id = cardapio.id if cardapio else None
                c_snap = snapshots_cache.get(c_id) if c_id else None
                c_kcal = calorias_cache.get(c_id, Decimal("0.00")) if c_id else Decimal("0.00")

                # Multiplicador por turno (Almoço é o pico principal)
                if turno == TipoRefeicao.ALMOCO:
                    fator_turno = 1.00
                elif turno == TipoRefeicao.JANTAR:
                    fator_turno = 0.55
                else:
                    fator_turno = 0.25

                prob_corte = 0.35 * fator_presenca * fator_turno

                # Sorteia os estudantes presentes no turno
                # Amostragem rápida em fatias
                candidatos = random.sample(estudantes, int(len(estudantes) * min(0.90, prob_corte * 1.5)))

                for st in candidatos:
                    # Avalia probabilidade individual
                    if random.random() > st.prob_presenca:
                        continue

                    # Hora do acesso realista com distribuição normal em torno do meio do turno
                    minutos_turno = (h_fim - h_ini) * 60 + (m_fim - m_ini)
                    minuto_sorteado = int(random.gauss(minutos_turno * 0.45, minutos_turno * 0.20))
                    minuto_sorteado = max(0, min(minutos_turno - 1, minuto_sorteado))

                    acesso_time = (
                        datetime.combine(curr_date, datetime.min.time())
                        + timedelta(hours=h_ini, minutes=m_ini + minuto_sorteado)
                    )
                    acesso_dt = timezone.make_aware(acesso_time)
                    ponto = random.choice(pontos)

                    is_isento = st.categoria in (CategoriaEstudante.BOLSISTA, CategoriaEstudante.ALOJADO)
                    saldo_ant = st.saldo

                    # Avaliação de Regra de Negócio
                    if st.status_elegibilidade != StatusElegibilidade.ATIVO:
                        # Negado: Aluno inelegível
                        buffer_logs.append(LogAcessoBandejao(
                            data_hora=acesso_dt,
                            data_referencia=curr_date,
                            matricula_lida=st.matricula,
                            estudante_id=st.pk,
                            nome_estudante_snapshot=st.nome_completo,
                            categoria_estudante_snapshot=st.categoria,
                            ponto_entrada=ponto,
                            operador=operador,
                            tipo_refeicao=turno,
                            acesso_liberado=False,
                            codigo_decisao=MotivoDecisaoAcesso.NEGADO_INELEGIVEL,
                            mensagem_decisao=f"Negado: Estudante inelegível ({st.status_elegibilidade}).",
                            numero_entrada_no_turno=0,
                            foi_refeicao_troca=False,
                            valor_debitado=Decimal("0.00"),
                            saldo_anterior_snapshot=saldo_ant,
                            saldo_posterior_snapshot=saldo_ant,
                            cardapio_id=c_id,
                            calorias_consumidas=Decimal("0.00"),
                            cardapio_snapshot=None,
                        ))
                        continue

                    # Estudante Ativo: Checagem Financeira para Pagantes
                    if not is_isento:
                        if st.saldo < preco:
                            # 15% de chance de barrar por saldo antes de recarregar
                            if random.random() < 0.15:
                                buffer_logs.append(LogAcessoBandejao(
                                    data_hora=acesso_dt,
                                    data_referencia=curr_date,
                                    matricula_lida=st.matricula,
                                    estudante_id=st.pk,
                                    nome_estudante_snapshot=st.nome_completo,
                                    categoria_estudante_snapshot=st.categoria,
                                    ponto_entrada=ponto,
                                    operador=operador,
                                    tipo_refeicao=turno,
                                    acesso_liberado=False,
                                    codigo_decisao=MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE,
                                    mensagem_decisao=f"Negado: Saldo insuficiente (R$ {st.saldo:.2f}).",
                                    numero_entrada_no_turno=0,
                                    foi_refeicao_troca=False,
                                    valor_debitado=Decimal("0.00"),
                                    saldo_anterior_snapshot=saldo_ant,
                                    saldo_posterior_snapshot=saldo_ant,
                                    cardapio_id=c_id,
                                    calorias_consumidas=Decimal("0.00"),
                                    cardapio_snapshot=None,
                                ))

                            # Recarga de créditos na Central / PIX
                            recarga_val = Decimal(str(random.choice([15.00, 20.00, 30.00, 50.00])))
                            novo_saldo_rec = st.saldo + recarga_val
                            recarga_dt = acesso_dt - timedelta(minutes=random.randint(5, 30))

                            buffer_transacoes.append(TransacaoFinanceira(
                                estudante_id=st.pk,
                                tipo=TipoTransacao.RECARGA,
                                valor=recarga_val,
                                saldo_anterior=st.saldo,
                                saldo_posterior=novo_saldo_rec,
                                codigo_documento=f"PIX-{curr_date:%Y%m%d}-{random.randint(100000, 999999)}",
                                operador=operador,
                                criado_em=recarga_dt,
                            ))
                            st.saldo = novo_saldo_rec
                            saldo_ant = novo_saldo_rec

                    # Liberação Regular
                    val_deb = Decimal("0.00") if is_isento else preco
                    saldo_pos = st.saldo - val_deb
                    st.saldo = saldo_pos

                    # Contabilização analítica
                    contadores_dia[turno]["checkins"] += 1
                    if is_isento:
                        contadores_dia[turno]["bolsistas"] += 1
                    else:
                        contadores_dia[turno]["pagantes"] += 1

                    # Log de Acesso Liberado
                    log_liberado = LogAcessoBandejao(
                        data_hora=acesso_dt,
                        data_referencia=curr_date,
                        matricula_lida=st.matricula,
                        estudante_id=st.pk,
                        nome_estudante_snapshot=st.nome_completo,
                        categoria_estudante_snapshot=st.categoria,
                        ponto_entrada=ponto,
                        operador=operador,
                        tipo_refeicao=turno,
                        acesso_liberado=True,
                        codigo_decisao=MotivoDecisaoAcesso.LIBERADO_REGULAR,
                        mensagem_decisao="Acesso Liberado (1ª Entrada do Turno).",
                        numero_entrada_no_turno=1,
                        foi_refeicao_troca=False,
                        valor_debitado=val_deb,
                        saldo_anterior_snapshot=saldo_ant,
                        saldo_posterior_snapshot=saldo_pos,
                        cardapio_id=c_id,
                        calorias_consumidas=c_kcal,
                        cardapio_snapshot=c_snap,
                    )
                    buffer_logs.append(log_liberado)

                    # Se pagante, gera transação financeira de débito
                    if not is_isento and val_deb > Decimal("0.00"):
                        buffer_transacoes.append(TransacaoFinanceira(
                            estudante_id=st.pk,
                            tipo=TipoTransacao.DEBITO_REFEICAO,
                            valor=val_deb,
                            saldo_anterior=saldo_ant,
                            saldo_posterior=saldo_pos,
                            codigo_documento="",
                            operador=operador,
                            criado_em=acesso_dt,
                        ))

                    # Evento Raro: Tentativa de 2ª Refeição (Troca ou Abuso)
                    if turno == TipoRefeicao.ALMOCO and random.random() < 0.018:
                        dt_segunda = acesso_dt + timedelta(minutes=random.randint(10, 45))
                        if st.permite_dois_almocos_por_janta:
                            # 2º Almoço Autorizado
                            val_deb2 = Decimal("0.00") if is_isento else preco
                            saldo_ant2 = st.saldo
                            saldo_pos2 = st.saldo - val_deb2
                            st.saldo = saldo_pos2

                            buffer_logs.append(LogAcessoBandejao(
                                data_hora=dt_segunda,
                                data_referencia=curr_date,
                                matricula_lida=st.matricula,
                                estudante_id=st.pk,
                                nome_estudante_snapshot=st.nome_completo,
                                categoria_estudante_snapshot=st.categoria,
                                ponto_entrada=ponto,
                                operador=operador,
                                tipo_refeicao=turno,
                                acesso_liberado=True,
                                codigo_decisao=MotivoDecisaoAcesso.LIBERADO_TROCA_2_ALMOCOS,
                                mensagem_decisao="Acesso Liberado (2º Almoço - Troca pelo Jantar).",
                                numero_entrada_no_turno=2,
                                foi_refeicao_troca=True,
                                tipo_troca=TipoTrocaRefeicao.DOIS_ALMOCOS_SEM_JANTA_HOJE,
                                valor_debitado=val_deb2,
                                saldo_anterior_snapshot=saldo_ant2,
                                saldo_posterior_snapshot=saldo_pos2,
                                cardapio_id=c_id,
                                calorias_consumidas=c_kcal,
                                cardapio_snapshot=c_snap,
                            ))
                            contadores_dia[turno]["checkins"] += 1
                        else:
                            # 2º Almoço Negado
                            buffer_logs.append(LogAcessoBandejao(
                                data_hora=dt_segunda,
                                data_referencia=curr_date,
                                matricula_lida=st.matricula,
                                estudante_id=st.pk,
                                nome_estudante_snapshot=st.nome_completo,
                                categoria_estudante_snapshot=st.categoria,
                                ponto_entrada=ponto,
                                operador=operador,
                                tipo_refeicao=turno,
                                acesso_liberado=False,
                                codigo_decisao=MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_SEM_PERMISSAO_TROCA,
                                mensagem_decisao="Negado: Limite atingido e sem autorização de troca.",
                                numero_entrada_no_turno=0,
                                foi_refeicao_troca=False,
                                valor_debitado=Decimal("0.00"),
                                saldo_anterior_snapshot=st.saldo,
                                saldo_posterior_snapshot=st.saldo,
                                cardapio_id=c_id,
                                calorias_consumidas=Decimal("0.00"),
                                cardapio_snapshot=None,
                            ))

            # Consolidação do Data Mart para o dia
            for turno, c_info in contadores_dia.items():
                cardapio = cardapios_map.get((curr_date, turno))
                t_check = c_info["checkins"]
                t_bols = c_info["bolsistas"]
                t_pag = c_info["pagantes"]
                desperdicio = round(Decimal(str(t_check)) * Decimal(str(random.uniform(0.030, 0.045))), 2)

                metricas_consolidadas.append(MetricaConsumoRefeicao(
                    data_refeicao=curr_date,
                    tipo_refeicao=turno,
                    cardapio_id=cardapio.id if cardapio else None,
                    hash_cardapio=hashes_cache.get(cardapio.id, "") if cardapio else "",
                    categoria_proteina_principal=proteina_cat_cache.get(cardapio.id, "") if cardapio else "",
                    total_checkins=t_check,
                    total_bolsistas=t_bols,
                    total_pagantes=t_pag,
                    desperdicio_total_kg=desperdicio,
                ))

            # Despejo em lotes no SQLite para preservar memória e máxima performance
            if len(buffer_logs) >= batch_size:
                with transaction.atomic():
                    LogAcessoBandejao.objects.bulk_create(buffer_logs, batch_size=batch_size)
                    TransacaoFinanceira.objects.bulk_create(buffer_transacoes, batch_size=batch_size)
                total_logs_inseridos += len(buffer_logs)
                total_transacoes_inseridas += len(buffer_transacoes)
                buffer_logs.clear()
                buffer_transacoes.clear()

            # Feedback de progresso a cada 10 dias
            if dia_idx % 10 == 0 or dia_idx == dias_totais:
                pct = (dia_idx / dias_totais) * 100
                t_decorrido = time.time() - t_inicio_simulacao
                logs_acumulados = total_logs_inseridos + len(buffer_logs)
                velocidade = logs_acumulados / max(1.0, t_decorrido)
                print(
                    f"    [{dia_idx:3d}/{dias_totais:3d}] ({pct:5.1f}%) | "
                    f"Data: {curr_date} | Logs: {logs_acumulados:8,d} | "
                    f"Velocidade: {velocidade:6.0f} logs/s | Tempo: {t_decorrido:4.1f}s"
                )

            curr_date += timedelta(days=1)

        # Despejo final dos buffers remanescentes
        if buffer_logs or buffer_transacoes:
            with transaction.atomic():
                if buffer_logs:
                    LogAcessoBandejao.objects.bulk_create(buffer_logs, batch_size=batch_size)
                    total_logs_inseridos += len(buffer_logs)
                    buffer_logs.clear()
                if buffer_transacoes:
                    TransacaoFinanceira.objects.bulk_create(buffer_transacoes, batch_size=batch_size)
                    total_transacoes_inseridas += len(buffer_transacoes)
                    buffer_transacoes.clear()

        # Inserção das Métricas Analíticas
        print("\n -> Gravando rollup analítico de Métricas Consolidadas (Data Mart)...")
        # Remove métricas antigas no período para evitar duplicação de constraints
        MetricaConsumoRefeicao.objects.filter(data_refeicao__range=[data_inicio, data_fim]).delete()
        MetricaConsumoRefeicao.objects.bulk_create(metricas_consolidadas, batch_size=1000)

        # Sincronização dos saldos finais dos estudantes no banco
        print(" -> Sincronizando saldos finais dos 10.000 estudantes no banco de dados...")
        estudantes_para_update = [
            Estudante(id=st.pk, saldo=st.saldo)
            for st in estudantes
        ]
        Estudante.objects.bulk_update(estudantes_para_update, ["saldo"], batch_size=batch_size)

    finally:
        # Restaura a propriedade original do campo criado_em
        tf_criado_em_field.auto_now_add = True

    t_total = time.time() - t_inicio_simulacao
    print(f"\n -> Simulação concluída com sucesso em {t_total:.2f} segundos!")
    print(f"    * Logs de Acesso criados: {total_logs_inseridos:,}")
    print(f"    * Transações Financeiras criadas: {total_transacoes_inseridas:,}")
    print(f"    * Métricas Consolidadas no Data Mart: {len(metricas_consolidadas):,}")


# ------------------------------------------------------------------------------
# 9. EXECUÇÃO PRINCIPAL E INTERFACE CLI
# ------------------------------------------------------------------------------
def run_lotear_database(
    total_alunos: int = 10000,
    meses_historico: int = 4,
    data_fim_str: Optional[str] = None,
    limpar_anteriores: bool = False,
    batch_size: int = 2500,
):
    """Orquestrador do processo completo de loteamento da base de dados."""
    t_global_ini = time.time()
    print("=" * 80)
    print(" SISTEMA BANDEX - POVOAMENTO MASSIVO E HISTÓRICO ANALÍTICO")
    print("=" * 80)
    print(f"Meta de Estudantes : {total_alunos:,}")
    print(f"Histórico Requerido: {meses_historico} meses de utilização diária")

    if data_fim_str:
        data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
    else:
        data_fim = timezone.localtime(timezone.now()).date()

    dias_atras = int(meses_historico * 30.5)
    data_inicio = data_fim - timedelta(days=dias_atras)
    print(f"Intervalo Temporal : {data_inicio} até {data_fim} ({(data_fim - data_inicio).days + 1} dias)")
    print("=" * 80)

    otimizar_conexao_sqlite()

    try:
        if limpar_anteriores:
            print("\n[!] Flag --limpar-anteriores ativada (dev): limpando dados anteriores...")
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(f"DELETE FROM {TransacaoFinanceira._meta.db_table};")
                    cursor.execute(f"DELETE FROM {LogAcessoBandejao._meta.db_table};")
                MetricaConsumoRefeicao.objects.all().delete()
            print(" -> Limpeza realizada com sucesso.")

        # Passo 1: Infraestrutura (Catracas e Operador)
        pontos, operador = preparar_pontos_e_operadores()

        # Passo 2: Estudantes (~10.000)
        estudantes = gerar_estudantes_massivos(meta_total=total_alunos, batch_size=batch_size)

        # Passo 3: Cardápios Históricos
        cardapios_map = assegurar_cardapios_periodo(data_inicio, data_fim)

        # Passo 4: Calendário Acadêmico
        assegurar_calendario_academico(data_inicio, data_fim)

        # Passo 5: Histórico de Acessos e Transações Diárias
        simular_historico_acessos(
            estudantes=estudantes,
            cardapios_map=cardapios_map,
            pontos=pontos,
            operador=operador,
            data_inicio=data_inicio,
            data_fim=data_fim,
            batch_size=batch_size,
        )

        t_global = time.time() - t_global_ini
        print("\n" + "=" * 80)
        print(" RELATÓRIO FINAL DE POVOAMENTO DA BASE DE DADOS")
        print("=" * 80)
        print(f" -> Total de Estudantes no Sistema  : {Estudante.objects.count():,}")
        print(f" -> Total de Cardápios Cadastrados : {CardapioRefeicao.objects.count():,}")
        print(f" -> Total de Logs de Acesso         : {LogAcessoBandejao.objects.count():,}")
        print(f" -> Total de Transações Financeiras : {TransacaoFinanceira.objects.count():,}")
        print(f" -> Total de Métricas Consolidadas  : {MetricaConsumoRefeicao.objects.count():,}")
        print(f" -> Tempo Total de Execução         : {t_global:.2f} segundos ({t_global/60:.2f} min)")
        print("=" * 80)
        print(" [OK] Database loteada com sucesso absoluto! Pronta para BI, IA e Demonstrações.")
        print("=" * 80)

    finally:
        restaurar_conexao_sqlite()



class Command(BaseCommand):
    help = "Popula o banco de dados com ~10.000 estudantes e 4 meses de histórico diário de acessos e transações."

    def add_arguments(self, parser):
        parser.add_argument("--alunos", type=int, default=10000, help="Quantidade alvo de estudantes (padrão: 10000)")
        parser.add_argument("--meses", type=int, default=4, help="Meses de histórico de utilização (padrão: 4)")
        parser.add_argument("--data-fim", type=str, default=None, help="Data final no formato YYYY-MM-DD")
        parser.add_argument("--limpar-anteriores", action="store_true", help="Limpa logs e transações existentes antes de rodar")
        parser.add_argument("--batch-size", type=int, default=2500, help="Tamanho dos lotes de bulk_create (padrão: 2500)")

    def handle(self, *args, **options):
        if not (settings.DEBUG or getattr(settings, "TESTING", False)):
            raise CommandError("O comando lotear_database é restrito ao ambiente de desenvolvimento/testes.")

        run_lotear_database(
            total_alunos=options["alunos"],
            meses_historico=options["meses"],
            data_fim_str=options["data_fim"],
            limpar_anteriores=options["limpar_anteriores"],
            batch_size=options["batch_size"],
        )
