from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import LoteInsumo, StatusLote, TipoMovimentacaoEstoque
from core.services.stock_engine_service import StockEngineService

User = get_user_model()


class Command(BaseCommand):
    help = "Marca lotes expirados como VENCIDO e opcionalmente registra baixa automática por validade."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Apenas exibe os lotes vencidos sem alterar o banco.")
        parser.add_argument(
            "--baixar-automatico",
            action="store_true",
            help="Registra SAIDA_VALIDADE zerando o saldo dos lotes expirados.",
        )

    def handle(self, *args, **options):
        hoje = timezone.localdate()
        dry_run = options["dry_run"]
        baixar = options["baixar_automatico"]

        lotes = LoteInsumo.objects.filter(
            status=StatusLote.ATIVO,
            data_validade__lt=hoje,
            quantidade_atual__gt=Decimal("0.000"),
        ).select_related("insumo", "local_armazenamento")

        total = lotes.count()
        self.stdout.write(f"Lotes ativos vencidos encontrados: {total}")
        if dry_run or total == 0:
            return

        if baixar:
            operador = User.objects.filter(is_superuser=True).order_by("id").first()
            if not operador:
                self.stderr.write("Nenhum superusuário encontrado para registrar as baixas.")
                return
            for lote in lotes:
                StockEngineService.registrar_perda_avaria(
                    insumo_id=lote.insumo_id,
                    lote_id=lote.pk,
                    quantidade=lote.quantidade_atual,
                    operador=operador,
                    motivo=f"Baixa automática de lote vencido em {lote.data_validade:%d/%m/%Y}.",
                    tipo_movimentacao=TipoMovimentacaoEstoque.SAIDA_VALIDADE,
                )
            self.stdout.write(self.style.SUCCESS(f"{total} lotes baixados automaticamente por validade."))
        else:
            atualizados = lotes.update(status=StatusLote.VENCIDO)
            self.stdout.write(self.style.SUCCESS(f"{atualizados} lotes marcados como VENCIDO."))
