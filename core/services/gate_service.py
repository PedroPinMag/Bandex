from datetime import timedelta
from decimal import Decimal
from typing import Optional, Union
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core.constants import (
    PRECO_CAFE,
    PRECO_ALMOCO,
    PRECO_JANTAR,
    TipoRefeicao,
    TipoTrocaRefeicao,
    TipoTransacao,
    StatusElegibilidade,
    MotivoDecisaoAcesso,
)
from core.models import (
    Estudante,
    PontoDeEntrada,
    ConfiguracaoOperacional,
    CardapioRefeicao,
    LogAcessoBandejao,
    TransacaoFinanceira,
    EstornoAcesso,
)
from core.permissions import funcionario_pode_admin
from core.services.credit_service import MAX_SALDO_ESTUDANTE
from core.validators import REGEX_MATRICULA


class GateAccessService:
    @staticmethod
    def obter_preco_refeicao(tipo_refeicao: str) -> Decimal:
        if tipo_refeicao == TipoRefeicao.CAFE:
            return PRECO_CAFE
        if tipo_refeicao == TipoRefeicao.ALMOCO:
            return PRECO_ALMOCO
        if tipo_refeicao == TipoRefeicao.JANTAR:
            return PRECO_JANTAR
        return Decimal("0.00")

    @classmethod
    @transaction.atomic
    def processar_leitura_catraca(
        cls,
        matricula_raw: str,
        ponto_identificador: Union[int, str, PontoDeEntrada],
        operador=None,
        data_hora_customizada=None,
        autorizado_operador: bool = False,
        respeitar_debounce: bool = False,
    ) -> dict:
        """
        Processa deterministicamente a leitura de QR Code em um ponto de entrada.
        Executado sob transação atômica e bloqueio de linha (select_for_update).
        """
        agora = data_hora_customizada or timezone.localtime(timezone.now())
        hoje = agora.date()
        ontem = hoje - timedelta(days=1)

        # 1. Recupera o Ponto de Entrada ativo com lock
        if isinstance(ponto_identificador, PontoDeEntrada):
            ponto = PontoDeEntrada.objects.select_for_update().get(pk=ponto_identificador.pk, ativo=True)
        elif isinstance(ponto_identificador, int) or (isinstance(ponto_identificador, str) and ponto_identificador.isdigit()):
            ponto = PontoDeEntrada.objects.select_for_update().get(pk=int(ponto_identificador), ativo=True)
        else:
            ponto = PontoDeEntrada.objects.select_for_update().get(codigo=str(ponto_identificador), ativo=True)

        # 2. Verifica a Configuração Operacional (Turno Ativo)
        config, _ = ConfiguracaoOperacional.objects.get_or_create(pk=1)
        refeicao_ativa = config.get_refeicao_ativa()

        if not refeicao_ativa:
            return cls._registrar_resultado(
                ponto=ponto,
                operador=operador,
                agora=agora,
                hoje=hoje,
                matricula_lida=str(matricula_raw or "")[:30],
                estudante=None,
                tipo_refeicao="FECHADO",
                liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_REFEICAO_FECHADA,
                mensagem="O Restaurante Universitário está fechado ou bloqueado no momento.",
            )

        # 3. Valida formato estrito da matrícula (1 a 11 dígitos numéricos)
        if not isinstance(matricula_raw, str) or not REGEX_MATRICULA.match(matricula_raw):
            return cls._registrar_resultado(
                ponto=ponto,
                operador=operador,
                agora=agora,
                hoje=hoje,
                matricula_lida=str(matricula_raw or "")[:30],
                estudante=None,
                tipo_refeicao=refeicao_ativa,
                liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_MATRICULA_FORMATO_INVALIDO,
                mensagem="QR Code inválido: a matrícula deve ter de 1 a 11 dígitos numéricos exatos.",
            )

        # 4. Busca exata do estudante com lock de linha
        estudante = Estudante.objects.select_for_update().filter(matricula=matricula_raw).first()
        if not estudante:
            return cls._registrar_resultado(
                ponto=ponto,
                operador=operador,
                agora=agora,
                hoje=hoje,
                matricula_lida=matricula_raw,
                estudante=None,
                tipo_refeicao=refeicao_ativa,
                liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_MATRICULA_NAO_ENCONTRADA,
                mensagem=f"Matrícula '{matricula_raw}' não cadastrada no sistema.",
            )

        # 5. Verifica elegibilidade (Ativo vs Trancado/Formado/Desligado/Suspenso)
        if not estudante.is_elegivel:
            detalhe = f" ({estudante.motivo_inelegibilidade})" if estudante.motivo_inelegibilidade else ""
            return cls._registrar_resultado(
                ponto=ponto,
                operador=operador,
                agora=agora,
                hoje=hoje,
                matricula_lida=matricula_raw,
                estudante=estudante,
                tipo_refeicao=refeicao_ativa,
                liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_INELEGIVEL,
                mensagem=f"Acesso Bloqueado: Estudante {estudante.get_status_elegibilidade_display()}{detalhe}.",
                mensagem_visor="Acesso Bloqueado: Procure a Central de Atendimento.",
            )

        # 5.5 Debounce anti-dupla leitura óptica (3 segundos no mesmo ponto)
        if respeitar_debounce and not autorizado_operador:
            leitura_recente = LogAcessoBandejao.objects.filter(
                estudante=estudante,
                ponto_entrada=ponto,
                tipo_refeicao=refeicao_ativa,
                data_referencia=hoje,
                acesso_liberado=True,
                estorno__isnull=True,
                data_hora__gte=agora - timedelta(seconds=3),
            ).exists()
            if leitura_recente:
                return {
                    "acesso_liberado": True,
                    "duplicidade_leitor": True,
                    "requer_confirmacao_operador": False,
                    "codigo": "DUPLICIDADE_LEITOR",
                    "mensagem": "Leitura repetida do leitor ignorada (aguarde 3s).",
                    "estudante": {
                        "matricula": estudante.matricula,
                        "nome_completo": estudante.nome_completo,
                        "foto_url": estudante.foto.url if estudante.foto else None,
                    },
                }

        # 6. Avaliação de Limites de Refeição e Regras de Troca
        numero_entrada_turno = 1
        foi_troca = False
        tipo_troca = TipoTrocaRefeicao.NENHUMA
        codigo_sucesso = MotivoDecisaoAcesso.LIBERADO_REGULAR
        nome_turno = TipoRefeicao(refeicao_ativa).label
        msg_sucesso = f"Acesso Liberado — Bom {nome_turno}!"

        if refeicao_ativa == TipoRefeicao.CAFE:
            qtd_cafe_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante,
                data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.CAFE,
                acesso_liberado=True,
                estorno__isnull=True,
            ).count()
            if qtd_cafe_hoje >= 1:
                return cls._registrar_resultado(
                    ponto=ponto,
                    operador=operador,
                    agora=agora,
                    hoje=hoje,
                    matricula_lida=matricula_raw,
                    estudante=estudante,
                    tipo_refeicao=refeicao_ativa,
                    liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_CAFE_ATINGIDO,
                    mensagem="Estudante já realizou o Café da Manhã hoje.",
                )

        elif refeicao_ativa == TipoRefeicao.ALMOCO:
            # Verifica se pegou 2 jantares ontem (o que bloqueia o almoço de hoje)
            qtd_janta_ontem = LogAcessoBandejao.objects.filter(
                estudante=estudante,
                data_referencia=ontem,
                tipo_refeicao=TipoRefeicao.JANTAR,
                acesso_liberado=True,
                estorno__isnull=True,
            ).count()
            if qtd_janta_ontem >= 2:
                return cls._registrar_resultado(
                    ponto=ponto,
                    operador=operador,
                    agora=agora,
                    hoje=hoje,
                    matricula_lida=matricula_raw,
                    estudante=estudante,
                    tipo_refeicao=refeicao_ativa,
                    liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_ALMOCO_BLOQUEADO_POR_DUPLA_JANTA_ONTEM,
                    mensagem="Almoço bloqueado: estudante retirou 2 jantares ontem em troca deste almoço.",
                )

            qtd_almoco_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante,
                data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.ALMOCO,
                acesso_liberado=True,
                estorno__isnull=True,
            ).count()

            if qtd_almoco_hoje == 1:
                pode_trocar_almoco = estudante.is_isento or estudante.permite_dois_almocos_por_janta
                if not pode_trocar_almoco:
                    return cls._registrar_resultado(
                        ponto=ponto,
                        operador=operador,
                        agora=agora,
                        hoje=hoje,
                        matricula_lida=matricula_raw,
                        estudante=estudante,
                        tipo_refeicao=refeicao_ativa,
                        liberado=False,
                        codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_SEM_PERMISSAO_TROCA,
                        mensagem="Estudante já almoçou hoje e não possui autorização para retirar 2 almoços.",
                    )

                preco_almoco = cls.obter_preco_refeicao(TipoRefeicao.ALMOCO)
                if not estudante.is_isento and estudante.saldo < preco_almoco:
                    return cls._registrar_resultado(
                        ponto=ponto,
                        operador=operador,
                        agora=agora,
                        hoje=hoje,
                        matricula_lida=matricula_raw,
                        estudante=estudante,
                        tipo_refeicao=refeicao_ativa,
                        liberado=False,
                        codigo=MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE,
                        mensagem=f"Saldo Insuficiente para o 2º Almoço: possui R$ {estudante.saldo:.2f}, necessário R$ {preco_almoco:.2f}.",
                    )

                if not autorizado_operador:
                    return cls._registrar_resultado(
                        ponto=ponto,
                        operador=operador,
                        agora=agora,
                        hoje=hoje,
                        matricula_lida=matricula_raw,
                        estudante=estudante,
                        tipo_refeicao=refeicao_ativa,
                        liberado=False,
                        codigo=MotivoDecisaoAcesso.PENDENTE_CONFIRMACAO_OPERADOR,
                        mensagem="Repetição de almoço detectada (1º almoço já realizado). Liberação manual do operador necessária para autorizar o 2º almoço.",
                        requer_confirmacao_operador=True,
                        tipo_troca=TipoTrocaRefeicao.DOIS_ALMOCOS_SEM_JANTA_HOJE,
                    )

                numero_entrada_turno = 2
                foi_troca = True
                tipo_troca = TipoTrocaRefeicao.DOIS_ALMOCOS_SEM_JANTA_HOJE
                codigo_sucesso = MotivoDecisaoAcesso.LIBERADO_TROCA_2_ALMOCOS
                msg_sucesso = "2º Almoço Liberado (Troca autorizada pelo operador: sem direito ao Jantar de hoje)."
            elif qtd_almoco_hoje >= 2:
                return cls._registrar_resultado(
                    ponto=ponto,
                    operador=operador,
                    agora=agora,
                    hoje=hoje,
                    matricula_lida=matricula_raw,
                    estudante=estudante,
                    tipo_refeicao=refeicao_ativa,
                    liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_ALMOCO_MAXIMO_ATINGIDO,
                    mensagem="Limite máximo atingido: estudante já retirou 2 almoços hoje.",
                )

        elif refeicao_ativa == TipoRefeicao.JANTAR:
            # Verifica se pegou 2 almoços hoje (o que bloqueia o jantar de hoje)
            qtd_almoco_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante,
                data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.ALMOCO,
                acesso_liberado=True,
                estorno__isnull=True,
            ).count()
            if qtd_almoco_hoje >= 2:
                return cls._registrar_resultado(
                    ponto=ponto,
                    operador=operador,
                    agora=agora,
                    hoje=hoje,
                    matricula_lida=matricula_raw,
                    estudante=estudante,
                    tipo_refeicao=refeicao_ativa,
                    liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_JANTA_BLOQUEADA_POR_DUPLO_ALMOCO_HOJE,
                    mensagem="Jantar bloqueado hoje: estudante retirou 2 almoços hoje em troca deste jantar.",
                )

            qtd_janta_hoje = LogAcessoBandejao.objects.filter(
                estudante=estudante,
                data_referencia=hoje,
                tipo_refeicao=TipoRefeicao.JANTAR,
                acesso_liberado=True,
                estorno__isnull=True,
            ).count()

            if qtd_janta_hoje == 1:
                pode_trocar_janta = estudante.is_isento or estudante.permite_duas_jantas_por_almoco
                if not pode_trocar_janta:
                    return cls._registrar_resultado(
                        ponto=ponto,
                        operador=operador,
                        agora=agora,
                        hoje=hoje,
                        matricula_lida=matricula_raw,
                        estudante=estudante,
                        tipo_refeicao=refeicao_ativa,
                        liberado=False,
                        codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_JANTA_SEM_PERMISSAO_TROCA,
                        mensagem="Estudante já jantou hoje e não possui autorização para retirar 2 jantares.",
                    )

                preco_jantar = cls.obter_preco_refeicao(TipoRefeicao.JANTAR)
                if not estudante.is_isento and estudante.saldo < preco_jantar:
                    return cls._registrar_resultado(
                        ponto=ponto,
                        operador=operador,
                        agora=agora,
                        hoje=hoje,
                        matricula_lida=matricula_raw,
                        estudante=estudante,
                        tipo_refeicao=refeicao_ativa,
                        liberado=False,
                        codigo=MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE,
                        mensagem=f"Saldo Insuficiente para o 2º Jantar: possui R$ {estudante.saldo:.2f}, necessário R$ {preco_jantar:.2f}.",
                    )

                if not autorizado_operador:
                    return cls._registrar_resultado(
                        ponto=ponto,
                        operador=operador,
                        agora=agora,
                        hoje=hoje,
                        matricula_lida=matricula_raw,
                        estudante=estudante,
                        tipo_refeicao=refeicao_ativa,
                        liberado=False,
                        codigo=MotivoDecisaoAcesso.PENDENTE_CONFIRMACAO_OPERADOR,
                        mensagem="Repetição de jantar detectada (1º jantar já realizado). Liberação manual do operador necessária para autorizar o 2º jantar.",
                        requer_confirmacao_operador=True,
                        tipo_troca=TipoTrocaRefeicao.DUAS_JANTAS_SEM_ALMOCO_AMANHA,
                    )

                numero_entrada_turno = 2
                foi_troca = True
                tipo_troca = TipoTrocaRefeicao.DUAS_JANTAS_SEM_ALMOCO_AMANHA
                codigo_sucesso = MotivoDecisaoAcesso.LIBERADO_TROCA_2_JANTARES
                msg_sucesso = "2º Jantar Liberado (Troca autorizada pelo operador: sem direito ao Almoço de amanhã)."
            elif qtd_janta_hoje >= 2:
                return cls._registrar_resultado(
                    ponto=ponto,
                    operador=operador,
                    agora=agora,
                    hoje=hoje,
                    matricula_lida=matricula_raw,
                    estudante=estudante,
                    tipo_refeicao=refeicao_ativa,
                    liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_LIMITE_JANTA_MAXIMO_ATINGIDO,
                    mensagem="Limite máximo atingido: estudante já retirou 2 jantares hoje.",
                )

        # 7. Verificação Financeira e Cobrança
        preco_turno = cls.obter_preco_refeicao(refeicao_ativa)
        valor_a_debitar = Decimal("0.00") if estudante.is_isento else preco_turno

        if not estudante.is_isento and estudante.saldo < valor_a_debitar:
            return cls._registrar_resultado(
                ponto=ponto,
                operador=operador,
                agora=agora,
                hoje=hoje,
                matricula_lida=matricula_raw,
                estudante=estudante,
                tipo_refeicao=refeicao_ativa,
                liberado=False,
                codigo=MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE,
                mensagem=f"Saldo Insuficiente: possui R$ {estudante.saldo:.2f}, necessário R$ {valor_a_debitar:.2f}.",
            )

        # 8. Efetiva Débito Condicional Atômico se Pagante
        saldo_antes = estudante.saldo
        if valor_a_debitar > Decimal("0.00"):
            linhas = Estudante.objects.filter(
                pk=estudante.pk,
                saldo__gte=valor_a_debitar,
            ).update(
                saldo=F("saldo") - valor_a_debitar,
                atualizado_em=timezone.now(),
            )
            if linhas != 1:
                estudante.refresh_from_db(fields=["saldo"])
                return cls._registrar_resultado(
                    ponto=ponto,
                    operador=operador,
                    agora=agora,
                    hoje=hoje,
                    matricula_lida=matricula_raw,
                    estudante=estudante,
                    tipo_refeicao=refeicao_ativa,
                    liberado=False,
                    codigo=MotivoDecisaoAcesso.NEGADO_SALDO_INSUFICIENTE,
                    mensagem=f"Saldo Insuficiente: possui R$ {estudante.saldo:.2f}, necessário R$ {valor_a_debitar:.2f}.",
                )
            estudante.refresh_from_db(fields=["saldo", "atualizado_em"])
        saldo_depois = estudante.saldo

        # 9. Busca Cardápio do Turno (Apenas associado se acesso for liberado)
        cardapio = (
            CardapioRefeicao.objects.select_related(
                "proteina_principal",
                "proteina_secundaria",
                "opcao_vegana",
                "guarnicao",
                "bebida",
                "fruta",
            )
            .prefetch_related("acompanhamentos", "saladas", "bebidas", "sobremesas")
            .filter(data_refeicao=hoje, tipo_refeicao=refeicao_ativa)
            .first()
        )

        return cls._registrar_resultado(
            ponto=ponto,
            operador=operador,
            agora=agora,
            hoje=hoje,
            matricula_lida=matricula_raw,
            estudante=estudante,
            tipo_refeicao=refeicao_ativa,
            liberado=True,
            codigo=codigo_sucesso,
            mensagem=msg_sucesso,
            numero_entrada_turno=numero_entrada_turno,
            foi_troca=foi_troca,
            tipo_troca=tipo_troca,
            valor_debitado=valor_a_debitar,
            saldo_antes=saldo_antes,
            saldo_depois=saldo_depois,
            cardapio=cardapio,
        )

    @classmethod
    def _registrar_resultado(
        cls,
        ponto: PontoDeEntrada,
        operador,
        agora,
        hoje,
        matricula_lida: str,
        estudante: Optional[Estudante],
        tipo_refeicao: str,
        liberado: bool,
        codigo: str,
        mensagem: str,
        numero_entrada_turno: int = 0,
        foi_troca: bool = False,
        tipo_troca: str = TipoTrocaRefeicao.NENHUMA,
        valor_debitado: Decimal = Decimal("0.00"),
        saldo_antes: Optional[Decimal] = None,
        saldo_depois: Optional[Decimal] = None,
        cardapio: Optional[CardapioRefeicao] = None,
        requer_confirmacao_operador: bool = False,
        mensagem_visor: Optional[str] = None,
    ) -> dict:
        """
        Grava o log imutável e transação financeira (se houver débito),
        atualiza o último evento do ponto de entrada e constrói o payload JSON de resposta.
        """
        calorias = Decimal("0.00")
        cardapio_snap = None
        if liberado and cardapio:
            calorias = cardapio.calorias_totais
            cardapio_snap = cardapio.gerar_snapshot_json()

        log_acesso = LogAcessoBandejao.objects.create(
            data_hora=agora,
            data_referencia=hoje,
            matricula_lida=matricula_lida,
            estudante=estudante,
            nome_estudante_snapshot=estudante.nome_completo if estudante else "",
            categoria_estudante_snapshot=estudante.categoria if estudante else "",
            ponto_entrada=ponto,
            operador=operador,
            tipo_refeicao=tipo_refeicao,
            acesso_liberado=liberado,
            codigo_decisao=codigo,
            mensagem_decisao=mensagem,
            numero_entrada_no_turno=numero_entrada_turno if liberado else 0,
            foi_refeicao_troca=foi_troca if liberado else False,
            tipo_troca=tipo_troca if liberado else TipoTrocaRefeicao.NENHUMA,
            valor_debitado=valor_debitado,
            saldo_anterior_snapshot=saldo_antes,
            saldo_posterior_snapshot=saldo_depois,
            cardapio=cardapio if liberado else None,
            calorias_consumidas=calorias,
            cardapio_snapshot=cardapio_snap,
        )

        if liberado and valor_debitado > Decimal("0.00") and estudante:
            TransacaoFinanceira.objects.create(
                estudante=estudante,
                tipo=TipoTransacao.DEBITO_REFEICAO,
                valor=valor_debitado,
                saldo_anterior=saldo_antes if saldo_antes is not None else Decimal("0.00"),
                saldo_posterior=saldo_depois if saldo_depois is not None else Decimal("0.00"),
                codigo_documento=f"CATRACA-{ponto.codigo}-{log_acesso.pk}",
                operador=operador,
                log_acesso_origem=log_acesso,
            )

        # Montagem do contrato JSON (Seção 8.2)
        if requer_confirmacao_operador:
            titulo_curto = "AGUARDANDO LIBERAÇÃO DO OPERADOR"
        elif liberado:
            titulo_curto = "ACESSO LIBERADO"
        else:
            titulo_curto = "ACESSO BLOQUEADO"

        payload = {
            "evento_id": log_acesso.pk,
            "timestamp": agora.isoformat(),
            "horario_formatado": agora.strftime("%H:%M:%S"),
            "data_formatada": agora.strftime("%d/%m/%Y"),
            "ponto_entrada": {
                "codigo": ponto.codigo,
                "nome": ponto.nome,
            },
            "turno_refeicao": {
                "codigo": tipo_refeicao,
                "nome": TipoRefeicao(tipo_refeicao).label if tipo_refeicao in TipoRefeicao.values else tipo_refeicao,
                "preco_base": str(cls.obter_preco_refeicao(tipo_refeicao)),
            },
            "acesso_liberado": liberado,
            "requer_confirmacao_operador": requer_confirmacao_operador,
            "codigo_decisao": codigo,
            "titulo_curto": titulo_curto,
            "mensagem": mensagem,
            "mensagem_visor": mensagem_visor or mensagem,
            "numero_entrada_no_turno": numero_entrada_turno if liberado else 0,
            "foi_refeicao_troca": foi_troca,
            "tipo_troca": tipo_troca,
            "financeiro": {
                "isento": estudante.is_isento if estudante else False,
                "valor_debitado": str(valor_debitado),
                "saldo_anterior": str(saldo_antes) if saldo_antes is not None else None,
                "saldo_atual": str(saldo_depois) if saldo_depois is not None else (str(estudante.saldo) if estudante else None),
            },
            "estudante": {
                "id": estudante.pk if estudante else None,
                "matricula": estudante.matricula if estudante else matricula_lida,
                "nome_completo": estudante.nome_completo if estudante else None,
                "pronome": estudante.pronome if estudante else None,
                "categoria": estudante.categoria if estudante else None,
                "categoria_display": estudante.get_categoria_display() if estudante else None,
                "status_elegibilidade": estudante.status_elegibilidade if estudante else None,
                "status_elegibilidade_display": estudante.get_status_elegibilidade_display() if estudante else None,
                "foto_url": estudante.foto.url if (estudante and estudante.foto) else None,
                "permite_dois_almocos_por_janta": estudante.permite_dois_almocos_por_janta if estudante else False,
                "permite_duas_jantas_por_almoco": estudante.permite_duas_jantas_por_almoco if estudante else False,
            } if estudante else None,
            "nutricional": {
                "cardapio_presente": bool(cardapio and liberado),
                "calorias_contabilizadas": str(calorias),
                "resumo_cardapio": str(cardapio) if (cardapio and liberado) else None,
            },
        }

        # Atualiza o ponto de entrada para streaming / 2ª tela
        ponto.ultimo_evento_id = log_acesso.pk
        ponto.ultimo_evento_em = agora
        ponto.ultimo_evento_payload = payload
        ponto.save(update_fields=["ultimo_evento_id", "ultimo_evento_em", "ultimo_evento_payload"])

        return payload

    @classmethod
    @transaction.atomic
    def estornar_acesso(
        cls,
        log_id: int,
        operador,
        motivo: str,
        janela_minutos: int = 5,
    ) -> EstornoAcesso:
        """
        Desfaz uma liberação acidental na catraca de forma 100% append-only:
        cria EstornoAcesso e, se houve débito financeiro, devolve o saldo via TransacaoFinanceira(AJUSTE_ESTORNO).
        """
        motivo_limpo = (motivo or "").strip()
        if not motivo_limpo:
            raise ValidationError("O motivo do estorno é obrigatório.")
        if operador is None:
            raise ValidationError("Operador obrigatório para realizar estorno.")

        log = (
            LogAcessoBandejao.objects.select_for_update()
            .select_related("estudante")
            .filter(pk=log_id)
            .first()
        )
        if not log:
            raise ValidationError("Registro de acesso não encontrado.")
        if not log.acesso_liberado:
            raise ValidationError("Apenas acessos liberados podem ser estornados.")
        if EstornoAcesso.objects.filter(log_acesso=log).exists():
            raise ValidationError("Este acesso já foi estornado anteriormente.")

        if not funcionario_pode_admin(operador):
            if (timezone.now() - log.data_hora) > timedelta(minutes=janela_minutos):
                raise ValidationError(
                    f"Prazo limite de {janela_minutos} minutos para estorno operacional expirado. Solicite a um administrador."
                )

        transacao_estorno = None
        if log.estudante and log.valor_debitado > Decimal("0.00"):
            estudante = Estudante.objects.select_for_update().get(pk=log.estudante_id)
            saldo_anterior = estudante.saldo
            saldo_posterior = saldo_anterior + log.valor_debitado
            if saldo_posterior > MAX_SALDO_ESTUDANTE:
                raise ValidationError("O estorno ultrapassaria o teto máximo de saldo permitido.")

            Estudante.objects.filter(pk=estudante.pk).update(
                saldo=F("saldo") + log.valor_debitado,
                atualizado_em=timezone.now(),
            )
            transacao_estorno = TransacaoFinanceira.objects.create(
                estudante=estudante,
                tipo=TipoTransacao.AJUSTE_ESTORNO,
                valor=log.valor_debitado,
                saldo_anterior=saldo_anterior,
                saldo_posterior=saldo_posterior,
                codigo_documento=f"EST-LOG-{log.pk}",
                operador=operador,
                log_acesso_origem=None,
            )

        return EstornoAcesso.objects.create(
            log_acesso=log,
            transacao_estorno=transacao_estorno,
            motivo=motivo_limpo[:255],
            operador=operador,
        )
