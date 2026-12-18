import hashlib
import random
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from core.constants import TipoRefeicao, CategoriaEstudante, TipoComponenteCardapio
from core.models import (
    CardapioRefeicao,
    ComponenteCardapio,
    LogAcessoBandejao,
    MetricaConsumoRefeicao,
    CalendarioAcademico,
)


class ConsumoAnalyticsService:
    """
    Serviço do Data Mart analítico para consolidação e rollup de consumos de refeições.
    Elimina a necessidade de full scans na tabela transacional de catracas durante
    as inferências da Inteligência Artificial.
    """

    @staticmethod
    def gerar_hash_cardapio(cardapio: CardapioRefeicao) -> str:
        """
        Gera um hash SHA-256 canônico e determinístico da composição do cardápio.
        Permite buscar instantaneamente todas as ocorrências históricas com a mesma
        composição de pratos.
        """
        if not cardapio:
            return ""

        partes = [
            f"p1:{cardapio.proteina_principal_id}",
            f"p2:{cardapio.proteina_secundaria_id or 'none'}",
            f"veg:{cardapio.opcao_vegana_id}",
            f"guarn:{cardapio.guarnicao_id}",
            "acomp:" + ",".join(str(i) for i in sorted(cardapio.acompanhamentos.values_list("id", flat=True))),
            "sal:" + ",".join(str(i) for i in sorted(cardapio.saladas.values_list("id", flat=True))),
            "beb:" + ",".join(str(i) for i in sorted(cardapio.bebidas.values_list("id", flat=True))),
            "sob:" + ",".join(str(i) for i in sorted(cardapio.sobremesas.values_list("id", flat=True))),
        ]
        assinatura = "|".join(partes)
        return hashlib.sha256(assinatura.encode("utf-8")).hexdigest()

    @classmethod
    @transaction.atomic
    def consolidar_turno(
        cls,
        data_refeicao: date,
        tipo_refeicao: str,
        desperdicio_kg: Optional[Decimal] = None,
    ) -> MetricaConsumoRefeicao:
        """
        Consolida o consumo de um turno específico na tabela analítica MetricaConsumoRefeicao.
        Lê os registros do LogAcessoBandejao e do CardapioRefeicao correspondente.
        """
        agg = LogAcessoBandejao.objects.filter(
            data_referencia=data_refeicao,
            tipo_refeicao=tipo_refeicao,
            acesso_liberado=True,
            estorno__isnull=True,
        ).aggregate(
            total_checkins=Count("id"),
            total_bolsistas=Count(
                "id",
                filter=Q(
                    categoria_estudante_snapshot__in=[
                        CategoriaEstudante.BOLSISTA,
                        CategoriaEstudante.ALOJADO,
                    ]
                ),
            ),
        )

        total_checkins = agg["total_checkins"] or 0
        total_bolsistas = agg["total_bolsistas"] or 0
        total_pagantes = max(0, total_checkins - total_bolsistas)

        # Cardápio do turno
        cardapio = (
            CardapioRefeicao.objects.select_related("proteina_principal")
            .filter(data_refeicao=data_refeicao, tipo_refeicao=tipo_refeicao)
            .first()
        )

        hash_cardapio = cls.gerar_hash_cardapio(cardapio) if cardapio else ""
        cat_proteina = ""
        if cardapio and cardapio.proteina_principal:
            cat_proteina = cardapio.proteina_principal.categoria_proteica or cardapio.proteina_principal.nome

        existente = MetricaConsumoRefeicao.objects.filter(
            data_refeicao=data_refeicao,
            tipo_refeicao=tipo_refeicao,
        ).first()

        # Preserva desperdício real já medido se não foi passado novo valor explícito
        if desperdicio_kg is not None:
            desperdicio_calc = desperdicio_kg
        elif existente and existente.desperdicio_total_kg and existente.desperdicio_total_kg > Decimal("0.00"):
            desperdicio_calc = existente.desperdicio_total_kg
        else:
            desperdicio_calc = round(Decimal(str(total_checkins)) * Decimal("0.035"), 2)

        metrica, _ = MetricaConsumoRefeicao.objects.update_or_create(
            data_refeicao=data_refeicao,
            tipo_refeicao=tipo_refeicao,
            defaults={
                "cardapio": cardapio,
                "hash_cardapio": hash_cardapio,
                "categoria_proteina_principal": cat_proteina,
                "total_checkins": total_checkins,
                "total_bolsistas": total_bolsistas,
                "total_pagantes": total_pagantes,
                "desperdicio_total_kg": desperdicio_calc,
            },
        )
        return metrica

    @classmethod
    def backfill_logs_existentes(cls) -> int:
        """
        Executa a consolidação retroativa para todos os dias e turnos com logs em LogAcessoBandejao.
        """
        pares = (
            LogAcessoBandejao.objects.filter(acesso_liberado=True)
            .values_list("data_referencia", "tipo_refeicao")
            .distinct()
        )
        consolidados = 0
        for dt_ref, turno in pares:
            cls.consolidar_turno(dt_ref, turno)
            consolidados += 1
        return consolidados

    @classmethod
    def gerar_dataset_historico_completo(cls, data_inicio: date, data_fim: date) -> int:
        """
        Gera e consolida dados analíticos realistas no Data Mart para todo o período histórico
        indicado, cruzando rigorosamente com o Calendário Acadêmico e as preferências de pratos.
        Garante massa de dados para o treinamento do modelo de Machine Learning (Fase 3).
        """
        # Obter componentes para sorteio realista
        proteinas = list(ComponenteCardapio.objects.filter(tipo=TipoComponenteCardapio.PROTEINA, ativo=True))
        veganos = list(ComponenteCardapio.objects.filter(tipo=TipoComponenteCardapio.VEGANO, ativo=True))
        guarnicoes = list(ComponenteCardapio.objects.filter(tipo=TipoComponenteCardapio.GUARNICAO, ativo=True))
        acompanhamentos = list(ComponenteCardapio.objects.filter(tipo=TipoComponenteCardapio.ACOMPANHAMENTO, ativo=True))
        saladas = list(ComponenteCardapio.objects.filter(tipo=TipoComponenteCardapio.SALADA, ativo=True))
        bebidas = list(ComponenteCardapio.objects.filter(tipo=TipoComponenteCardapio.BEBIDA, ativo=True))
        sobremesas = list(ComponenteCardapio.objects.filter(tipo=TipoComponenteCardapio.FRUTA, ativo=True))

        if not proteinas or not veganos or not guarnicoes:
            return 0

        # Mapeamento do calendário acadêmico para o período
        calendario_dict = {
            c.data: c
            for c in CalendarioAcademico.objects.filter(data__range=(data_inicio, data_fim))
        }

        # Multiplicadores de atratividade por proteína
        fator_proteina_dict = {
            "Bovina": 1.15,
            "Aves (Frango)": 1.10,
            "Suína": 0.95,
            "Pescado": 0.88,
            "Ovos": 0.82,
        }

        total_gerados = 0
        cur_date = data_inicio

        while cur_date <= data_fim:
            cal_info = calendario_dict.get(cur_date)
            dia_sem = cur_date.weekday()  # 0=Segunda, 6=Domingo

            is_letivo = cal_info.is_letivo if cal_info else (dia_sem < 6)
            is_provas = cal_info.is_semana_provas if cal_info else False
            is_feriado = cal_info.is_feriado if cal_info else False
            is_recesso = cal_info.is_recesso if cal_info else False

            # Turnos servidos no dia
            turnos_do_dia = [TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR]
            if dia_sem < 5 and not is_feriado:
                turnos_do_dia.insert(0, TipoRefeicao.CAFE)

            for turno in turnos_do_dia:
                # Criar ou obter cardápio para o dia/turno
                cardapio = CardapioRefeicao.objects.filter(data_refeicao=cur_date, tipo_refeicao=turno).first()
                if not cardapio:
                    prot_escolhida = random.choice(proteinas)
                    veg_escolhida = random.choice(veganos)
                    guarn_escolhida = random.choice(guarnicoes)

                    cardapio = CardapioRefeicao.objects.create(
                        data_refeicao=cur_date,
                        tipo_refeicao=turno,
                        proteina_principal=prot_escolhida,
                        opcao_vegana=veg_escolhida,
                        guarnicao=guarn_escolhida,
                    )
                    cardapio.acompanhamentos.set(random.sample(acompanhamentos, min(2, len(acompanhamentos))))
                    cardapio.saladas.set(random.sample(saladas, min(2, len(saladas))))
                    if bebidas:
                        cardapio.bebidas.set([random.choice(bebidas)])
                    if sobremesas:
                        cardapio.sobremesas.set([random.choice(sobremesas)])
                    cardapio.calorias_totais = cardapio.calcular_calorias_totais()
                    cardapio.save(update_fields=["calorias_totais"])

                # Modelo estatístico de simulação de frequência do RU
                # Base de público por turno:
                if turno == TipoRefeicao.ALMOCO:
                    base_comensais = 2200
                elif turno == TipoRefeicao.JANTAR:
                    base_comensais = 1500
                else:  # CAFE
                    base_comensais = 650

                # Variação pelo dia da semana
                fator_dia = {
                    0: 0.98,  # Segunda
                    1: 1.05,  # Terça (pico)
                    2: 1.04,  # Quarta (pico)
                    3: 1.00,  # Quinta
                    4: 0.85,  # Sexta (alunos saem mais cedo)
                    5: 0.35,  # Sábado (reduzido)
                    6: 0.28,  # Domingo (apenas alojados e residentes)
                }.get(dia_sem, 1.0)

                # Fator de atratividade da proteína
                cat_prot = cardapio.proteina_principal.categoria_proteica or "Bovina"
                fator_prato = fator_proteina_dict.get(cat_prot, 1.0)

                # Fatores acadêmicos
                if is_feriado:
                    fator_academico = 0.20  # Apenas plantão de residentes
                elif is_recesso:
                    fator_academico = 0.25  # Pós-graduação e bolsistas no campus
                elif is_provas:
                    fator_academico = 1.20  # Pico de presença no campus para estudo
                elif not is_letivo:
                    fator_academico = 0.40
                else:
                    fator_academico = 1.00

                # Ruído gaussiano natural (+/- 4%)
                ruido = random.gauss(1.0, 0.04)

                checkins_calculados = int(base_comensais * fator_dia * fator_prato * fator_academico * ruido)
                checkins_calculados = max(30, checkins_calculados)

                # Breakdown bolsistas (30% a 35%) vs pagantes (65% a 70%)
                pct_bolsistas = random.uniform(0.30, 0.35) if is_letivo else random.uniform(0.70, 0.85)
                bolsistas = int(checkins_calculados * pct_bolsistas)
                pagantes = checkins_calculados - bolsistas

                desperdicio_kg = round(Decimal(str(checkins_calculados)) * Decimal(str(random.uniform(0.028, 0.042))), 2)

                hash_cardapio = cls.gerar_hash_cardapio(cardapio)

                MetricaConsumoRefeicao.objects.update_or_create(
                    data_refeicao=cur_date,
                    tipo_refeicao=turno,
                    defaults={
                        "cardapio": cardapio,
                        "hash_cardapio": hash_cardapio,
                        "categoria_proteina_principal": cat_prot,
                        "total_checkins": checkins_calculados,
                        "total_bolsistas": bolsistas,
                        "total_pagantes": pagantes,
                        "desperdicio_total_kg": desperdicio_kg,
                    },
                )
                total_gerados += 1

            cur_date += timedelta(days=1)

        return total_gerados
