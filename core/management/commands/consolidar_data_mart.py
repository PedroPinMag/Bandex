from datetime import date
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from core.models import MetricaConsumoRefeicao, LogAcessoBandejao
from core.services.consumo_analytics_service import ConsumoAnalyticsService


class Command(BaseCommand):
    help = "Fase 2: Executa backfill e consolidação do Data Mart Analítico (MetricaConsumoRefeicao) a partir de logs e do Calendário Acadêmico."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dias-historico",
            type=int,
            default=270,
            help="Número de dias retroativos para consolidar no histórico da IA (padrão: 270 dias, máximo: 730).",
        )
        parser.add_argument(
            "--gerar-sintetico",
            action="store_true",
            help="Gera dataset sintético de treino (permitido apenas em desenvolvimento/testes).",
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE(">>> Iniciando Fase 2: Construção do Data Mart Analítico de Consumos..."))

        # 1. Backfill dos logs reais existentes
        self.stdout.write("1. Consolidando logs reais das catracas existentes em LogAcessoBandejao...")
        reais = ConsumoAnalyticsService.backfill_logs_existentes()
        self.stdout.write(self.style.SUCCESS(f"   -> {reais} turnos com logs reais consolidados com sucesso."))

        # 2. Geração e rollup histórico sintético (restrito a dev/testes)
        dias = int(options["dias_historico"])
        if not (1 <= dias <= 730):
            raise CommandError("O parâmetro --dias-historico deve estar entre 1 e 730 dias.")

        if options.get("gerar_sintetico"):
            if not (settings.DEBUG or getattr(settings, "TESTING", False)):
                raise CommandError("A geração de dataset sintético é restrita ao ambiente de desenvolvimento/testes.")
            dt_fim = date(2026, 10, 28)
            dt_inicio = dt_fim - date.resolution * dias

            self.stdout.write(f"2. Populando rollup sintético de {dt_inicio} até {dt_fim} ({dias} dias) para a IA...")
            total = ConsumoAnalyticsService.gerar_dataset_historico_completo(dt_inicio, dt_fim)
            self.stdout.write(self.style.SUCCESS(f"   -> {total} métricas consolidadas geradas no Data Mart."))

        total_geral = MetricaConsumoRefeicao.objects.count()
        self.stdout.write(self.style.SUCCESS(f">>> FASE 2 CONCLUÍDA! Total de turnos consolidado no Data Mart: {total_geral} registros."))
