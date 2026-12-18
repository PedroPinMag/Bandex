import io
import os
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional, List, Tuple
from PIL import Image, ImageDraw, ImageFont
from django.utils import timezone

from core.constants import TipoRefeicao, TipoComponenteCardapio, obter_ingredientes_padrao
from core.models import CardapioRefeicao, ComponenteCardapio
from core.services.menu_service import MenuService

DIAS_SEMANA_PT = {
    0: "SEGUNDA-FEIRA",
    1: "TERÇA-FEIRA",
    2: "QUARTA-FEIRA",
    3: "QUINTA-FEIRA",
    4: "SEXTA-FEIRA",
    5: "SÁBADO",
    6: "DOMINGO",
}


class InstagramMenuService:
    """
    Serviço gerador de imagens para Instagram Feed (1080x1350 - Formato 4:5 Portrait).
    Reproduz o layout e identidade visual institucional do cardápio semanal do bandejão,
    organizando Almoço e Jantar em colunas com todas as categorias de pratos.
    """

    WIDTH = 1080
    HEIGHT = 1350
    BG_COLOR = (252, 243, 227)        # Warm Cream #FCF3E3
    PRIMARY_GREEN = (3, 106, 62)      # Dark Forest Green #036A3E
    COLUMN_TITLE_COLOR = (83, 33, 32) # Dark Rust/Brown #532120
    DARK_TEXT = (25, 25, 25)          # Almost black for dishes
    HEADER_TEXT = (10, 10, 10)        # Deep black for category tags
    DIVIDER_COLOR = (218, 203, 178)   # Subtle beige border/divider
    MUTED_TEXT = (130, 120, 105)      # Muted gray-brown for footer

    COL1_CENTER = 283
    COL2_CENTER = 810
    COL_MAX_WIDTH = 430

    FONTE_BOLD = ("segoeuib.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf")
    FONTE_REGULAR = ("segoeui.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")

    @classmethod
    def _obter_fonte(cls, nomes_arquivo, tamanho: int) -> ImageFont.FreeTypeFont:
        candidatos = (nomes_arquivo,) if isinstance(nomes_arquivo, str) else tuple(nomes_arquivo)
        for nome_arquivo in candidatos:
            caminhos = [
                os.path.join(r"C:\Windows\Fonts", nome_arquivo),
                os.path.join("/usr/share/fonts/truetype/dejavu", nome_arquivo),
                os.path.join("/usr/share/fonts/truetype/liberation", nome_arquivo),
                nome_arquivo,
            ]
            for p in caminhos:
                if os.path.exists(p):
                    try:
                        return ImageFont.truetype(p, tamanho)
                    except Exception:
                        pass
        return ImageFont.load_default()

    @classmethod
    def _wrap_texto(cls, texto: str, fonte: ImageFont.FreeTypeFont, max_w: int, draw: ImageDraw.ImageDraw) -> List[str]:
        palavras = texto.split()
        if not palavras:
            return []
        linhas = []
        linha_atual = palavras[0]
        for p in palavras[1:]:
            teste = f"{linha_atual} {p}"
            bbox = draw.textbbox((0, 0), teste, font=fonte)
            if (bbox[2] - bbox[0]) <= max_w:
                linha_atual = teste
            else:
                linhas.append(linha_atual)
                linha_atual = p
        linhas.append(linha_atual)
        return linhas

    @classmethod
    def _extrair_dados_refeicao(cls, cardapio: Optional[CardapioRefeicao]) -> List[Tuple[str, str]]:
        if not cardapio:
            return [("STATUS", "Turno Não Ofertado / Fechado")]

        # 1. Proteína
        prot_nome = cardapio.proteina_principal.nome if cardapio.proteina_principal else "-"
        if cardapio.proteina_secundaria:
            prot_nome = f"{prot_nome} ou {cardapio.proteina_secundaria.nome}"

        # 2. Vegano
        veg_nome = cardapio.opcao_vegana.nome if cardapio.opcao_vegana else "-"

        # 3. Guarnição
        guarn_nome = cardapio.guarnicao.nome if cardapio.guarnicao else "-"

        # 4. Acompanhamentos
        acomps = [a.nome for a in cardapio.acompanhamentos.all()]
        if not acomps:
            acomp_str = "Arroz branco ou integral e feijão"
        elif len(acomps) == 1:
            acomp_str = acomps[0]
        elif len(acomps) == 2:
            acomp_str = f"{acomps[0]} e {acomps[1]}"
        else:
            acomp_str = f"{acomps[0]}, {acomps[1]} e {acomps[2]}"

        # 5. Saladas
        saladas = [s.nome for s in cardapio.saladas.all()]
        salada_str = "\n".join(saladas) if saladas else "Mix de folhas frescas"

        # 6. Bebida
        bebidas = [b.nome for b in cardapio.bebidas.all()]
        if not bebidas and cardapio.bebida:
            bebidas = [cardapio.bebida.nome]
        bebida_str = ", ".join(bebidas) if bebidas else "Suco de Frutas"

        # 7. Sobremesa
        sobremesas = [f.nome for f in cardapio.sobremesas.all()]
        if not sobremesas and cardapio.fruta:
            sobremesas = [cardapio.fruta.nome]
        sobremesa_str = ", ".join(sobremesas) if sobremesas else "Fruta da Estação"

        return [
            ("PROTEÍNA", prot_nome),
            ("VEGANO", veg_nome),
            ("GUARNIÇÃO", guarn_nome),
            ("ACOMPANHAMENTO", acomp_str),
            ("SALADA", salada_str),
            ("BEBIDA", bebida_str),
            ("SOBREMESA", sobremesa_str),
        ]

    @classmethod
    def gerar_imagem_cardapio_dia(cls, data_refeicao: date) -> Image.Image:
        """
        Gera a imagem de 1080x1350 com Almoço e Jantar do dia especificado.
        """
        img = Image.new("RGB", (cls.WIDTH, cls.HEIGHT), cls.BG_COLOR)
        draw = ImageDraw.Draw(img)

        # Carrega fontes com fallback
        font_date = cls._obter_fonte(cls.FONTE_BOLD, 30)
        font_day = cls._obter_fonte(cls.FONTE_BOLD, 56)
        font_col_title = cls._obter_fonte(cls.FONTE_BOLD, 40)
        font_category = cls._obter_fonte(cls.FONTE_BOLD, 24)
        font_item = cls._obter_fonte(cls.FONTE_REGULAR, 22)
        font_footer = cls._obter_fonte(cls.FONTE_REGULAR, 18)
        font_kcal = cls._obter_fonte(cls.FONTE_BOLD, 16)

        # 1. Data Superior Esquerda
        data_str = data_refeicao.strftime("%d/%m/%Y")
        draw.text((45, 35), data_str, fill=(35, 35, 35), font=font_date)

        # 2. Dia da Semana (Topo Centralizado em Verde Institucional)
        dia_semana_nome = DIAS_SEMANA_PT.get(data_refeicao.weekday(), "CARDÁPIO DO DIA")
        bbox_day = draw.textbbox((0, 0), dia_semana_nome, font=font_day)
        day_w = bbox_day[2] - bbox_day[0]
        draw.text(((cls.WIDTH - day_w) // 2, 70), dia_semana_nome, fill=cls.PRIMARY_GREEN, font=font_day)

        # 3. Linha divisória vertical entre colunas
        draw.line([(540, 185), (540, 1260)], fill=cls.DIVIDER_COLOR, width=2)

        # 4. Títulos das Colunas (Almoço & Jantar)
        bbox_almoco = draw.textbbox((0, 0), "ALMOÇO", font=font_col_title)
        draw.text(
            (cls.COL1_CENTER - (bbox_almoco[2] - bbox_almoco[0]) // 2, 190),
            "ALMOÇO",
            fill=cls.COLUMN_TITLE_COLOR,
            font=font_col_title,
        )

        bbox_jantar = draw.textbbox((0, 0), "JANTAR", font=font_col_title)
        draw.text(
            (cls.COL2_CENTER - (bbox_jantar[2] - bbox_jantar[0]) // 2, 190),
            "JANTAR",
            fill=cls.COLUMN_TITLE_COLOR,
            font=font_col_title,
        )

        # 5. Busca refeições no banco em consulta única com relações pré-carregadas
        cardapios_dia = {
            c.tipo_refeicao: c
            for c in CardapioRefeicao.objects.select_related(
                "proteina_principal",
                "proteina_secundaria",
                "opcao_vegana",
                "guarnicao",
                "bebida",
                "fruta",
            )
            .prefetch_related("acompanhamentos", "saladas", "bebidas", "sobremesas")
            .filter(
                data_refeicao=data_refeicao,
                tipo_refeicao__in=[TipoRefeicao.ALMOCO, TipoRefeicao.JANTAR],
            )
        }
        cardapio_almoco = cardapios_dia.get(TipoRefeicao.ALMOCO)
        cardapio_jantar = cardapios_dia.get(TipoRefeicao.JANTAR)

        dados_almoco = cls._extrair_dados_refeicao(cardapio_almoco)
        dados_jantar = cls._extrair_dados_refeicao(cardapio_jantar)

        # Posições verticais padrão alinhadas exatamente com o modelo
        y_starts = [272, 412, 562, 692, 862, 1032, 1152]

        # Renderização Coluna 1 (Almoço)
        for (cat, content), cur_y in zip(dados_almoco, y_starts):
            bbox_cat = draw.textbbox((0, 0), cat, font=font_category)
            cat_w = bbox_cat[2] - bbox_cat[0]
            draw.text((cls.COL1_CENTER - cat_w // 2, cur_y), cat, fill=cls.HEADER_TEXT, font=font_category)

            linhas = []
            for pedaco in content.split("\n"):
                linhas.extend(cls._wrap_texto(pedaco, font_item, cls.COL_MAX_WIDTH, draw))

            y_item = cur_y + 40
            for l in linhas:
                bbox_l = draw.textbbox((0, 0), l, font=font_item)
                l_w = bbox_l[2] - bbox_l[0]
                draw.text((cls.COL1_CENTER - l_w // 2, y_item), l, fill=cls.DARK_TEXT, font=font_item)
                y_item += 28

        # Badge de calorias almoço
        if cardapio_almoco:
            kcal_str = f"~{int(cardapio_almoco.calorias_totais)} kcal"
            bbox_k = draw.textbbox((0, 0), kcal_str, font=font_kcal)
            draw.text((cls.COL1_CENTER - (bbox_k[2] - bbox_k[0]) // 2, 1245), kcal_str, fill=cls.PRIMARY_GREEN, font=font_kcal)

        # Renderização Coluna 2 (Jantar)
        for (cat, content), cur_y in zip(dados_jantar, y_starts):
            bbox_cat = draw.textbbox((0, 0), cat, font=font_category)
            cat_w = bbox_cat[2] - bbox_cat[0]
            draw.text((cls.COL2_CENTER - cat_w // 2, cur_y), cat, fill=cls.HEADER_TEXT, font=font_category)

            linhas = []
            for pedaco in content.split("\n"):
                linhas.extend(cls._wrap_texto(pedaco, font_item, cls.COL_MAX_WIDTH, draw))

            y_item = cur_y + 40
            for l in linhas:
                bbox_l = draw.textbbox((0, 0), l, font=font_item)
                l_w = bbox_l[2] - bbox_l[0]
                draw.text((cls.COL2_CENTER - l_w // 2, y_item), l, fill=cls.DARK_TEXT, font=font_item)
                y_item += 28

        # Badge de calorias jantar
        if cardapio_jantar:
            kcal_str = f"~{int(cardapio_jantar.calorias_totais)} kcal"
            bbox_k = draw.textbbox((0, 0), kcal_str, font=font_kcal)
            draw.text((cls.COL2_CENTER - (bbox_k[2] - bbox_k[0]) // 2, 1245), kcal_str, fill=cls.PRIMARY_GREEN, font=font_kcal)

        # 6. Rodapé Institucional
        footer_text = "BANDEX • RESTAURANTE UNIVERSITÁRIO"
        bbox_foot = draw.textbbox((0, 0), footer_text, font=font_footer)
        foot_w = bbox_foot[2] - bbox_foot[0]
        draw.text(((cls.WIDTH - foot_w) // 2, 1295), footer_text, fill=cls.MUTED_TEXT, font=font_footer)

        return img

    @classmethod
    def gerar_bytes_imagem(cls, data_refeicao: date) -> bytes:
        img = cls.gerar_imagem_cardapio_dia(data_refeicao)
        buffer = io.BytesIO()
        img.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()

    @classmethod
    def gerar_zip_semana(cls, data_inicio: date) -> bytes:
        """
        Gera um arquivo .zip contendo as 7 imagens do feed (Segunda a Domingo).
        """
        # Garante que começa na segunda-feira
        data_segunda = data_inicio - timedelta(days=data_inicio.weekday())

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            dias_nomes = ["01_segunda", "02_terca", "03_quarta", "04_quinta", "05_sexta", "06_sabado", "07_domingo"]
            for i in range(7):
                dia = data_segunda + timedelta(days=i)
                img_bytes = cls.gerar_bytes_imagem(dia)
                nome_arquivo = f"{dias_nomes[i]}_{dia.strftime('%d-%m-%Y')}.png"
                zip_file.writestr(nome_arquivo, img_bytes)

        return zip_buffer.getvalue()

    @classmethod
    def gerar_cardapios_semana_falsos(cls, data_inicio: Optional[date] = None) -> List[CardapioRefeicao]:
        """
        Gera e popula o banco de dados com cardápios ricos e realistas para os 7 dias
        da próxima semana (Segunda a Domingo), Almoço e Jantar.
        """
        if not data_inicio:
            hoje = timezone.localtime(timezone.now()).date()
            # Próxima segunda-feira
            dias_ate_segunda = (7 - hoje.weekday()) % 7
            if dias_ate_segunda == 0:
                dias_ate_segunda = 7
            data_inicio = hoje + timedelta(days=dias_ate_segunda)
        else:
            data_inicio = data_inicio - timedelta(days=data_inicio.weekday())

        # Cardápio semanal brasileiro de bandejão pré-planejado
        semana_cardapios = [
            # Segunda-Feira
            {
                "almoco": {
                    "prot": ("Picadinho de Carne ao Molho", Decimal("290.00")),
                    "prot_sec": ("Iscas de Frango Acebolado", Decimal("260.00")),
                    "veg": ("Feijão Branco Refogado com Legumes", Decimal("210.00")),
                    "guarn": ("Farofa Tradicional de Milho", Decimal("160.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Preto Carioca", Decimal("130.00"))],
                    "saladas": [("Mix de Folhas com Rúcula", Decimal("25.00")), ("Abobrinha Grelhada com Ervas", Decimal("45.00"))],
                    "bebida": ("Refresco de Frutas Cítricas", Decimal("60.00")),
                    "fruta": ("Laranja Pera Fatiada", Decimal("65.00")),
                },
                "jantar": {
                    "prot": ("Lombinho ao Molho Barbecue", Decimal("320.00")),
                    "prot_sec": ("Omelete de Forno com Queijo", Decimal("240.00")),
                    "veg": ("Falafel Assado com Tahine", Decimal("230.00")),
                    "guarn": ("Purê de Batata Doce Aveludado", Decimal("150.00")),
                    "acomps": [("Arroz Integral com Gergelim", Decimal("150.00")), ("Feijão Preto Carioca", Decimal("130.00"))],
                    "saladas": [("Mix de Folhas Frescas", Decimal("20.00")), ("Salada de Cenoura Ralada", Decimal("35.00"))],
                    "bebida": ("Refresco de Abacaxi com Hortelã", Decimal("60.00")),
                    "fruta": ("Maçã Gala", Decimal("70.00")),
                },
            },
            # Terça-Feira
            {
                "almoco": {
                    "prot": ("Strogonoff Clássico de Carne", Decimal("330.00")),
                    "prot_sec": ("Filé de Frango Grelhado", Decimal("250.00")),
                    "veg": ("Estrogonofe de Cogumelos Shimeji", Decimal("220.00")),
                    "guarn": ("Batata Rústica Assada com Alecrim", Decimal("160.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Carioca Especial", Decimal("125.00"))],
                    "saladas": [("Alface Americana e Tomate", Decimal("25.00")), ("Beterraba Cozida com Cheiro Verde", Decimal("40.00"))],
                    "bebida": ("Suco Natural de Maracujá", Decimal("75.00")),
                    "fruta": ("Banana Prata", Decimal("75.00")),
                },
                "jantar": {
                    "prot": ("Carne Moída com Batatas e Ervilhas", Decimal("280.00")),
                    "prot_sec": None,
                    "veg": ("Quibe de Soja Assado com Hortelã", Decimal("210.00")),
                    "guarn": ("Macarrão Alho e Óleo com Ervas", Decimal("180.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Fradinho Temperado", Decimal("120.00"))],
                    "saladas": [("Mix de Folhas e Pepino Japonês", Decimal("20.00")), ("Tomate em Rodelas com Orégano", Decimal("30.00"))],
                    "bebida": ("Chá Mate Gelado com Limão", Decimal("40.00")),
                    "fruta": ("Melão Fatiado", Decimal("55.00")),
                },
            },
            # Quarta-Feira (Dia da Feijoada)
            {
                "almoco": {
                    "prot": ("Feijoada Tradicional Completa", Decimal("380.00")),
                    "prot_sec": ("Bisteca Suína Grelhada", Decimal("310.00")),
                    "veg": ("Feijoada Vegana com Tofu Defumado", Decimal("230.00")),
                    "guarn": ("Couve Refogada no Azeite", Decimal("90.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Farofa Crocante de Alho", Decimal("170.00"))],
                    "saladas": [("Salada de Vinagrete Fresco", Decimal("35.00")), ("Mix de Folhas Nobres", Decimal("20.00"))],
                    "bebida": ("Suco Natural de Laranja 250ml", Decimal("95.00")),
                    "fruta": ("Laranja Pera em Rodelas", Decimal("60.00")),
                },
                "jantar": {
                    "prot": ("Frango Xadrez com Pimentões", Decimal("270.00")),
                    "prot_sec": None,
                    "veg": ("Yakisoba Vegano de Legumes", Decimal("220.00")),
                    "guarn": ("Batata Souté com Salsinha", Decimal("140.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Carioca", Decimal("125.00"))],
                    "saladas": [("Acelga Fatiada com Gergelim", Decimal("25.00")), ("Cenoura Cozida no Vapor", Decimal("35.00"))],
                    "bebida": ("Suco de Uva Integral Diluído", Decimal("70.00")),
                    "fruta": ("Melancia em Fatias", Decimal("55.00")),
                },
            },
            # Quinta-Feira
            {
                "almoco": {
                    "prot": ("Filé de Peixe ao Molho de Ervas", Decimal("250.00")),
                    "prot_sec": ("Iscas de Carne com Cebola", Decimal("280.00")),
                    "veg": ("Moqueca de Grão-de-Bico com Dendê", Decimal("230.00")),
                    "guarn": ("Pirão de Peixe Tradicional", Decimal("160.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Preto Carioca", Decimal("130.00"))],
                    "saladas": [("Salada de Repolho Bicolor", Decimal("25.00")), ("Tomate Italiano", Decimal("25.00"))],
                    "bebida": ("Suco de Goiaba 250ml", Decimal("80.00")),
                    "fruta": ("Abacaxi em Fatias", Decimal("60.00")),
                },
                "jantar": {
                    "prot": ("Almôndegas ao Molho Sugo", Decimal("290.00")),
                    "prot_sec": None,
                    "veg": ("Almôndegas de Lentilha ao Pomodoro", Decimal("200.00")),
                    "guarn": ("Purê de Mandioquinha Cremoso", Decimal("150.00")),
                    "acomps": [("Arroz Integral com Linhaça", Decimal("150.00")), ("Feijão Preto", Decimal("130.00"))],
                    "saladas": [("Mix de Folhas Verdes", Decimal("20.00")), ("Salada de Rabanete com Limão", Decimal("20.00"))],
                    "bebida": ("Refresco de Limonada Suíça", Decimal("50.00")),
                    "fruta": ("Tangerina Ponkan", Decimal("60.00")),
                },
            },
            # Sexta-Feira
            {
                "almoco": {
                    "prot": ("Bife de Alcatra Acebolado", Decimal("310.00")),
                    "prot_sec": ("Sobrecoxa Assada Dourada", Decimal("280.00")),
                    "veg": ("Hambúrguer Artesanal de Grão-de-Bico", Decimal("220.00")),
                    "guarn": ("Batata Rústica ao Forno", Decimal("160.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Carioca Especial", Decimal("125.00"))],
                    "saladas": [("Salada Tropical com Manga", Decimal("40.00")), ("Mix de Folhas", Decimal("20.00"))],
                    "bebida": ("Suco de Caju 250ml", Decimal("85.00")),
                    "fruta": ("Pera Willians", Decimal("65.00")),
                },
                "jantar": {
                    "prot": ("Escondidinho de Frango Desfiado", Decimal("320.00")),
                    "prot_sec": None,
                    "veg": ("Escondidinho de Cogumelos com Mandioca", Decimal("240.00")),
                    "guarn": ("Farofa Rica de Cenoura e Ovos", Decimal("165.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Carioca", Decimal("125.00"))],
                    "saladas": [("Alface Crespa e Roxa", Decimal("20.00")), ("Beterraba Cozida", Decimal("35.00"))],
                    "bebida": ("Refresco de Maracujá", Decimal("65.00")),
                    "fruta": ("Maçã Fuji", Decimal("70.00")),
                },
            },
            # Sábado
            {
                "almoco": {
                    "prot": ("Costelinha Suína ao Forno com Limão", Decimal("340.00")),
                    "prot_sec": ("Peito de Frango Empanado", Decimal("270.00")),
                    "veg": ("Bobó Vegano de Palmito Pupunha", Decimal("210.00")),
                    "guarn": ("Mandioca Cozida na Manteiga de Garrafa", Decimal("170.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Preto", Decimal("130.00"))],
                    "saladas": [("Mix de Folhas com Tomate Cereja", Decimal("25.00")), ("Chuchu ao Vapor Temperado", Decimal("30.00"))],
                    "bebida": ("Suco Natural de Acerola", Decimal("70.00")),
                    "fruta": ("Mamão Papaya com Gotas de Limão", Decimal("60.00")),
                },
                "jantar": {
                    "prot": ("Iscas de Carne Bovina Salteadas", Decimal("280.00")),
                    "prot_sec": None,
                    "veg": ("Tofu Salteado com Brócolis e Shoyu", Decimal("190.00")),
                    "guarn": ("Polenta Cremosa com Parmesão", Decimal("160.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Carioca", Decimal("125.00"))],
                    "saladas": [("Salada de Folhas Verdes", Decimal("20.00")), ("Pepino com Ervas", Decimal("20.00"))],
                    "bebida": ("Chá Gelado de Pêssego", Decimal("50.00")),
                    "fruta": ("Banana Prata", Decimal("75.00")),
                },
            },
            # Domingo
            {
                "almoco": {
                    "prot": ("Frango Assado Especial de Domingo", Decimal("290.00")),
                    "prot_sec": ("Carne de Panela com Molho Rústico", Decimal("310.00")),
                    "veg": ("Risoto Vegano de Cogumelos Frescos", Decimal("230.00")),
                    "guarn": ("Legumes Assados com Azeite e Ervas", Decimal("130.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Carioca Especial", Decimal("125.00"))],
                    "saladas": [("Mix de Folhas Nobres", Decimal("20.00")), ("Tomate Caqui com Manjericão", Decimal("30.00"))],
                    "bebida": ("Suco de Uva Natural 250ml", Decimal("90.00")),
                    "fruta": ("Melancia Fatiada Gelada", Decimal("55.00")),
                },
                "jantar": {
                    "prot": ("Sopa Creme de Frango com Mandioca", Decimal("240.00")),
                    "prot_sec": None,
                    "veg": ("Sopa Creme de Legumes com Croutons", Decimal("180.00")),
                    "guarn": ("Torradas Artesanais com Ervas", Decimal("120.00")),
                    "acomps": [("Arroz Branco Agulhinha", Decimal("160.00")), ("Feijão Preto Carioca", Decimal("130.00"))],
                    "saladas": [("Mix de Folhas Leves", Decimal("20.00")), ("Cenoura Baby Cozida", Decimal("30.00"))],
                    "bebida": ("Chá de Camomila Gelado com Maçã", Decimal("35.00")),
                    "fruta": ("Maçã Gala", Decimal("70.00")),
                },
            },
        ]

        cardapios_criados = []

        def _get_ou_cria_comp(nome, tipo, kcal):
            c, _ = ComponenteCardapio.objects.get_or_create(
                nome=nome,
                tipo=tipo,
                defaults={
                    "valor_energetico_kcal": kcal,
                    "ingredientes": obter_ingredientes_padrao(nome, tipo),
                    "ativo": True,
                },
            )
            if not c.ingredientes:
                c.ingredientes = obter_ingredientes_padrao(nome, tipo)
                c.save(update_fields=["ingredientes"])
            return c

        for i, config_dia in enumerate(semana_cardapios):
            dia = data_inicio + timedelta(days=i)

            # 1. Almoço
            a = config_dia["almoco"]
            p1 = _get_ou_cria_comp(a["prot"][0], TipoComponenteCardapio.PROTEINA, a["prot"][1])
            p2 = _get_ou_cria_comp(a["prot_sec"][0], TipoComponenteCardapio.PROTEINA, a["prot_sec"][1]) if a["prot_sec"] else None
            veg = _get_ou_cria_comp(a["veg"][0], TipoComponenteCardapio.VEGANO, a["veg"][1])
            guarn = _get_ou_cria_comp(a["guarn"][0], TipoComponenteCardapio.GUARNICAO, a["guarn"][1])
            acomps = [_get_ou_cria_comp(n, TipoComponenteCardapio.ACOMPANHAMENTO, k) for n, k in a["acomps"]]
            saladas = [_get_ou_cria_comp(n, TipoComponenteCardapio.SALADA, k) for n, k in a["saladas"]]
            bebida = _get_ou_cria_comp(a["bebida"][0], TipoComponenteCardapio.BEBIDA, a["bebida"][1])
            fruta = _get_ou_cria_comp(a["fruta"][0], TipoComponenteCardapio.FRUTA, a["fruta"][1])

            c_almoco = MenuService.salvar_ou_atualizar_cardapio(
                data_refeicao=dia,
                tipo_refeicao=TipoRefeicao.ALMOCO,
                proteina_principal=p1,
                opcao_vegana=veg,
                guarnicao=guarn,
                bebida=bebida,
                fruta=fruta,
                acompanhamentos=acomps,
                saladas=saladas,
                proteina_secundaria=p2,
                bebidas=[bebida],
                sobremesas=[fruta],
            )
            cardapios_criados.append(c_almoco)

            # 2. Jantar
            j = config_dia["jantar"]
            pj1 = _get_ou_cria_comp(j["prot"][0], TipoComponenteCardapio.PROTEINA, j["prot"][1])
            pj2 = _get_ou_cria_comp(j["prot_sec"][0], TipoComponenteCardapio.PROTEINA, j["prot_sec"][1]) if j["prot_sec"] else None
            vegj = _get_ou_cria_comp(j["veg"][0], TipoComponenteCardapio.VEGANO, j["veg"][1])
            guarnj = _get_ou_cria_comp(j["guarn"][0], TipoComponenteCardapio.GUARNICAO, j["guarn"][1])
            acompsj = [_get_ou_cria_comp(n, TipoComponenteCardapio.ACOMPANHAMENTO, k) for n, k in j["acomps"]]
            saladasj = [_get_ou_cria_comp(n, TipoComponenteCardapio.SALADA, k) for n, k in j["saladas"]]
            bebidaj = _get_ou_cria_comp(j["bebida"][0], TipoComponenteCardapio.BEBIDA, j["bebida"][1])
            frutaj = _get_ou_cria_comp(j["fruta"][0], TipoComponenteCardapio.FRUTA, j["fruta"][1])

            c_jantar = MenuService.salvar_ou_atualizar_cardapio(
                data_refeicao=dia,
                tipo_refeicao=TipoRefeicao.JANTAR,
                proteina_principal=pj1,
                opcao_vegana=vegj,
                guarnicao=guarnj,
                bebida=bebidaj,
                fruta=frutaj,
                acompanhamentos=acompsj,
                saladas=saladasj,
                proteina_secundaria=pj2,
                bebidas=[bebidaj],
                sobremesas=[frutaj],
            )
            cardapios_criados.append(c_jantar)

        return cardapios_criados
