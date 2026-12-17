import os
from datetime import datetime, date, timedelta
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.services.instagram_menu_service import InstagramMenuService


class Command(BaseCommand):
    help = "Gera dados falsos no banco de dados e cria imagens 1080x1350 para o Instagram com o cardápio da semana."

    def add_arguments(self, parser):
        parser.add_argument(
            "--seed-proxima-semana",
            action="store_true",
            help="Gera cardápios variados no banco de dados para os 7 dias da próxima semana (Segunda a Domingo).",
        )
        parser.add_argument(
            "--data",
            type=str,
            help="Data específica no formato YYYY-MM-DD para gerar uma imagem individual.",
        )
        parser.add_argument(
            "--semana",
            type=str,
            help="Data de qualquer dia da semana (YYYY-MM-DD) para gerar as 7 imagens (Segunda a Domingo).",
        )
        parser.add_argument(
            "--saida",
            type=str,
            default="cardapios_instagram",
            help="Diretório onde as imagens PNG serão salvas (padrão: cardapios_instagram).",
        )

    def handle(self, *args, **options):
        hoje = timezone.localtime(timezone.now()).date()

        # Determina a próxima segunda-feira
        dias_ate_segunda = (7 - hoje.weekday()) % 7
        if dias_ate_segunda == 0:
            dias_ate_segunda = 7
        proxima_segunda = hoje + timedelta(days=dias_ate_segunda)

        # 1. Seeding da próxima semana somente se explicitamente solicitado (restrito a dev/testes)
        if options["seed_proxima_semana"]:
            if not (settings.DEBUG or getattr(settings, "TESTING", False)):
                raise CommandError("A opção --seed-proxima-semana é restrita ao ambiente de desenvolvimento/testes.")
            self.stdout.write(self.style.NOTICE(f"Gerando dados de cardápios no banco para a próxima semana a partir de {proxima_segunda.strftime('%d/%m/%Y')}..."))
            cardapios = InstagramMenuService.gerar_cardapios_semana_falsos(proxima_segunda)
            self.stdout.write(self.style.SUCCESS(f"{len(cardapios)} refeições criadas com sucesso (Almoço e Jantar para 7 dias)!"))

        pasta_saida = options["saida"]
        os.makedirs(pasta_saida, exist_ok=True)

        # 2. Geração individual ou semanal
        if options["data"]:
            data_alvo = datetime.strptime(options["data"], "%Y-%m-%d").date()
            img = InstagramMenuService.gerar_imagem_cardapio_dia(data_alvo)
            caminho = os.path.join(pasta_saida, f"cardapio_{data_alvo.strftime('%Y-%m-%d')}.png")
            img.save(caminho, "PNG", optimize=True)
            self.stdout.write(self.style.SUCCESS(f"Imagem do dia salva em: {caminho}"))
        else:
            if options["semana"]:
                data_base = datetime.strptime(options["semana"], "%Y-%m-%d").date()
                segunda = data_base - timedelta(days=data_base.weekday())
            else:
                segunda = proxima_segunda

            self.stdout.write(self.style.NOTICE(f"Exportando 7 imagens do feed para a semana de {segunda.strftime('%d/%m/%Y')}..."))
            dias_nomes = ["01_segunda", "02_terca", "03_quarta", "04_quinta", "05_sexta", "06_sabado", "07_domingo"]
            for i in range(7):
                dia = segunda + timedelta(days=i)
                img = InstagramMenuService.gerar_imagem_cardapio_dia(dia)
                nome_arq = f"{dias_nomes[i]}_{dia.strftime('%d-%m-%Y')}.png"
                caminho = os.path.join(pasta_saida, nome_arq)
                img.save(caminho, "PNG", optimize=True)
                self.stdout.write(f"  -> {nome_arq} gerado!")

            self.stdout.write(self.style.SUCCESS(f"Todas as 7 imagens foram salvas com sucesso na pasta '{pasta_saida}'!"))
