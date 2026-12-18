import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Generator, Optional
from django.db.models import Count, Sum, Q
from django.utils import timezone

from core.constants import TipoRefeicao, CategoriaEstudante, TipoTransacao
from core.models import (
    LogAcessoBandejao,
    Estudante,
    TransacaoFinanceira,
    ConfiguracaoOperacional,
)


class AnalyticsService:
    @classmethod
    def obter_metricas_tempo_real(cls, data_alvo: Optional[date] = None) -> dict:
        """
        Calcula os indicadores em tempo real para o Dashboard Administrativo (Módulo 3.1).
        """
        hoje = data_alvo or timezone.localtime(timezone.now()).date()
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        turno_ativo = config.get_refeicao_ativa()

        logs_hoje = LogAcessoBandejao.objects.filter(data_referencia=hoje)

        agg = logs_hoje.aggregate(
            total_leituras=Count("id"),
            total_liberadas=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True)),
            total_bloqueadas=Count("id", filter=Q(acesso_liberado=False)),
            liberadas_cafe=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True, tipo_refeicao=TipoRefeicao.CAFE)),
            liberadas_almoco=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True, tipo_refeicao=TipoRefeicao.ALMOCO)),
            liberadas_jantar=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True, tipo_refeicao=TipoRefeicao.JANTAR)),
            cat_geral=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True, categoria_estudante_snapshot=CategoriaEstudante.GERAL)),
            cat_bolsista=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True, categoria_estudante_snapshot=CategoriaEstudante.BOLSISTA)),
            cat_alojado=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True, categoria_estudante_snapshot=CategoriaEstudante.ALOJADO)),
            trocas_2_almoco=Count(
                "id",
                filter=Q(acesso_liberado=True, estorno__isnull=True, foi_refeicao_troca=True, tipo_refeicao=TipoRefeicao.ALMOCO),
            ),
            trocas_2_jantar=Count(
                "id",
                filter=Q(acesso_liberado=True, estorno__isnull=True, foi_refeicao_troca=True, tipo_refeicao=TipoRefeicao.JANTAR),
            ),
            arrecadacao_catraca=Sum("valor_debitado", filter=Q(acesso_liberado=True, estorno__isnull=True)),
            calorias_totais=Sum("calorias_consumidas", filter=Q(acesso_liberado=True, estorno__isnull=True)),
        )

        total_leituras = agg["total_leituras"] or 0
        total_liberadas = agg["total_liberadas"] or 0
        total_bloqueadas = agg["total_bloqueadas"] or 0
        liberadas_cafe = agg["liberadas_cafe"] or 0
        liberadas_almoco = agg["liberadas_almoco"] or 0
        liberadas_jantar = agg["liberadas_jantar"] or 0
        cat_geral = agg["cat_geral"] or 0
        cat_bolsista = agg["cat_bolsista"] or 0
        cat_alojado = agg["cat_alojado"] or 0
        trocas_2_almoco = agg["trocas_2_almoco"] or 0
        trocas_2_jantar = agg["trocas_2_jantar"] or 0
        arrecadacao_catraca = agg["arrecadacao_catraca"] or Decimal("0.00")
        calorias_totais = agg["calorias_totais"] or Decimal("0.00")

        # Range indexado no fuso horário local para evitar full scan com __date
        tz_atual = timezone.get_current_timezone()
        inicio_dia = timezone.make_aware(datetime.combine(hoje, time.min), tz_atual)
        fim_dia = inicio_dia + timedelta(days=1)

        total_recargas_central = TransacaoFinanceira.objects.filter(
            tipo=TipoTransacao.RECARGA,
            criado_em__gte=inicio_dia,
            criado_em__lt=fim_dia,
        ).aggregate(total=Sum("valor"))["total"] or Decimal("0.00")

        # Top motivos de bloqueio
        top_motivos = list(
            logs_hoje.filter(acesso_liberado=False)
            .values("codigo_decisao")
            .annotate(total=Count("id"))
            .order_by("-total")[:5]
        )

        # Últimas 15 leituras de catraca (sem join desnecessário com Estudante)
        ultimas_leituras = list(
            logs_hoje.select_related("ponto_entrada")
            .order_by("-data_hora")[:15]
            .values(
                "id",
                "data_hora",
                "matricula_lida",
                "nome_estudante_snapshot",
                "categoria_estudante_snapshot",
                "tipo_refeicao",
                "acesso_liberado",
                "codigo_decisao",
                "mensagem_decisao",
                "foi_refeicao_troca",
                "valor_debitado",
                "calorias_consumidas",
                "ponto_entrada__nome",
            )
        )

        return {
            "data_referencia": str(hoje),
            "turno_ativo": turno_ativo,
            "status_turnos": {
                "cafe_aberto": config.cafe_aberto,
                "almoco_aberto": config.almoco_aberto,
                "jantar_aberto": config.jantar_aberto,
                "bloqueio_emergencia": config.bloqueio_emergencia,
            },
            "totais": {
                "leituras": total_leituras,
                "liberadas": total_liberadas,
                "bloqueadas": total_bloqueadas,
            },
            "por_turno": {
                "cafe": liberadas_cafe,
                "almoco": liberadas_almoco,
                "jantar": liberadas_jantar,
            },
            "por_categoria": {
                "geral": cat_geral,
                "bolsista": cat_bolsista,
                "alojado": cat_alojado,
            },
            "trocas": {
                "dois_almocos": trocas_2_almoco,
                "duas_jantas": trocas_2_jantar,
                "total_trocas": trocas_2_almoco + trocas_2_jantar,
            },
            "financeiro": {
                "debitado_catracas": f"{Decimal(str(arrecadacao_catraca)):.2f}",
                "recarregado_central": f"{Decimal(str(total_recargas_central)):.2f}",
            },
            "nutricional": {
                "calorias_servidas_total": f"{Decimal(str(calorias_totais)):.0f}",
            },
            "top_motivos_bloqueio": top_motivos,
            "ultimas_leituras": ultimas_leituras,
            "curva_horaria": cls._obter_curva_horaria(logs_hoje),
            "tendencia_7_dias": cls._obter_tendencia_7_dias(hoje),
        }

    @staticmethod
    def _obter_curva_horaria(logs_hoje) -> list:
        from django.db.models.functions import TruncHour
        rows = (
            logs_hoje.annotate(hora=TruncHour("data_hora"))
            .values("hora")
            .annotate(
                liberadas=Count("id", filter=Q(acesso_liberado=True, estorno__isnull=True)),
                bloqueadas=Count("id", filter=Q(acesso_liberado=False)),
            )
            .order_by("hora")
        )
        return [
            {
                "hora": timezone.localtime(r["hora"]).strftime("%H:00") if r["hora"] else "",
                "liberadas": r["liberadas"] or 0,
                "bloqueadas": r["bloqueadas"] or 0,
            }
            for r in rows
        ]

    @staticmethod
    def _obter_tendencia_7_dias(hoje) -> list:
        from datetime import timedelta
        from core.models import MetricaConsumoRefeicao
        inicio = hoje - timedelta(days=6)
        rows = (
            MetricaConsumoRefeicao.objects.filter(data_refeicao__gte=inicio, data_refeicao__lte=hoje)
            .values("data_refeicao")
            .annotate(
                pagantes=Sum("total_pagantes"),
                bolsistas=Sum("total_bolsistas"),
                desperdicio=Sum("desperdicio_total_kg"),
            )
            .order_by("data_refeicao")
        )
        return [
            {
                "data": r["data_refeicao"].strftime("%d/%m"),
                "total": (r["pagantes"] or 0) + (r["bolsistas"] or 0),
                "desperdicio_kg": float(r["desperdicio"] or 0),
            }
            for r in rows
        ]

    @classmethod
    def obter_dossie_aluno(cls, estudante_id: int) -> dict:
        """
        Gera métricas analíticas e histórico detalhado aluno a aluno (Módulo 3.3).
        """
        estudante = Estudante.objects.get(pk=estudante_id)
        logs = LogAcessoBandejao.objects.filter(estudante=estudante)

        agg = logs.aggregate(
            total_liberados=Count("id", filter=Q(acesso_liberado=True)),
            total_bloqueados=Count("id", filter=Q(acesso_liberado=False)),
            cafe_liberados=Count("id", filter=Q(acesso_liberado=True, tipo_refeicao=TipoRefeicao.CAFE)),
            almoco_liberados=Count("id", filter=Q(acesso_liberado=True, tipo_refeicao=TipoRefeicao.ALMOCO)),
            jantar_liberados=Count("id", filter=Q(acesso_liberado=True, tipo_refeicao=TipoRefeicao.JANTAR)),
            trocas_dois_almocos=Count(
                "id",
                filter=Q(acesso_liberado=True, foi_refeicao_troca=True, tipo_refeicao=TipoRefeicao.ALMOCO),
            ),
            trocas_duas_jantas=Count(
                "id",
                filter=Q(acesso_liberado=True, foi_refeicao_troca=True, tipo_refeicao=TipoRefeicao.JANTAR),
            ),
            calorias_acumuladas=Sum("calorias_consumidas", filter=Q(acesso_liberado=True)),
        )

        total_acessos_liberados = agg["total_liberados"] or 0
        calorias_acumuladas = agg["calorias_acumuladas"] or Decimal("0.00")

        media_calorias = (
            round(calorias_acumuladas / total_acessos_liberados, 2)
            if total_acessos_liberados > 0
            else Decimal("0.00")
        )

        return {
            "estudante": estudante,
            "metricas": {
                "total_liberados": total_acessos_liberados,
                "total_bloqueados": agg["total_bloqueados"] or 0,
                "cafe_liberados": agg["cafe_liberados"] or 0,
                "almoco_liberados": agg["almoco_liberados"] or 0,
                "jantar_liberados": agg["jantar_liberados"] or 0,
                "trocas_dois_almocos": agg["trocas_dois_almocos"] or 0,
                "trocas_duas_jantas": agg["trocas_duas_jantas"] or 0,
                "calorias_acumuladas": calorias_acumuladas,
                "media_calorias": media_calorias,
            },
            "historico_logs": logs.select_related("ponto_entrada").order_by("-data_hora"),
            "total_recarregado": float(
                TransacaoFinanceira.objects.filter(estudante=estudante, tipo="RECARGA").aggregate(t=Sum("valor"))["t"]
                or 0
            ),
            "total_debitado": float(
                TransacaoFinanceira.objects.filter(estudante=estudante, tipo="DEBITO_REFEICAO").aggregate(t=Sum("valor"))["t"]
                or 0
            ),
            "total_estornado": float(
                TransacaoFinanceira.objects.filter(estudante=estudante, tipo="ESTORNO").aggregate(t=Sum("valor"))["t"]
                or 0
            ),
            "transacoes": list(
                TransacaoFinanceira.objects.filter(estudante=estudante)
                .select_related("operador")
                .order_by("-criado_em")[:50]
            ),
        }

    @staticmethod
    def gerar_csv_super_log(queryset) -> Generator[str, None, None]:
        """
        Gera o dataset do Log de Auditoria em streaming CSV (chunk por chunk) sem estourar memória.
        """
        buffer = io.StringIO()
        writer = csv.writer(buffer)

        # Cabeçalho CSV
        cabecalho = [
            "ID_LOG",
            "DATA_HORA",
            "DATA_REFERENCIA",
            "PONTO_ENTRADA",
            "MATRICULA_EXATA",
            "NOME_ESTUDANTE",
            "CATEGORIA",
            "TURNO_REFEICAO",
            "ACESSO_LIBERADO",
            "NUMERO_ENTRADA_TURNO",
            "FOI_REFEICAO_TROCA",
            "TIPO_TROCA",
            "CODIGO_DECISAO",
            "MENSAGEM_DECISAO",
            "VALOR_DEBITADO_RS",
            "SALDO_ANTERIOR_RS",
            "SALDO_POSTERIOR_RS",
            "CALORIAS_CONSUMIDAS_KCAL",
        ]
        writer.writerow(cabecalho)
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)

        def _safe_csv(val) -> str:
            text = "" if val is None else str(val)
            stripped = text.lstrip(" \t\r\n")
            if (stripped and stripped[0] in ("=", "+", "-", "@", "|")) or (text and text[0] in ("\t", "\r", "\n")):
                return f"'{text}"
            return text

        qs_otimizado = queryset.select_related("ponto_entrada").only(
            "id",
            "data_hora",
            "data_referencia",
            "ponto_entrada__codigo",
            "matricula_lida",
            "nome_estudante_snapshot",
            "categoria_estudante_snapshot",
            "tipo_refeicao",
            "acesso_liberado",
            "numero_entrada_no_turno",
            "foi_refeicao_troca",
            "tipo_troca",
            "codigo_decisao",
            "mensagem_decisao",
            "valor_debitado",
            "saldo_anterior_snapshot",
            "saldo_posterior_snapshot",
            "calorias_consumidas",
        )

        for log in qs_otimizado.iterator(chunk_size=1000):
            data_local = timezone.localtime(log.data_hora) if timezone.is_aware(log.data_hora) else log.data_hora
            linha = [
                log.pk,
                data_local.strftime("%Y-%m-%d %H:%M:%S"),
                str(log.data_referencia),
                _safe_csv(log.ponto_entrada.codigo if log.ponto_entrada else ""),
                f"'{log.matricula_lida}'",  # Força Excel a tratar como string pura com zeros à esquerda
                _safe_csv(log.nome_estudante_snapshot),
                _safe_csv(log.categoria_estudante_snapshot),
                _safe_csv(log.tipo_refeicao),
                "SIM" if log.acesso_liberado else "NAO",
                log.numero_entrada_no_turno,
                "SIM" if log.foi_refeicao_troca else "NAO",
                _safe_csv(log.tipo_troca),
                _safe_csv(log.codigo_decisao),
                _safe_csv(log.mensagem_decisao),
                str(log.valor_debitado),
                "" if log.saldo_anterior_snapshot is None else str(log.saldo_anterior_snapshot),
                "" if log.saldo_posterior_snapshot is None else str(log.saldo_posterior_snapshot),
                str(log.calorias_consumidas),
            ]
            writer.writerow(linha)
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate(0)
