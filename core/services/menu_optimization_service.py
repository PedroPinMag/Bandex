import logging
import time
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from scipy.optimize import Bounds, LinearConstraint, milp

from core.constants import TipoComponenteCardapio, TipoRefeicao
from core.models import (
    CardapioRefeicao,
    ComponenteCardapio,
    MetricaConsumoRefeicao,
)
from core.services.demand_forecasting_service import DemandForecastingService
from core.services.menu_service import MenuService

logger = logging.getLogger(__name__)

DIAS_SEMANA_PT = {
    0: "Segunda-feira",
    1: "Terça-feira",
    2: "Quarta-feira",
    3: "Quinta-feira",
    4: "Sexta-feira",
    5: "Sábado",
    6: "Domingo",
}


class MenuOptimizationSolver:
    """
    Motor Prescritivo MILP (Mixed Integer Linear Programming) para Otimização de Cardápios (Fase 4).
    Utiliza o solver de alta performance HiGHS (integrado ao SciPy) para resolver a grade de
    refeições do Restaurante Universitário, garantindo:
      1. Unicidade de composição por categoria (proteína, vegano, guarnição, acompanhamentos, saladas, bebidas, sobremesas);
      2. Monotonia de proteínas (cooldown mínimo de N dias entre repetições do mesmo prato);
      3. Diversidade culinária (evita métodos pesados repetidos em dias consecutivos, ex: frituras);
      4. Diretrizes nutricionais de calorias (PNAE/FNDE);
      5. Teto orçamentário per capita por refeição;
      6. Integração imediata com Machine Learning (P50/P85 do DemandForecastingService).
    """

    def __init__(
        self,
        data_inicio: date,
        data_fim: Optional[date] = None,
        dias: int = 7,
        turnos: Optional[List[str]] = None,
        apenas_dias_uteis: bool = False,
        kcal_min: float = 750.0,
        kcal_max: float = 1200.0,
        custo_max_per_capita: Optional[float] = 16.0,
        cooldown_proteina_dias: int = 4,
        evitar_cocao_consecutiva: bool = True,
        peso_aceitabilidade: float = 1.0,
        peso_custo: float = 0.4,
        peso_variedade: float = 0.6,
    ):
        self.data_inicio = data_inicio
        if data_fim:
            self.data_fim = data_fim
        else:
            self.data_fim = data_inicio + timedelta(days=max(1, dias) - 1)

        self.turnos = turnos or [TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR]
        self.apenas_dias_uteis = apenas_dias_uteis
        self.kcal_min = float(kcal_min)
        self.kcal_max = float(kcal_max)
        self.custo_max_per_capita = float(custo_max_per_capita) if custo_max_per_capita else None
        self.cooldown_proteina_dias = max(1, int(cooldown_proteina_dias))
        self.evitar_cocao_consecutiva = evitar_cocao_consecutiva

        self.peso_aceitabilidade = peso_aceitabilidade
        self.peso_custo = peso_custo
        self.peso_variedade = peso_variedade

        # Gera os slots (turno em data específica)
        self.slots = self._gerar_slots()

    def _gerar_slots(self) -> List[Dict[str, Any]]:
        slots = []
        curr = self.data_inicio
        slot_idx = 0
        while curr <= self.data_fim:
            if self.apenas_dias_uteis and curr.weekday() >= 5:
                curr += timedelta(days=1)
                continue

            for turno in self.turnos:
                slots.append({
                    "slot_idx": slot_idx,
                    "data": curr,
                    "dia_semana_num": curr.weekday(),
                    "dia_semana_nome": DIAS_SEMANA_PT.get(curr.weekday(), ""),
                    "tipo_refeicao": turno,
                    "tipo_refeicao_display": "Almoço" if turno == TipoRefeicao.ALMOCO else ("Jantar" if turno == TipoRefeicao.JANTAR else "Café"),
                })
                slot_idx += 1
            curr += timedelta(days=1)
        return slots

    def _carregar_componentes_e_metricas(self) -> Tuple[List[ComponenteCardapio], Dict[str, List[int]], np.ndarray, np.ndarray, np.ndarray]:
        """
        Carrega componentes culinários ativos, calcula custos per capita da FTP e
        gera notas de aceitabilidade histórica e bônus de variedade.
        """
        componentes = list(
            ComponenteCardapio.objects.filter(ativo=True)
            .prefetch_related("itens_ficha_tecnica__insumo")
            .order_by("tipo", "nome")
        )

        n_comp = len(componentes)
        indices_por_tipo = {
            TipoComponenteCardapio.PROTEINA: [],
            TipoComponenteCardapio.VEGANO: [],
            TipoComponenteCardapio.GUARNICAO: [],
            TipoComponenteCardapio.ACOMPANHAMENTO: [],
            TipoComponenteCardapio.SALADA: [],
            TipoComponenteCardapio.BEBIDA: [],
            TipoComponenteCardapio.FRUTA: [],
        }

        custos = np.zeros(n_comp, dtype=float)
        kcals = np.zeros(n_comp, dtype=float)
        scores_base = np.zeros(n_comp, dtype=float)

        # Média histórica por categoria proteica
        metricas_cat = dict(
            MetricaConsumoRefeicao.objects.exclude(categoria_proteina_principal="")
            .values_list("categoria_proteina_principal")
            .annotate(avg_checkins=F("total_checkins"))
            .order_by()[:100]
        )

        hoje = timezone.localtime(timezone.now()).date()

        for idx, comp in enumerate(componentes):
            tipo = comp.tipo
            if tipo in indices_por_tipo:
                indices_por_tipo[tipo].append(idx)

            kcals[idx] = float(comp.valor_energetico_kcal)

            # Cálculo de custo da porção baseado na Ficha Técnica (FTP)
            itens_ftp = list(comp.itens_ficha_tecnica.all())
            if itens_ftp:
                custo_total = sum(
                    float(item.quantidade_bruta_porcao) * float(item.insumo.custo_unitario)
                    for item in itens_ftp
                )
                custos[idx] = custo_total
            else:
                # Custo de fallback por categoria caso FTP não esteja preenchida
                defaults = {
                    TipoComponenteCardapio.PROTEINA: 3.50,
                    TipoComponenteCardapio.VEGANO: 1.20,
                    TipoComponenteCardapio.GUARNICAO: 1.00,
                    TipoComponenteCardapio.ACOMPANHAMENTO: 0.60,
                    TipoComponenteCardapio.SALADA: 0.50,
                    TipoComponenteCardapio.BEBIDA: 0.40,
                    TipoComponenteCardapio.FRUTA: 0.80,
                }
                custos[idx] = defaults.get(tipo, 0.50)

            # Score de aceitabilidade histórica (escala 0-100)
            score_aceit = 75.0
            if comp.categoria_proteica and comp.categoria_proteica in metricas_cat:
                score_aceit = 85.0
            elif comp.vezes_utilizado > 5:
                score_aceit = min(95.0, 70.0 + (comp.vezes_utilizado * 1.5))

            # Bônus de rotação e variedade (quanto mais tempo sem uso, maior o bônus)
            bonus_rotacao = 0.0
            if comp.ultima_utilizacao:
                dias_sem_uso = (hoje - comp.ultima_utilizacao).days
                bonus_rotacao = min(20.0, max(0.0, dias_sem_uso * 0.5))
            else:
                bonus_rotacao = 15.0

            scores_base[idx] = score_aceit + bonus_rotacao

        return componentes, indices_por_tipo, custos, kcals, scores_base

    def _obter_proteinas_em_cooldown_recente(self, componentes: List[ComponenteCardapio]) -> Dict[int, List[int]]:
        """
        Inspeciona os cardápios registrados recentemente no banco de dados
        para evitar que a nova grade repita proteínas servidas logo antes de data_inicio.
        Retorna mapeamento {slot_idx: [indices_componentes_bloqueados]}.
        """
        bloqueios: Dict[int, List[int]] = {s["slot_idx"]: [] for s in self.slots}
        limite_inferior = self.data_inicio - timedelta(days=self.cooldown_proteina_dias)

        cardapios_recentes = CardapioRefeicao.objects.filter(
            data_refeicao__gte=limite_inferior,
            data_refeicao__lt=self.data_inicio,
        ).select_related("proteina_principal")

        comp_to_idx = {c.pk: idx for idx, c in enumerate(componentes)}

        for cardapio in cardapios_recentes:
            prot_id = cardapio.proteina_principal_id
            if prot_id in comp_to_idx:
                comp_idx = comp_to_idx[prot_id]
                data_servida = cardapio.data_refeicao
                for slot in self.slots:
                    dias_diferenca = (slot["data"] - data_servida).days
                    if 0 < dias_diferenca < self.cooldown_proteina_dias:
                        bloqueios[slot["slot_idx"]].append(comp_idx)

        return bloqueios

    def otimizar(self) -> Dict[str, Any]:
        """
        Executa a formulação MILP e resolve o problema matemático com SciPy HiGHS.
        Retorna a grade sugerida com todas as métricas detalhadas e previsões de IA.
        """
        inicio_tempo = time.time()
        componentes, indices_por_tipo, custos, kcals, scores_base = self._carregar_componentes_e_metricas()

        n_slots = len(self.slots)
        n_comp = len(componentes)

        if n_slots == 0:
            return {
                "sucesso": False,
                "mensagem": "Nenhum dia/turno selecionado no intervalo de planejamento.",
                "slots": [],
            }

        # Validação de disponibilidade mínima de componentes
        if not indices_por_tipo[TipoComponenteCardapio.PROTEINA]:
            return {"sucesso": False, "mensagem": "Não há proteínas ativas cadastradas.", "slots": []}
        if not indices_por_tipo[TipoComponenteCardapio.VEGANO]:
            return {"sucesso": False, "mensagem": "Não há opções veganas ativas cadastradas.", "slots": []}
        if not indices_por_tipo[TipoComponenteCardapio.GUARNICAO]:
            return {"sucesso": False, "mensagem": "Não há guarnições ativas cadastradas.", "slots": []}

        n_vars = n_slots * n_comp

        def var_idx(s: int, c: int) -> int:
            return s * n_comp + c

        # -------------------------------------------------------------
        # 1. FUNÇÃO OBJETIVO: Maximizar Z = ScoreAceitabilidade + Variedade - Custo
        # No SciPy milp minimizamos c^T x, portanto coef = -(Score - peso_custo * Custo)
        # -------------------------------------------------------------
        c_obj = np.zeros(n_vars, dtype=float)
        for s in range(n_slots):
            for c in range(n_comp):
                v_idx = var_idx(s, c)
                obj_val = (
                    self.peso_aceitabilidade * scores_base[c]
                    - self.peso_custo * custos[c]
                )
                c_obj[v_idx] = -obj_val

        # -------------------------------------------------------------
        # 2. RESTRIÇÕES DO SISTEMA (Matriz A, vetores lhs e rhs)
        # -------------------------------------------------------------
        rows: List[np.ndarray] = []
        lhs: List[float] = []
        rhs: List[float] = []

        def adicionar_restricao(row_vector: np.ndarray, low: float, up: float):
            rows.append(row_vector)
            lhs.append(low)
            rhs.append(up)

        # Restrições de composição por turno
        idx_proteinas = indices_por_tipo[TipoComponenteCardapio.PROTEINA]
        idx_veganos = indices_por_tipo[TipoComponenteCardapio.VEGANO]
        idx_guarnicoes = indices_por_tipo[TipoComponenteCardapio.GUARNICAO]
        idx_acompanhamentos = indices_por_tipo[TipoComponenteCardapio.ACOMPANHAMENTO]
        idx_saladas = indices_por_tipo[TipoComponenteCardapio.SALADA]
        idx_bebidas = indices_por_tipo[TipoComponenteCardapio.BEBIDA]
        idx_frutas = indices_por_tipo[TipoComponenteCardapio.FRUTA]

        acomp_min = min(2, len(idx_acompanhamentos))
        acomp_max = min(3, len(idx_acompanhamentos))
        salada_min = min(2, len(idx_saladas))
        salada_max = min(3, len(idx_saladas))

        for s in range(n_slots):
            # Exatamente 1 proteína principal
            r_prot = np.zeros(n_vars)
            for c in idx_proteinas:
                r_prot[var_idx(s, c)] = 1.0
            adicionar_restricao(r_prot, 1.0, 1.0)

            # Exatamente 1 opção vegana
            r_veg = np.zeros(n_vars)
            for c in idx_veganos:
                r_veg[var_idx(s, c)] = 1.0
            adicionar_restricao(r_veg, 1.0, 1.0)

            # Exatamente 1 guarnição
            r_guarn = np.zeros(n_vars)
            for c in idx_guarnicoes:
                r_guarn[var_idx(s, c)] = 1.0
            adicionar_restricao(r_guarn, 1.0, 1.0)

            # Acompanhamentos (entre 2 e 3)
            if idx_acompanhamentos:
                r_acomp = np.zeros(n_vars)
                for c in idx_acompanhamentos:
                    r_acomp[var_idx(s, c)] = 1.0
                adicionar_restricao(r_acomp, float(acomp_min), float(acomp_max))

            # Saladas (entre 2 e 3)
            if idx_saladas:
                r_sal = np.zeros(n_vars)
                for c in idx_saladas:
                    r_sal[var_idx(s, c)] = 1.0
                adicionar_restricao(r_sal, float(salada_min), float(salada_max))

            # Exatamente 1 bebida (se disponível)
            if idx_bebidas:
                r_beb = np.zeros(n_vars)
                for c in idx_bebidas:
                    r_beb[var_idx(s, c)] = 1.0
                adicionar_restricao(r_beb, 1.0, 1.0)

            # Exatamente 1 fruta/sobremesa (se disponível)
            if idx_frutas:
                r_fruta = np.zeros(n_vars)
                for c in idx_frutas:
                    r_fruta[var_idx(s, c)] = 1.0
                adicionar_restricao(r_fruta, 1.0, 1.0)

        # -------------------------------------------------------------
        # Restrições de Monotonia (Cooldown de Proteínas)
        # -------------------------------------------------------------
        for c in idx_proteinas:
            for s1 in range(n_slots):
                d1 = self.slots[s1]["data"]
                for s2 in range(s1 + 1, n_slots):
                    d2 = self.slots[s2]["data"]
                    dias_diff = (d2 - d1).days

                    # Se for no mesmo dia (ex: almoço e jantar) ou dentro do cooldown
                    if dias_diff < self.cooldown_proteina_dias:
                        r_cool = np.zeros(n_vars)
                        r_cool[var_idx(s1, c)] = 1.0
                        r_cool[var_idx(s2, c)] = 1.0
                        adicionar_restricao(r_cool, 0.0, 1.0)

        # Bloqueio de proteínas servidas nos dias imediatamente anteriores
        bloqueios_anteriores = self._obter_proteinas_em_cooldown_recente(componentes)
        for s_idx, comp_indices in bloqueios_anteriores.items():
            for c in comp_indices:
                r_bloq = np.zeros(n_vars)
                r_bloq[var_idx(s_idx, c)] = 1.0
                adicionar_restricao(r_bloq, 0.0, 0.0)

        # -------------------------------------------------------------
        # Restrições de Diversidade Culinária (Método de Cocção)
        # Evita métodos pesados repetidos em dias consecutivos (ex: Fritura)
        # -------------------------------------------------------------
        if self.evitar_cocao_consecutiva:
            metodos_pesados = ["frito", "empanado"]
            idx_fritos = [
                idx for idx in idx_proteinas
                if any(m in componentes[idx].metodo_cocao.lower() or m in componentes[idx].nome.lower() for m in metodos_pesados)
            ]
            if idx_fritos:
                for s1 in range(n_slots):
                    d1 = self.slots[s1]["data"]
                    for s2 in range(s1 + 1, n_slots):
                        d2 = self.slots[s2]["data"]
                        if (d2 - d1).days <= 1:
                            r_frito = np.zeros(n_vars)
                            for c in idx_fritos:
                                r_frito[var_idx(s1, c)] = 1.0
                                r_frito[var_idx(s2, c)] = 1.0
                            adicionar_restricao(r_frito, 0.0, 1.0)

        # -------------------------------------------------------------
        # Restrições Nutricionais (Calorias por Refeição)
        # Fórmula oficial Bandex: Média(Proteína + Vegano) + Guarnição + Acomp + Saladas + Bebidas + Fruta
        # -------------------------------------------------------------
        kcal_min_tolerante = max(600.0, self.kcal_min)
        kcal_max_tolerante = max(self.kcal_max, self.kcal_min + 150.0)

        for s in range(n_slots):
            r_kcal = np.zeros(n_vars)
            # Proteína e Vegano entram com peso 0.5 (pois o estudante consome apenas uma das opções proteicas)
            for c in idx_proteinas:
                r_kcal[var_idx(s, c)] = 0.5 * kcals[c]
            for c in idx_veganos:
                r_kcal[var_idx(s, c)] = 0.5 * kcals[c]
            for c in idx_guarnicoes:
                r_kcal[var_idx(s, c)] = kcals[c]
            for c in idx_acompanhamentos:
                r_kcal[var_idx(s, c)] = kcals[c]
            for c in idx_saladas:
                r_kcal[var_idx(s, c)] = kcals[c]
            for c in idx_bebidas:
                r_kcal[var_idx(s, c)] = kcals[c]
            for c in idx_frutas:
                r_kcal[var_idx(s, c)] = kcals[c]

            adicionar_restricao(r_kcal, kcal_min_tolerante, kcal_max_tolerante)

        # -------------------------------------------------------------
        # Restrição Orçamentária (Custo per capita)
        # -------------------------------------------------------------
        if self.custo_max_per_capita:
            for s in range(n_slots):
                r_custo = np.zeros(n_vars)
                for c in idx_proteinas:
                    r_custo[var_idx(s, c)] = 0.5 * custos[c]
                for c in idx_veganos:
                    r_custo[var_idx(s, c)] = 0.5 * custos[c]
                for c in idx_guarnicoes:
                    r_custo[var_idx(s, c)] = custos[c]
                for c in idx_acompanhamentos:
                    r_custo[var_idx(s, c)] = custos[c]
                for c in idx_saladas:
                    r_custo[var_idx(s, c)] = custos[c]
                for c in idx_bebidas:
                    r_custo[var_idx(s, c)] = custos[c]
                for c in idx_frutas:
                    r_custo[var_idx(s, c)] = custos[c]

                adicionar_restricao(r_custo, 0.0, self.custo_max_per_capita)

        # Montagem das matrizes SciPy HiGHS
        A = np.array(rows)
        constraints = LinearConstraint(A, lhs, rhs)
        bounds = Bounds(0, 1)
        integrality = np.ones(n_vars, dtype=int)

        # Resolução MILP
        res = milp(c=c_obj, integrality=integrality, constraints=constraints, bounds=bounds)

        relaxado = False
        # Caso seja infactivível com restrições rígidas de kcal/custo, tenta relaxar limites em 15%
        if res.status != 0:
            logger.warning("Grade estrita inviável. Tentando relaxamento inteligente de tolerância calórica e de custo.")
            n_restricoes_base = len(rows) - (n_slots * 2 if self.custo_max_per_capita else n_slots)
            rows_relax = rows[:n_restricoes_base]
            lhs_relax = lhs[:n_restricoes_base]
            rhs_relax = rhs[:n_restricoes_base]

            for s in range(n_slots):
                r_kcal = np.zeros(n_vars)
                for c in idx_proteinas:
                    r_kcal[var_idx(s, c)] = 0.5 * kcals[c]
                for c in idx_veganos:
                    r_kcal[var_idx(s, c)] = 0.5 * kcals[c]
                for c in idx_guarnicoes:
                    r_kcal[var_idx(s, c)] = kcals[c]
                for c in idx_acompanhamentos:
                    r_kcal[var_idx(s, c)] = kcals[c]
                for c in idx_saladas:
                    r_kcal[var_idx(s, c)] = kcals[c]
                for c in idx_bebidas:
                    r_kcal[var_idx(s, c)] = kcals[c]
                for c in idx_frutas:
                    r_kcal[var_idx(s, c)] = kcals[c]

                rows_relax.append(r_kcal)
                lhs_relax.append(max(500.0, self.kcal_min * 0.85))
                rhs_relax.append(self.kcal_max * 1.25)

            if self.custo_max_per_capita:
                for s in range(n_slots):
                    r_custo = np.zeros(n_vars)
                    for c in idx_proteinas:
                        r_custo[var_idx(s, c)] = 0.5 * custos[c]
                    for c in idx_veganos:
                        r_custo[var_idx(s, c)] = 0.5 * custos[c]
                    for c in idx_guarnicoes:
                        r_custo[var_idx(s, c)] = custos[c]
                    for c in idx_acompanhamentos:
                        r_custo[var_idx(s, c)] = custos[c]
                    for c in idx_saladas:
                        r_custo[var_idx(s, c)] = custos[c]
                    for c in idx_bebidas:
                        r_custo[var_idx(s, c)] = custos[c]
                    for c in idx_frutas:
                        r_custo[var_idx(s, c)] = custos[c]

                    rows_relax.append(r_custo)
                    lhs_relax.append(0.0)
                    rhs_relax.append(self.custo_max_per_capita * 1.25)

            constraints_relax = LinearConstraint(np.array(rows_relax), lhs_relax, rhs_relax)
            res = milp(c=c_obj, integrality=integrality, constraints=constraints_relax, bounds=bounds)
            if res.status == 0:
                relaxado = True

        tempo_execucao = round(time.time() - inicio_tempo, 3)

        if res.status != 0:
            return {
                "sucesso": False,
                "mensagem": "Não foi possível encontrar uma grade viável com as restrições impostas. Tente diminuir o cooldown de proteínas ou aumentar a tolerância calórica.",
                "tempo_execucao_s": tempo_execucao,
                "slots": [],
            }

        # -------------------------------------------------------------
        # 3. PÓS-PROCESSAMENTO E INTEGRAÇÃO COM FORECASTING (IA FASE 3)
        # -------------------------------------------------------------
        solucao_x = np.round(res.x).astype(int)
        slots_resultado = []

        total_comensais_p50 = 0
        total_comensais_p85 = 0
        soma_kcals = 0.0
        soma_custos_porcao = 0.0
        contagem_categorias_proteina: Dict[str, int] = {}
        contagem_metodos_cocao: Dict[str, int] = {}

        cardapios_existentes = {
            (c.data_refeicao, c.tipo_refeicao): c
            for c in CardapioRefeicao.objects.filter(
                data_refeicao__gte=self.data_inicio,
                data_refeicao__lte=self.data_fim,
            )
        }

        for s in range(n_slots):
            slot_info = self.slots[s]
            d_refeicao = slot_info["data"]
            t_refeicao = slot_info["tipo_refeicao"]

            selecionados_idx = [c for c in range(n_comp) if solucao_x[var_idx(s, c)] == 1]
            itens_selecionados = [componentes[i] for i in selecionados_idx]

            prot_obj = next((item for item in itens_selecionados if item.tipo == TipoComponenteCardapio.PROTEINA), None)
            veg_obj = next((item for item in itens_selecionados if item.tipo == TipoComponenteCardapio.VEGANO), None)
            guarn_obj = next((item for item in itens_selecionados if item.tipo == TipoComponenteCardapio.GUARNICAO), None)
            acomp_objs = [item for item in itens_selecionados if item.tipo == TipoComponenteCardapio.ACOMPANHAMENTO]
            salada_objs = [item for item in itens_selecionados if item.tipo == TipoComponenteCardapio.SALADA]
            bebida_obj = next((item for item in itens_selecionados if item.tipo == TipoComponenteCardapio.BEBIDA), None)
            fruta_obj = next((item for item in itens_selecionados if item.tipo == TipoComponenteCardapio.FRUTA), None)

            # Cálculo de calorias totais com fórmula oficial
            kcal_total = float(MenuService.calcular_calorias(
                proteina_kcal=prot_obj.valor_energetico_kcal if prot_obj else Decimal("0.00"),
                vegano_kcal=veg_obj.valor_energetico_kcal if veg_obj else Decimal("0.00"),
                guarnicao_kcal=guarn_obj.valor_energetico_kcal if guarn_obj else Decimal("0.00"),
                acompanhamentos_kcal_list=[a.valor_energetico_kcal for a in acomp_objs],
                saladas_kcal_list=[s.valor_energetico_kcal for s in salada_objs],
                bebida_kcal=bebida_obj.valor_energetico_kcal if bebida_obj else Decimal("0.00"),
                fruta_kcal=fruta_obj.valor_energetico_kcal if fruta_obj else Decimal("0.00"),
            ))

            # Custo per capita estimado da refeição
            custo_prot = float(custos[componentes.index(prot_obj)]) if prot_obj else 0.0
            custo_veg = float(custos[componentes.index(veg_obj)]) if veg_obj else 0.0
            custo_guarn = float(custos[componentes.index(guarn_obj)]) if guarn_obj else 0.0
            custo_acomp = sum(float(custos[componentes.index(a)]) for a in acomp_objs)
            custo_sal = sum(float(custos[componentes.index(s)]) for s in salada_objs)
            custo_beb = float(custos[componentes.index(bebida_obj)]) if bebida_obj else 0.0
            custo_fruta = float(custos[componentes.index(fruta_obj)]) if fruta_obj else 0.0

            custo_porcao_total = round((0.5 * custo_prot) + (0.5 * custo_veg) + custo_guarn + custo_acomp + custo_sal + custo_beb + custo_fruta, 2)

            # Previsão da Demanda pela IA (Fase 3)
            cat_proteina = prot_obj.categoria_proteica if prot_obj and prot_obj.categoria_proteica else "Bovina"
            previsao = DemandForecastingService.prever_demanda(
                data_refeicao=d_refeicao,
                tipo_refeicao=t_refeicao,
                categoria_proteina=cat_proteina,
            )

            p50 = previsao["presenca_prevista_p50"]
            p85 = previsao["presenca_prevista_p85"]

            total_comensais_p50 += p50
            total_comensais_p85 += p85
            soma_kcals += kcal_total
            soma_custos_porcao += custo_porcao_total

            cat_nome = cat_proteina or "Outras"
            contagem_categorias_proteina[cat_nome] = contagem_categorias_proteina.get(cat_nome, 0) + 1

            metodo_nome = (prot_obj.metodo_cocao if prot_obj and prot_obj.metodo_cocao else "Padrão").strip()
            contagem_metodos_cocao[metodo_nome] = contagem_metodos_cocao.get(metodo_nome, 0) + 1

            cardapio_existente = cardapios_existentes.get((d_refeicao, t_refeicao))

            def serializar_comp(c_inst: Optional[ComponenteCardapio]):
                if not c_inst:
                    return None
                c_idx = componentes.index(c_inst)
                return {
                    "id": c_inst.pk,
                    "nome": c_inst.nome,
                    "tipo": c_inst.tipo,
                    "tipo_display": c_inst.get_tipo_display(),
                    "categoria_proteica": c_inst.categoria_proteica or "",
                    "metodo_cocao": c_inst.metodo_cocao or "",
                    "kcal": float(c_inst.valor_energetico_kcal),
                    "custo_porcao": round(float(custos[c_idx]), 2),
                    "ingredientes": c_inst.ingredientes or "",
                }

            slot_payload = {
                "slot_idx": s,
                "data_refeicao": d_refeicao.isoformat(),
                "data_formatada": d_refeicao.strftime("%d/%m/%Y"),
                "dia_semana_nome": slot_info["dia_semana_nome"],
                "tipo_refeicao": str(t_refeicao),
                "tipo_refeicao_display": slot_info["tipo_refeicao_display"],
                "proteina_principal": serializar_comp(prot_obj),
                "opcao_vegana": serializar_comp(veg_obj),
                "guarnicao": serializar_comp(guarn_obj),
                "acompanhamentos": [serializar_comp(a) for a in acomp_objs],
                "saladas": [serializar_comp(sal) for sal in salada_objs],
                "bebida": serializar_comp(bebida_obj),
                "sobremesa": serializar_comp(fruta_obj),
                "calorias_totais": round(kcal_total, 2),
                "custo_estimado_porcao": custo_porcao_total,
                "demanda_prevista": {
                    "p50": p50,
                    "p85": p85,
                    "metodo": previsao.get("metodo_utilizado", "MACHINE_LEARNING"),
                },
                "custo_total_turno_p50": round(p50 * custo_porcao_total, 2),
                "custo_total_turno_p85": round(p85 * custo_porcao_total, 2),
                "ja_cadastrado": cardapio_existente is not None,
                "cardapio_existente_id": cardapio_existente.pk if cardapio_existente else None,
            }
            slots_resultado.append(slot_payload)

        media_kcal = round(soma_kcals / n_slots, 2) if n_slots > 0 else 0.0
        media_custo = round(soma_custos_porcao / n_slots, 2) if n_slots > 0 else 0.0

        return {
            "sucesso": True,
            "status_solver": "OTIMO_RELAXADO" if relaxado else "OTIMO_MILP",
            "mensagem": "Grade de cardápio otimizada com sucesso via MILP HiGHS!" if not relaxado else "Grade viabilizada com ampliação controlada de tolerância calórica e de custo.",
            "tempo_execucao_s": tempo_execucao,
            "total_slots": n_slots,
            "resumo": {
                "media_calorias": media_kcal,
                "media_custo_porcao": media_custo,
                "total_comensais_previstos_p50": total_comensais_p50,
                "total_comensais_previstos_p85": total_comensais_p85,
                "custo_total_estimado_p85": round(sum(s["custo_total_turno_p85"] for s in slots_resultado), 2),
                "distribuicao_proteinas": contagem_categorias_proteina,
                "distribuicao_metodos": contagem_metodos_cocao,
            },
            "slots": slots_resultado,
        }

    @classmethod
    @transaction.atomic
    def salvar_grade_aprovada(cls, slots_aprovados: List[Dict[str, Any]], sobrescrever_existentes: bool = True) -> Dict[str, Any]:
        """
        Persiste no banco de dados a grade de cardápios revisada e aprovada pelo nutricionista.
        Garante a atualização de vezes_utilizado e ultima_utilizacao dos componentes.
        """
        salvos = 0
        atualizados = 0
        ignorados = 0
        ids_afetados = []

        hoje = timezone.localtime(timezone.now()).date()

        for slot_data in slots_aprovados:
            data_refeicao = date.fromisoformat(slot_data["data_refeicao"])
            tipo_refeicao = slot_data["tipo_refeicao"]

            cardapio_existente = CardapioRefeicao.objects.filter(
                data_refeicao=data_refeicao,
                tipo_refeicao=tipo_refeicao,
            ).first()

            if cardapio_existente and not sobrescrever_existentes:
                ignorados += 1
                continue

            prot_id = slot_data["proteina_principal"]["id"]
            veg_id = slot_data["opcao_vegana"]["id"]
            guarn_id = slot_data["guarnicao"]["id"]
            acomp_ids = [a["id"] for a in slot_data.get("acompanhamentos", []) if a]
            salada_ids = [s["id"] for s in slot_data.get("saladas", []) if s]
            bebida_id = slot_data["bebida"]["id"] if slot_data.get("bebida") else None
            sobremesa_id = slot_data["sobremesa"]["id"] if slot_data.get("sobremesa") else None

            prot_obj = ComponenteCardapio.objects.get(pk=prot_id)
            veg_obj = ComponenteCardapio.objects.get(pk=veg_id)
            guarn_obj = ComponenteCardapio.objects.get(pk=guarn_id)
            acompanhamentos = list(ComponenteCardapio.objects.filter(pk__in=acomp_ids))
            saladas = list(ComponenteCardapio.objects.filter(pk__in=salada_ids))
            bebida_obj = ComponenteCardapio.objects.filter(pk=bebida_id).first() if bebida_id else None
            fruta_obj = ComponenteCardapio.objects.filter(pk=sobremesa_id).first() if sobremesa_id else None

            cardapio = MenuService.salvar_ou_atualizar_cardapio(
                data_refeicao=data_refeicao,
                tipo_refeicao=tipo_refeicao,
                proteina_principal=prot_obj,
                opcao_vegana=veg_obj,
                guarnicao=guarn_obj,
                acompanhamentos=acompanhamentos,
                saladas=saladas,
                bebida=bebida_obj,
                fruta=fruta_obj,
            )

            # Atualiza histórico de utilização nos componentes participantes
            todos_componentes_ids = [prot_id, veg_id, guarn_id] + acomp_ids + salada_ids
            if bebida_id:
                todos_componentes_ids.append(bebida_id)
            if sobremesa_id:
                todos_componentes_ids.append(sobremesa_id)

            ComponenteCardapio.objects.filter(pk__in=todos_componentes_ids).update(
                vezes_utilizado=F("vezes_utilizado") + 1,
                ultima_utilizacao=data_refeicao,
            )

            if cardapio_existente:
                atualizados += 1
            else:
                salvos += 1
            ids_afetados.append(cardapio.pk)

        return {
            "sucesso": True,
            "salvos": salvos,
            "atualizados": atualizados,
            "ignorados": ignorados,
            "total_processados": len(slots_aprovados),
            "cardapio_ids": ids_afetados,
        }
