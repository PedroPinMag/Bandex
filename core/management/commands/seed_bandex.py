import os
import secrets
from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.constants import (
    obter_ingredientes_padrao,
    CategoriaEstudante,
    StatusElegibilidade,
    TipoRefeicao,
    TipoComponenteCardapio,
    TipoTrocaRefeicao,
    TipoTransacao,
    MotivoDecisaoAcesso,
)
from core.models import (
    PontoDeEntrada,
    ConfiguracaoOperacional,
    ComponenteCardapio,
    CardapioRefeicao,
    Estudante,
    TransacaoFinanceira,
    LogAcessoBandejao,
    PerfilFuncionario,
)
from core.services.menu_service import MenuService


class Command(BaseCommand):
    help = "Popula o banco de dados do Bandex com dados iniciais realistas, catracas, cardápios e casos de teste."

    def handle(self, *args, **options):
        if not (settings.DEBUG or getattr(settings, "TESTING", False)):
            raise CommandError("Comando restrito ao ambiente de desenvolvimento/testes.")

        self.stdout.write(self.style.NOTICE("Iniciando seed do sistema Bandex..."))

        # 0. Funcionários e Usuários de Teste (RBAC)
        self.stdout.write("- Criando Usuários e Perfis de Funcionários...")

        senha_admin = os.environ.get("BANDEX_SEED_ADMIN_PASSWORD") or secrets.token_urlsafe(16)
        senha_op = os.environ.get("BANDEX_SEED_OPERADOR_PASSWORD") or secrets.token_urlsafe(16)
        senha_caixa = os.environ.get("BANDEX_SEED_CAIXA_PASSWORD") or secrets.token_urlsafe(16)

        # Admin Geral
        user_admin, created_adm = User.objects.get_or_create(username="admin", defaults={"is_staff": True, "is_superuser": True})
        if created_adm:
            user_admin.set_password(senha_admin)
            user_admin.save()
        perfil_admin, _ = PerfilFuncionario.objects.get_or_create(
            user=user_admin,
            defaults={
                "nome_completo": "Administrador Geral",
                "pode_acessar_catraca": True,
                "pode_acessar_central": True,
                "pode_acessar_admin": True,
                "ativo": True,
            },
        )

        # Operador de Catraca (apenas Entrada no Bandejão)
        user_op, created_op = User.objects.get_or_create(username="operador")
        if created_op:
            user_op.set_password(senha_op)
            user_op.save()
        perfil_op, _ = PerfilFuncionario.objects.get_or_create(
            user=user_op,
            defaults={
                "nome_completo": "João Portaria (Operador)",
                "pode_acessar_catraca": True,
                "pode_acessar_central": False,
                "pode_acessar_admin": False,
                "ativo": True,
            },
        )

        # Operador de Caixa (apenas Central de Créditos)
        user_caixa, created_cx = User.objects.get_or_create(username="caixa")
        if created_cx:
            user_caixa.set_password(senha_caixa)
            user_caixa.save()
        perfil_caixa, _ = PerfilFuncionario.objects.get_or_create(
            user=user_caixa,
            defaults={
                "nome_completo": "Maria Tesouraria (Caixa)",
                "pode_acessar_catraca": False,
                "pode_acessar_central": True,
                "pode_acessar_admin": False,
                "ativo": True,
            },
        )

        # 1. Pontos de Entrada / Catracas
        self.stdout.write("- Criando Pontos de Entrada (Catracas)...")
        ponto1, _ = PontoDeEntrada.objects.get_or_create(
            codigo="catraca-01",
            defaults={"nome": "Catraca 01 - Entrada Principal", "ativo": True},
        )
        ponto2, _ = PontoDeEntrada.objects.get_or_create(
            codigo="catraca-02",
            defaults={"nome": "Catraca 02 - Entrada Lateral", "ativo": True},
        )
        ponto3, _ = PontoDeEntrada.objects.get_or_create(
            codigo="catraca-03",
            defaults={"nome": "Catraca 03 - Acessibilidade", "ativo": True},
        )

        # 2. Configuração Operacional de Turnos
        self.stdout.write("- Configurando Turno Operacional Ativo...")
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        config.cafe_aberto = False
        config.almoco_aberto = True  # Almoço aberto por padrão para testes imediatos
        config.jantar_aberto = False
        config.bloqueio_emergencia = False
        config.save()

        # 3. Componentes Culinários Históricos (25 itens com calorias reais)
        self.stdout.write("- Cadastrando 25 Componentes de Cardápio com Kcal...")
        componentes_data = [
            # Proteínas Animais
            ("Frango Grelhado com Ervas", TipoComponenteCardapio.PROTEINA, "280.00"),
            ("Bife de Alcatra Acebolado", TipoComponenteCardapio.PROTEINA, "310.00"),
            ("Iscas de Peixe Empanado", TipoComponenteCardapio.PROTEINA, "260.00"),
            ("Carne Moída com Legumes", TipoComponenteCardapio.PROTEINA, "270.00"),
            # Opções Veganas
            ("Grão-de-Bico ao Curry com Tofu", TipoComponenteCardapio.VEGANO, "230.00"),
            ("Quibe de Soja Assado com Hortelã", TipoComponenteCardapio.VEGANO, "210.00"),
            ("Estrogonofe de Cogumelos", TipoComponenteCardapio.VEGANO, "220.00"),
            ("Almôndegas de Lentilha", TipoComponenteCardapio.VEGANO, "200.00"),
            # Guarnições
            ("Farofa Crocante de Cenoura", TipoComponenteCardapio.GUARNICAO, "160.00"),
            ("Purê de Mandioquinha", TipoComponenteCardapio.GUARNICAO, "140.00"),
            ("Macarrão Alho e Óleo", TipoComponenteCardapio.GUARNICAO, "180.00"),
            ("Batata Rústica com Alecrim", TipoComponenteCardapio.GUARNICAO, "150.00"),
            # Acompanhamentos
            ("Arroz Branco Agulhinha", TipoComponenteCardapio.ACOMPANHAMENTO, "160.00"),
            ("Arroz Integral com Gergelim", TipoComponenteCardapio.ACOMPANHAMENTO, "150.00"),
            ("Feijão Preto Carioca", TipoComponenteCardapio.ACOMPANHAMENTO, "130.00"),
            ("Feijão Fradinho Temperado", TipoComponenteCardapio.ACOMPANHAMENTO, "125.00"),
            # Saladas
            ("Salada Verde com Alface e Rúcula", TipoComponenteCardapio.SALADA, "20.00"),
            ("Tomate em Rodelas com Manjericão", TipoComponenteCardapio.SALADA, "25.00"),
            ("Cenoura e Beterraba Raladas", TipoComponenteCardapio.SALADA, "35.00"),
            ("Tabule Tradicional", TipoComponenteCardapio.SALADA, "50.00"),
            # Bebidas
            ("Suco Natural de Laranja 250ml", TipoComponenteCardapio.BEBIDA, "95.00"),
            ("Suco de Caju 250ml", TipoComponenteCardapio.BEBIDA, "85.00"),
            ("Chá Mate Gelado com Limão", TipoComponenteCardapio.BEBIDA, "40.00"),
            # Frutas
            ("Laranja Pera Fatiada", TipoComponenteCardapio.FRUTA, "65.00"),
            ("Banana Prata", TipoComponenteCardapio.FRUTA, "75.00"),
            ("Maçã Gala", TipoComponenteCardapio.FRUTA, "70.00"),
            ("Melancia em Fatias", TipoComponenteCardapio.FRUTA, "55.00"),
        ]

        componentes_map = {}
        for nome, tipo, kcal in componentes_data:
            comp, _ = ComponenteCardapio.objects.get_or_create(
                nome=nome,
                tipo=tipo,
                defaults={
                    "valor_energetico_kcal": Decimal(kcal),
                    "ingredientes": obter_ingredientes_padrao(nome, tipo),
                    "ativo": True,
                },
            )
            if not comp.ingredientes:
                comp.ingredientes = obter_ingredientes_padrao(nome, tipo)
                comp.save(update_fields=["ingredientes"])
            componentes_map[nome] = comp

        # 4. Cardápios de Hoje (Café, Almoço e Jantar)
        self.stdout.write("- Montando Cardápios para a data de hoje...")
        hoje = timezone.localtime(timezone.now()).date()

        # Almoço de Hoje
        cardapio_almoco = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.ALMOCO,
            proteina_principal=componentes_map["Frango Grelhado com Ervas"],
            opcao_vegana=componentes_map["Grão-de-Bico ao Curry com Tofu"],
            guarnicao=componentes_map["Farofa Crocante de Cenoura"],
            bebida=componentes_map["Suco Natural de Laranja 250ml"],
            fruta=componentes_map["Laranja Pera Fatiada"],
            acompanhamentos=[
                componentes_map["Arroz Branco Agulhinha"],
                componentes_map["Feijão Preto Carioca"],
            ],
            saladas=[
                componentes_map["Salada Verde com Alface e Rúcula"],
                componentes_map["Tomate em Rodelas com Manjericão"],
            ],
        )
        self.stdout.write(f"  * Cardápio Almoço: {cardapio_almoco.calorias_totais} kcal")

        # Jantar de Hoje
        cardapio_jantar = MenuService.salvar_ou_atualizar_cardapio(
            data_refeicao=hoje,
            tipo_refeicao=TipoRefeicao.JANTAR,
            proteina_principal=componentes_map["Bife de Alcatra Acebolado"],
            opcao_vegana=componentes_map["Quibe de Soja Assado com Hortelã"],
            guarnicao=componentes_map["Purê de Mandioquinha"],
            bebida=componentes_map["Suco de Caju 250ml"],
            fruta=componentes_map["Maçã Gala"],
            acompanhamentos=[
                componentes_map["Arroz Integral com Gergelim"],
                componentes_map["Feijão Preto Carioca"],
            ],
            saladas=[
                componentes_map["Cenoura e Beterraba Raladas"],
            ],
        )
        self.stdout.write(f"  * Cardápio Jantar: {cardapio_jantar.calorias_totais} kcal")

        # 5. Casos de Teste de Estudantes (Cobrindo todas as variações requeridas)
        self.stdout.write("- Cadastrando Estudantes de teste (Cenários Reais)...")

        # Caso Crítico 1: Matrícula "1" (Geral) vs Matrícula "00000000001" (Bolsista)
        aluno_um, _ = Estudante.objects.get_or_create(
            matricula="1",
            defaults={
                "nome_completo": "Lucas Silva (Matrícula '1')",
                "pronome": "Ele/Dele",
                "categoria": CategoriaEstudante.GERAL,
                "status_elegibilidade": StatusElegibilidade.ATIVO,
                "saldo": Decimal("20.00"),
                "permite_dois_almocos_por_janta": True,
                "permite_duas_jantas_por_almoco": False,
            },
        )

        aluno_onze, _ = Estudante.objects.get_or_create(
            matricula="00000000001",
            defaults={
                "nome_completo": "Mariana Costa (Matrícula '00000000001')",
                "pronome": "Ela/Dela",
                "categoria": CategoriaEstudante.BOLSISTA,
                "status_elegibilidade": StatusElegibilidade.ATIVO,
                "saldo": Decimal("0.00"),
                "permite_dois_almocos_por_janta": True,
                "permite_duas_jantas_por_almoco": True,
            },
        )

        # Caso 2: Estudante Geral com Permissão de Troca de 2 Almoços
        aluno_troca_almoco, _ = Estudante.objects.get_or_create(
            matricula="20260010001",
            defaults={
                "nome_completo": "Rafael Souza (Troca Almoço Habilitada)",
                "pronome": "Ele/Dele",
                "categoria": CategoriaEstudante.GERAL,
                "status_elegibilidade": StatusElegibilidade.ATIVO,
                "saldo": Decimal("15.00"),
                "permite_dois_almocos_por_janta": True,
                "permite_duas_jantas_por_almoco": False,
            },
        )

        # Caso 3: Estudante Geral com Permissão de Troca de 2 Jantares
        aluno_troca_janta, _ = Estudante.objects.get_or_create(
            matricula="20260010002",
            defaults={
                "nome_completo": "Beatriz Lima (Troca Jantar Habilitada)",
                "pronome": "Ela/Dela",
                "categoria": CategoriaEstudante.GERAL,
                "status_elegibilidade": StatusElegibilidade.ATIVO,
                "saldo": Decimal("15.00"),
                "permite_dois_almocos_por_janta": False,
                "permite_duas_jantas_por_almoco": True,
            },
        )

        # Caso 4: Estudante Alojado (Isento de Pagamento com Trocas Nativas)
        aluno_alojado, _ = Estudante.objects.get_or_create(
            matricula="20260010003",
            defaults={
                "nome_completo": "Carlos Eduardo (Alojado)",
                "pronome": "Ele/Dele",
                "categoria": CategoriaEstudante.ALOJADO,
                "status_elegibilidade": StatusElegibilidade.ATIVO,
                "saldo": Decimal("0.00"),
                "permite_dois_almocos_por_janta": True,
                "permite_duas_jantas_por_almoco": True,
            },
        )

        # Caso 5: Estudante Geral Sem Saldo (R$ 0,50 - menor que R$ 1,45)
        aluno_sem_saldo, _ = Estudante.objects.get_or_create(
            matricula="20260010004",
            defaults={
                "nome_completo": "Camila Santos (Sem Saldo Suficiente)",
                "pronome": "Ela/Dela",
                "categoria": CategoriaEstudante.GERAL,
                "status_elegibilidade": StatusElegibilidade.ATIVO,
                "saldo": Decimal("0.50"),
            },
        )

        # Caso 6: Estudante com Matrícula Trancada
        aluno_trancado, _ = Estudante.objects.get_or_create(
            matricula="20260010005",
            defaults={
                "nome_completo": "Felipe Trancado",
                "pronome": "Ele/Dele",
                "categoria": CategoriaEstudante.GERAL,
                "status_elegibilidade": StatusElegibilidade.TRANCADO,
                "motivo_inelegibilidade": "Trancamento voluntário do curso no semestre 2026/2",
                "saldo": Decimal("50.00"),
            },
        )

        # Caso 7: Estudante Formado / Desligado
        aluno_formado, _ = Estudante.objects.get_or_create(
            matricula="20260010006",
            defaults={
                "nome_completo": "Juliana Formada",
                "pronome": "Ela/Dela",
                "categoria": CategoriaEstudante.GERAL,
                "status_elegibilidade": StatusElegibilidade.FORMADO,
                "motivo_inelegibilidade": "Colação de grau realizada em 2025/2",
                "saldo": Decimal("10.00"),
            },
        )

        # Caso 8: Estudante com matrícula de 3 dígitos com zeros
        aluno_tres, _ = Estudante.objects.get_or_create(
            matricula="007",
            defaults={
                "nome_completo": "James Bond (Matrícula '007')",
                "pronome": "Ele/Dele",
                "categoria": CategoriaEstudante.GERAL,
                "status_elegibilidade": StatusElegibilidade.ATIVO,
                "saldo": Decimal("25.00"),
            },
        )

        # 6. Registros Iniciais de Recarga e Histórico de Transações
        self.stdout.write("- Gerando histórico financeiro inicial de recargas...")
        if not TransacaoFinanceira.objects.filter(estudante=aluno_um).exists():
            TransacaoFinanceira.objects.create(
                estudante=aluno_um,
                tipo=TipoTransacao.RECARGA,
                valor=Decimal("20.00"),
                saldo_anterior=Decimal("0.00"),
                saldo_posterior=Decimal("20.00"),
                codigo_documento="DOC-GRU-2026-0001",
            )
        if not TransacaoFinanceira.objects.filter(estudante=aluno_troca_almoco).exists():
            TransacaoFinanceira.objects.create(
                estudante=aluno_troca_almoco,
                tipo=TipoTransacao.RECARGA,
                valor=Decimal("15.00"),
                saldo_anterior=Decimal("0.00"),
                saldo_posterior=Decimal("15.00"),
                codigo_documento="PIX-TESOURARIA-98212",
            )

        # 7. Registros de Log de Exemplo para o Dashboard
        self.stdout.write("- Gerando logs de exemplo para visualização imediata nos dashboards...")
        agora = timezone.localtime(timezone.now())

        if not LogAcessoBandejao.objects.filter(estudante=aluno_onze, data_referencia=hoje).exists():
            LogAcessoBandejao.objects.create(
                data_hora=agora - timedelta(minutes=25),
                data_referencia=hoje,
                matricula_lida=aluno_onze.matricula,
                estudante=aluno_onze,
                nome_estudante_snapshot=aluno_onze.nome_completo,
                categoria_estudante_snapshot=aluno_onze.categoria,
                ponto_entrada=ponto1,
                tipo_refeicao=TipoRefeicao.ALMOCO,
                acesso_liberado=True,
                codigo_decisao=MotivoDecisaoAcesso.LIBERADO_REGULAR,
                mensagem_decisao="Acesso Liberado — Bom Almoço!",
                numero_entrada_no_turno=1,
                foi_refeicao_troca=False,
                tipo_troca=TipoTrocaRefeicao.NENHUMA,
                valor_debitado=Decimal("0.00"),
                saldo_anterior_snapshot=Decimal("0.00"),
                saldo_posterior_snapshot=Decimal("0.00"),
                cardapio=cardapio_almoco,
                calorias_consumidas=cardapio_almoco.calorias_totais,
                cardapio_snapshot=cardapio_almoco.gerar_snapshot_json(),
            )

        if not LogAcessoBandejao.objects.filter(estudante=aluno_alojado, data_referencia=hoje).exists():
            LogAcessoBandejao.objects.create(
                data_hora=agora - timedelta(minutes=15),
                data_referencia=hoje,
                matricula_lida=aluno_alojado.matricula,
                estudante=aluno_alojado,
                nome_estudante_snapshot=aluno_alojado.nome_completo,
                categoria_estudante_snapshot=aluno_alojado.categoria,
                ponto_entrada=ponto1,
                tipo_refeicao=TipoRefeicao.ALMOCO,
                acesso_liberado=True,
                codigo_decisao=MotivoDecisaoAcesso.LIBERADO_REGULAR,
                mensagem_decisao="Acesso Liberado — Bom Almoço!",
                numero_entrada_no_turno=1,
                foi_refeicao_troca=False,
                tipo_troca=TipoTrocaRefeicao.NENHUMA,
                valor_debitado=Decimal("0.00"),
                saldo_anterior_snapshot=Decimal("0.00"),
                saldo_posterior_snapshot=Decimal("0.00"),
                cardapio=cardapio_almoco,
                calorias_consumidas=cardapio_almoco.calorias_totais,
                cardapio_snapshot=cardapio_almoco.gerar_snapshot_json(),
            )

        if not LogAcessoBandejao.objects.filter(estudante=aluno_sem_saldo, data_referencia=hoje).exists():
            LogAcessoBandejao.objects.create(
                data_hora=agora - timedelta(minutes=5),
                data_referencia=hoje,
                matricula_lida=aluno_sem_saldo.matricula,
                estudante=aluno_sem_saldo,
                nome_estudante_snapshot=aluno_sem_saldo.nome_completo,
                categoria_estudante_snapshot=aluno_sem_saldo.categoria,
                ponto_entrada=ponto2,
                tipo_refeicao=TipoRefeicao.ALMOCO,
                acesso_liberado=False,
                codigo_decisao=MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE,
                mensagem_decisao=f"Saldo Insuficiente: possui R$ {aluno_sem_saldo.saldo:.2f}, necessário R$ 1.45.",
                numero_entrada_no_turno=0,
                foi_refeicao_troca=False,
                valor_debitado=Decimal("0.00"),
                saldo_anterior_snapshot=aluno_sem_saldo.saldo,
                saldo_posterior_snapshot=aluno_sem_saldo.saldo,
                cardapio=None,
                calorias_consumidas=Decimal("0.00"),
                cardapio_snapshot=None,
            )

        self.stdout.write(self.style.SUCCESS("✓ Seed do Bandex executado com sucesso!"))
