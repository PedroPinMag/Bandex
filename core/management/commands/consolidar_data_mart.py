from datetime import date
from django.core.management.base import BaseCommand
from core.models import MetricaConsumoRefeicao, LogAcessoBandejao
from core.services.consumo_analytics_service import ConsumoAnalyticsService


class Command(BaseCommand):
    help = "Fase 2: Executa backfill e consolidação do Data Mart Analítico (MetricaConsumoRefeicao) a partir de logs e do Calendário Acadêmico."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dias-historico",
            type=int,
            default=270,
            help="Número de dias retroativos para consolidar no histórico da IA (padrão: 270 dias).",
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE(">>> Iniciando Fase 2: Construção do Data Mart Analítico de Consumos..."))

        # 1. Backfill dos logs reais existentes
        self.stdout.write("1. Consolidando logs reais das catracas existentes em LogAcessoBandejao...")
        reais = ConsumoAnalyticsService.backfill_logs_existentes()
        self.stdout.write(self.style.SUCCESS(f"   -> {reais} turnos com logs reais consolidados com sucesso."))

        # 2. Geração e rollup histórico para o período acadêmico
        dias = options["dias_historico"]
        dt_fim = date(2026, 10, 28)
        dt_inicio = dt_fim - date.resolution * dias

        self.stdout.write(f"2. Populando rollup analítico de {dt_inicio} até {dt_fim} ({dias} dias) para a IA...")
        total = ConsumoAnalyticsService.gerar_dataset_historico_completo(dt_inicio, dt_fim)
        self.stdout.write(self.style.SUCCESS(f"   -> {total} métricas consolidadas geradas no Data Mart."))

        total_geral = MetricaConsumoRefeicao.objects.count()
        self.stdout.write(self.style.SUCCESS(f">>> FASE 2 CONCLUÍDA! Total de turnos consolidado no Data Mart: {total_geral} registros."))
