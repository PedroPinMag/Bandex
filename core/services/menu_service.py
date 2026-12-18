from datetime import date, timedelta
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
        bebida_kcal: Decimal = Decimal("0.00"),
        fruta_kcal: Decimal = Decimal("0.00"),
        proteina_secundaria_kcal: Optional[Decimal] = None,
        bebidas_kcal_list: Optional[List[Decimal]] = None,
        sobremesas_kcal_list: Optional[List[Decimal]] = None,
    ) -> Decimal:
        """
        Calcula o valor calórico da refeição com a média entre proteínas disponíveis (principal + secundária opcional + opção vegana).
        """
        proteinas = [Decimal(str(proteina_kcal)), Decimal(str(vegano_kcal))]
        if proteina_secundaria_kcal is not None:
            proteinas.append(Decimal(str(proteina_secundaria_kcal)))
        media_proteica = sum(proteinas) / Decimal(str(len(proteinas)))

        soma_guarnicao = Decimal(str(guarnicao_kcal))

        soma_acompanhamentos = sum((Decimal(str(k)) for k in acompanhamentos_kcal_list), Decimal("0.00"))
        soma_saladas = sum((Decimal(str(k)) for k in saladas_kcal_list), Decimal("0.00"))

        if bebidas_kcal_list is not None and len(bebidas_kcal_list) > 0:
            soma_bebidas = sum((Decimal(str(k)) for k in bebidas_kcal_list), Decimal("0.00"))
        else:
            soma_bebidas = Decimal(str(bebida_kcal))

        if sobremesas_kcal_list is not None and len(sobremesas_kcal_list) > 0:
            soma_sobremesas = sum((Decimal(str(k)) for k in sobremesas_kcal_list), Decimal("0.00"))
        else:
            soma_sobremesas = Decimal(str(fruta_kcal))

        return round(media_proteica + soma_guarnicao + soma_acompanhamentos + soma_saladas + soma_bebidas + soma_sobremesas, 2)

    @classmethod
    @transaction.atomic
    def salvar_ou_atualizar_cardapio(
        cls,
        data_refeicao: date,
        tipo_refeicao: str,
        proteina_principal: ComponenteCardapio,
        opcao_vegana: ComponenteCardapio,
        guarnicao: ComponenteCardapio,
        acompanhamentos: List[ComponenteCardapio],
        saladas: List[ComponenteCardapio],
        proteina_secundaria: Optional[ComponenteCardapio] = None,
        bebida: Optional[ComponenteCardapio] = None,
        fruta: Optional[ComponenteCardapio] = None,
        bebidas: Optional[List[ComponenteCardapio]] = None,
        sobremesas: Optional[List[ComponenteCardapio]] = None,
        cardapio_id: Optional[int] = None,
    ) -> CardapioRefeicao:
        """
        Cria ou atualiza o cardápio da refeição com suporte a autocomplete inteligente e múltiplos itens.
        """
        if tipo_refeicao not in TipoRefeicao.values:
            raise ValidationError(f"Tipo de refeição inválido: {tipo_refeicao}")

        if proteina_principal.tipo != TipoComponenteCardapio.PROTEINA:
            raise ValidationError("O componente informado como proteína principal deve ser do tipo PROTEINA.")
        if proteina_secundaria and proteina_secundaria.tipo != TipoComponenteCardapio.PROTEINA:
            raise ValidationError("O componente informado como proteína secundária deve ser do tipo PROTEINA.")
        if opcao_vegana.tipo != TipoComponenteCardapio.VEGANO:
            raise ValidationError("O componente informado como opção vegana deve ser do tipo VEGANO.")
        if guarnicao.tipo != TipoComponenteCardapio.GUARNICAO:
            raise ValidationError("O componente informado como guarnição deve ser do tipo GUARNICAO.")

        # Resolve listas de bebidas e sobremesas
        bebidas_finais = list(bebidas) if bebidas is not None else ([bebida] if bebida else [])
        sobremesas_finais = list(sobremesas) if sobremesas is not None else ([fruta] if fruta else [])

        for item in acompanhamentos:
            if item.tipo != TipoComponenteCardapio.ACOMPANHAMENTO:
                raise ValidationError(f"O item '{item.nome}' não pertence ao tipo ACOMPANHAMENTO.")
        for item in saladas:
            if item.tipo != TipoComponenteCardapio.SALADA:
                raise ValidationError(f"O item '{item.nome}' não pertence ao tipo SALADA.")
        for item in bebidas_finais:
            if item.tipo != TipoComponenteCardapio.BEBIDA:
                raise ValidationError(f"O item '{item.nome}' não pertence ao tipo BEBIDA.")
        for item in sobremesas_finais:
            if item.tipo != TipoComponenteCardapio.FRUTA:
                raise ValidationError(f"O item '{item.nome}' não pertence ao tipo FRUTA.")

        bebida_primaria = bebidas_finais[0] if bebidas_finais else bebida
        fruta_primaria = sobremesas_finais[0] if sobremesas_finais else fruta

        ids_anteriores = set()
        if cardapio_id is not None:
            cardapio = CardapioRefeicao.objects.select_for_update().get(pk=cardapio_id)
            if CardapioRefeicao.objects.filter(
                data_refeicao=data_refeicao,
                tipo_refeicao=tipo_refeicao,
            ).exclude(pk=cardapio_id).exists():
                raise ValidationError("Já existe um cardápio cadastrado para esta data e turno.")
            for comp_attr in (
                cardapio.proteina_principal_id,
                cardapio.proteina_secundaria_id,
                cardapio.opcao_vegana_id,
                cardapio.guarnicao_id,
                cardapio.bebida_id,
                cardapio.fruta_id,
            ):
                if comp_attr:
                    ids_anteriores.add(comp_attr)
            ids_anteriores.update(cardapio.acompanhamentos.values_list("pk", flat=True))
            ids_anteriores.update(cardapio.saladas.values_list("pk", flat=True))
            ids_anteriores.update(cardapio.bebidas.values_list("pk", flat=True))
            ids_anteriores.update(cardapio.sobremesas.values_list("pk", flat=True))
            cardapio.data_refeicao = data_refeicao
            cardapio.tipo_refeicao = tipo_refeicao
        else:
            cardapio, _ = CardapioRefeicao.objects.get_or_create(
                data_refeicao=data_refeicao,
                tipo_refeicao=tipo_refeicao,
                defaults={
                    "proteina_principal": proteina_principal,
                    "opcao_vegana": opcao_vegana,
                    "guarnicao": guarnicao,
                    "bebida": bebida_primaria,
                    "fruta": fruta_primaria,
                },
            )

        cardapio.proteina_principal = proteina_principal
        cardapio.proteina_secundaria = proteina_secundaria
        cardapio.opcao_vegana = opcao_vegana
        cardapio.guarnicao = guarnicao
        cardapio.bebida = bebida_primaria
        cardapio.fruta = fruta_primaria
        cardapio.save()

        cardapio.acompanhamentos.set(acompanhamentos)
        cardapio.saladas.set(saladas)
        if bebidas is not None or bebidas_finais:
            cardapio.bebidas.set(bebidas_finais)
        if sobremesas is not None or sobremesas_finais:
            cardapio.sobremesas.set(sobremesas_finais)

        # Recalcula as calorias totais
        cardapio.calorias_totais = cardapio.calcular_calorias_totais()
        cardapio.save(update_fields=["calorias_totais"])

        # Atualiza contadores de uso dos componentes de forma atômica
        todos_componentes = [
            proteina_principal,
            opcao_vegana,
            guarnicao,
            *acompanhamentos,
            *saladas,
            *bebidas_finais,
            *sobremesas_finais,
        ]
        if proteina_secundaria:
            todos_componentes.append(proteina_secundaria)

        ids_novos = {c.pk for c in todos_componentes if c is not None} - ids_anteriores
        if ids_novos:
            from django.db.models import F
            ComponenteCardapio.objects.filter(pk__in=list(ids_novos)).update(
                vezes_utilizado=F("vezes_utilizado") + 1,
                ultima_utilizacao=data_refeicao,
            )

        return cardapio

    @classmethod
    @transaction.atomic
    def duplicar_semana(
        cls,
        segunda_origem: date,
        segunda_destino: date,
        turnos: Optional[List[str]] = None,
        sobrescrever: bool = False,
    ) -> dict:
        if segunda_origem == segunda_destino:
            raise ValidationError("A semana de destino deve ser diferente da semana de origem.")

        turnos_validos = turnos or list(TipoRefeicao.values)
        domingo_origem = segunda_origem + timedelta(days=6)
        origens = (
            CardapioRefeicao.objects.filter(
                data_refeicao__range=(segunda_origem, domingo_origem),
                tipo_refeicao__in=turnos_validos,
            )
            .select_related("proteina_principal", "proteina_secundaria", "opcao_vegana", "guarnicao", "bebida", "fruta")
            .prefetch_related("acompanhamentos", "saladas", "bebidas", "sobremesas")
        )

        copiados = 0
        ignorados = 0
        for orig in origens:
            offset = (orig.data_refeicao - segunda_origem).days
            data_dest = segunda_destino + timedelta(days=offset)
            existe = CardapioRefeicao.objects.filter(data_refeicao=data_dest, tipo_refeicao=orig.tipo_refeicao).first()
            if existe and not sobrescrever:
                ignorados += 1
                continue

            cls.salvar_ou_atualizar_cardapio(
                data_refeicao=data_dest,
                tipo_refeicao=orig.tipo_refeicao,
                proteina_principal=orig.proteina_principal,
                opcao_vegana=orig.opcao_vegana,
                guarnicao=orig.guarnicao,
                acompanhamentos=list(orig.acompanhamentos.all()),
                saladas=list(orig.saladas.all()),
                proteina_secundaria=orig.proteina_secundaria,
                bebida=orig.bebida,
                fruta=orig.fruta,
                bebidas=list(orig.bebidas.all()),
                sobremesas=list(orig.sobremesas.all()),
                cardapio_id=existe.pk if existe else None,
            )
            copiados += 1

        return {"copiados": copiados, "ignorados": ignorados}
