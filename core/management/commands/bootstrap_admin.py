import os
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import ConfiguracaoOperacional, PerfilFuncionario

User = get_user_model()


class Command(BaseCommand):
    help = "Provisiona o superusuário inicial de produção e o PerfilFuncionario via variáveis de ambiente (idempotente)."

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "admin@bandex.local").strip() or "admin@bandex.local"
        nome_completo = os.environ.get("DJANGO_SUPERUSER_NAME", "Administrador Geral").strip() or "Administrador Geral"

        if not username or not password:
            self.stdout.write("Variáveis DJANGO_SUPERUSER_USERNAME/PASSWORD não definidas; bootstrap_admin ignorado.")
            return

        with transaction.atomic():
            user = User.objects.filter(username=username).first()
            if user is None:
                if len(password) < 8:
                    raise CommandError("DJANGO_SUPERUSER_PASSWORD deve conter pelo menos 8 caracteres.")
                user = User.objects.create_superuser(
                    username=username,
                    email=email,
                    password=password,
                )
                self.stdout.write(self.style.SUCCESS(f"Superusuário '{username}' criado com sucesso."))
            else:
                self.stdout.write(f"Usuário '{username}' já existe; senha preservada.")

            perfil, perfil_criado = PerfilFuncionario.objects.get_or_create(
                user=user,
                defaults={
                    "nome_completo": nome_completo,
                    "pode_acessar_catraca": True,
                    "pode_acessar_central": True,
                    "pode_acessar_admin": True,
                    "pode_acessar_cardapios": True,
                    "pode_acessar_estoque": True,
                    "ativo": True,
                },
            )
            if not perfil_criado and not perfil.ativo:
                perfil.ativo = True
                perfil.save(update_fields=["ativo"])

            ConfiguracaoOperacional.objects.get_or_create(pk=1)
