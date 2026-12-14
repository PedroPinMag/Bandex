import csv
import io
from datetime import date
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

        total_leituras = logs_hoje.count()
        total_liberadas = logs_hoje.filter(acesso_liberado=True).count()
        total_bloqueadas = logs_hoje.filter(acesso_liberado=False).count()

        # Entradas liberadas por turno
        liberadas_cafe = logs_hoje.filter(acesso_liberado=True, tipo_refeicao=TipoRefeicao.CAFE).count()
        liberadas_almoco = logs_hoje.filter(acesso_liberado=True, tipo_refeicao=TipoRefeicao.ALMOCO).count()
        liberadas_jantar = logs_hoje.filter(acesso_liberado=True, tipo_refeicao=TipoRefeicao.JANTAR).count()

        # Distribuição por categoria nas entradas liberadas
        cat_geral = logs_hoje.filter(acesso_liberado=True, categoria_estudante_snapshot=CategoriaEstudante.GERAL).count()
        cat_bolsista = logs_hoje.filter(acesso_liberado=True, categoria_estudante_snapshot=CategoriaEstudante.BOLSISTA).count()
        cat_alojado = logs_hoje.filter(acesso_liberado=True, categoria_estudante_snapshot=CategoriaEstudante.ALOJADO).count()

        # Refeições de troca hoje
        trocas_2_almoco = logs_hoje.filter(
            acesso_liberado=True,
            foi_refeicao_troca=True,
            tipo_refeicao=TipoRefeicao.ALMOCO,
        ).count()
        trocas_2_jantar = logs_hoje.filter(
            acesso_liberado=True,
            foi_refeicao_troca=True,
            tipo_refeicao=TipoRefeicao.JANTAR,
        ).count()

        # Arrecadação e valores financeiros de hoje formatados a 2 casas decimais
        arrecadacao_catraca = logs_hoje.filter(acesso_liberado=True).aggregate(
            total=Sum("valor_debitado")
        )["total"] or Decimal("0.00")

        total_recargas_central = TransacaoFinanceira.objects.filter(
            tipo=TipoTransacao.RECARGA,
            criado_em__date=hoje,
        ).aggregate(total=Sum("valor"))["total"] or Decimal("0.00")

        # Total de calorias servidas
        calorias_totais = logs_hoje.filter(acesso_liberado=True).aggregate(
            total=Sum("calorias_consumidas")
        )["total"] or Decimal("0.00")

        # Top motivos de bloqueio
        top_motivos = list(
            logs_hoje.filter(acesso_liberado=False)
            .values("codigo_decisao")
            .annotate(total=Count("id"))
            .order_by("-total")[:5]
        )

        # Últimas 15 leituras de catraca
        ultimas_leituras = list(
            logs_hoje.select_related("estudante", "ponto_entrada")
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
        }

    @classmethod
    def obter_dossie_aluno(cls, estudante_id: int) -> dict:
        """
        Gera métricas analíticas e histórico detalhado aluno a aluno (Módulo 3.3).
        """
        estudante = Estudante.objects.get(pk=estudante_id)
        logs = LogAcessoBandejao.objects.filter(estudante=estudante).order_by("-data_hora")

        total_acessos_liberados = logs.filter(acesso_liberado=True).count()
        total_acessos_bloqueados = logs.filter(acesso_liberado=False).count()

        cafe_liberados = logs.filter(acesso_liberado=True, tipo_refeicao=TipoRefeicao.CAFE).count()
        almoco_liberados = logs.filter(acesso_liberado=True, tipo_refeicao=TipoRefeicao.ALMOCO).count()
        jantar_liberados = logs.filter(acesso_liberado=True, tipo_refeicao=TipoRefeicao.JANTAR).count()

        trocas_dois_almocos = logs.filter(
            acesso_liberado=True,
            foi_refeicao_troca=True,
            tipo_refeicao=TipoRefeicao.ALMOCO,
        ).count()
        trocas_duas_jantas = logs.filter(
            acesso_liberado=True,
            foi_refeicao_troca=True,
            tipo_refeicao=TipoRefeicao.JANTAR,
        ).count()

        calorias_acumuladas = logs.filter(acesso_liberado=True).aggregate(
            total=Sum("calorias_consumidas")
        )["total"] or Decimal("0.00")

        media_calorias = (
            round(calorias_acumuladas / total_acessos_liberados, 2)
            if total_acessos_liberados > 0
            else Decimal("0.00")
        )

        return {
            "estudante": estudante,
            "metricas": {
                "total_liberados": total_acessos_liberados,
                "total_bloqueados": total_acessos_bloqueados,
                "cafe_liberados": cafe_liberados,
                "almoco_liberados": almoco_liberados,
                "jantar_liberados": jantar_liberados,
                "trocas_dois_almocos": trocas_dois_almocos,
                "trocas_duas_jantas": trocas_duas_jantas,
                "calorias_acumuladas": calorias_acumuladas,
                "media_calorias": media_calorias,
            },
            "historico_logs": logs[:100],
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
            if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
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
                log.tipo_refeicao,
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
