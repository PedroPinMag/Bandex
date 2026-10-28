from datetime import date
from decimal import Decimal
from typing import List, Optional
from django.core.exceptions import ValidationError
from django.db import transaction

from core.constants import TipoComponenteCardapio, TipoRefeicao
from core.models import ComponenteCardapio, CardapioRefeicao


class MenuService:
    @staticmethod
    def calcular_calorias(
        proteina_kcal: Decimal,
        vegano_kcal: Decimal,
        guarnicao_kcal: Decimal,
        acompanhamentos_kcal_list: List[Decimal],
        saladas_kcal_list: List[Decimal],
        bebida_kcal: Decimal,
        fruta_kcal: Decimal,
    ) -> Decimal:
        """
        Calcula o valor calórico da refeição com a média entre proteína e vegano.
        """
        media_proteica = (Decimal(str(proteina_kcal)) + Decimal(str(vegano_kcal))) / Decimal("2")
        soma_fixos = Decimal(str(guarnicao_kcal)) + Decimal(str(bebida_kcal)) + Decimal(str(fruta_kcal))
        soma_acompanhamentos = sum((Decimal(str(k)) for k in acompanhamentos_kcal_list), Decimal("0.00"))
        soma_saladas = sum((Decimal(str(k)) for k in saladas_kcal_list), Decimal("0.00"))

        return round(media_proteica + soma_fixos + soma_acompanhamentos + soma_saladas, 2)

    @classmethod
    @transaction.atomic
    def salvar_ou_atualizar_cardapio(
        cls,
        data_refeicao: date,
        tipo_refeicao: str,
        proteina_principal: ComponenteCardapio,
        opcao_vegana: ComponenteCardapio,
        guarnicao: ComponenteCardapio,
        bebida: ComponenteCardapio,
        fruta: ComponenteCardapio,
        acompanhamentos: List[ComponenteCardapio],
        saladas: List[ComponenteCardapio],
    ) -> CardapioRefeicao:
        """
        Cria ou atualiza o cardápio da refeição, calculando as calorias totais e
        atualizando o histórico de frequência de uso dos componentes.
        """
        if tipo_refeicao not in TipoRefeicao.values:
            raise ValidationError(f"Tipo de refeição inválido: {tipo_refeicao}")

        if proteina_principal.tipo != TipoComponenteCardapio.PROTEINA:
            raise ValidationError("O componente informado como proteína principal deve ser do tipo PROTEINA.")
        if opcao_vegana.tipo != TipoComponenteCardapio.VEGANO:
            raise ValidationError("O componente informado como opção vegana deve ser do tipo VEGANO.")
        if guarnicao.tipo != TipoComponenteCardapio.GUARNICAO:
            raise ValidationError("O componente informado como guarnição deve ser do tipo GUARNICAO.")
        if bebida.tipo != TipoComponenteCardapio.BEBIDA:
            raise ValidationError("O componente informado como bebida deve ser do tipo BEBIDA.")
        if fruta.tipo != TipoComponenteCardapio.FRUTA:
            raise ValidationError("O componente informado como fruta deve ser do tipo FRUTA.")

        cardapio, _ = CardapioRefeicao.objects.get_or_create(
            data_refeicao=data_refeicao,
            tipo_refeicao=tipo_refeicao,
            defaults={
                "proteina_principal": proteina_principal,
                "opcao_vegana": opcao_vegana,
                "guarnicao": guarnicao,
                "bebida": bebida,
                "fruta": fruta,
            },
        )

        cardapio.proteina_principal = proteina_principal
        cardapio.opcao_vegana = opcao_vegana
        cardapio.guarnicao = guarnicao
        cardapio.bebida = bebida
        cardapio.fruta = fruta
        cardapio.save()

        cardapio.acompanhamentos.set(acompanhamentos)
        cardapio.saladas.set(saladas)

        # Recalcula as calorias totais
        cardapio.calorias_totais = cardapio.calcular_calorias_totais()
        cardapio.save(update_fields=["calorias_totais"])

        # Atualiza métricas de utilização de cada componente
        todos_componentes = [
            proteina_principal,
            opcao_vegana,
            guarnicao,
            bebida,
            fruta,
            *acompanhamentos,
            *saladas,
        ]
        ids = [c.pk for c in todos_componentes]
        for c in ComponenteCardapio.objects.filter(pk__in=ids):
            c.vezes_utilizado += 1
            c.ultima_utilizacao = data_refeicao
            c.save(update_fields=["vezes_utilizado", "ultima_utilizacao"])

        return cardapio
