import base64
import io
import re
import uuid
import qrcode
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional, Tuple
from PIL import Image, ImageOps
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from core.constants import TipoTransacao
from core.models import Estudante, TransacaoFinanceira
from core.validators import validar_matricula_estrita

MAX_WEBCAM_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_DIM = 4096
MAX_IMAGE_PIXELS = 16_000_000
MAX_RECARGA_VALOR = Decimal("1000.00")
MAX_SALDO_ESTUDANTE = Decimal("9999.99")


class CreditService:
    @staticmethod
    def sanitizar_imagem_bytes(
        dados_binarios: bytes,
        max_bytes: int = MAX_WEBCAM_IMAGE_BYTES,
    ) -> ContentFile:
        """
        Valida formato (JPEG/PNG/WEBP), dimensões máximas (anti-decompression bomb) e
        re-encoda a imagem em JPEG limpo (removendo EXIF/GPS e dados anexos).
        """
        if not dados_binarios or len(dados_binarios) > max_bytes:
            raise ValidationError("A foto enviada excede o limite máximo permitido (5 MB) ou está vazia.")

        try:
            with Image.open(io.BytesIO(dados_binarios)) as img:
                formato = (img.format or "").upper()
                if formato not in ALLOWED_IMAGE_FORMATS:
                    raise ValidationError("Formato de imagem não permitido. Utilize apenas JPEG, PNG ou WEBP.")
                largura, altura = img.size
                if largura <= 0 or altura <= 0 or largura > MAX_IMAGE_DIM or altura > MAX_IMAGE_DIM or (largura * altura) > MAX_IMAGE_PIXELS:
                    raise ValidationError("As dimensões da imagem excedem o limite máximo suportado.")
                img.verify()

            with Image.open(io.BytesIO(dados_binarios)) as img_reabrir:
                img_norm = ImageOps.exif_transpose(img_reabrir)
                if img_norm.mode != "RGB":
                    img_norm = img_norm.convert("RGB")
                img_norm.thumbnail((800, 800))
                out = io.BytesIO()
                img_norm.save(out, format="JPEG", quality=85, optimize=True)
        except ValidationError:
            raise
        except Exception:
            raise ValidationError("O arquivo enviado não é uma imagem válida.")

        nome_arquivo = f"webcam_{uuid.uuid4().hex}.jpg"
        return ContentFile(out.getvalue(), name=nome_arquivo)

    @staticmethod
    def processar_foto_base64(foto_base64: str, matricula: str = "") -> Optional[ContentFile]:
        """
        Converte uma string Base64 originada de HTML5 Canvas/Webcam
        em um ContentFile validado via Pillow, pronto para ser salvo em ImageField.
        """
        if not foto_base64 or not isinstance(foto_base64, str):
            return None

        # Remove header 'data:image/jpeg;base64,' se presente
        payload = foto_base64.split(",", 1)[1] if "," in foto_base64 else foto_base64

        # Estimativa rápida de tamanho antes de alocar bytes decodificados
        if len(payload) > int(MAX_WEBCAM_IMAGE_BYTES * 1.4):
            raise ValidationError("A foto enviada excede o limite máximo permitido (5 MB).")

        try:
            dados_binarios = base64.b64decode(payload, validate=True)
        except Exception:
            raise ValidationError("Imagem Base64 inválida ou corrompida.")

        return CreditService.sanitizar_imagem_bytes(dados_binarios, max_bytes=MAX_WEBCAM_IMAGE_BYTES)

    @staticmethod
    def gerar_qrcode_cartao_base64(matricula: str) -> str:
        """
        Gera o QR Code contendo a string exata da matrícula (sem alterar zeros à esquerda)
        e retorna em string Base64 para exibição e impressão no navegador.
        """
        validar_matricula_estrita(matricula)
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=3,
        )
        qr.add_data(matricula)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        img_b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
        return f"data:image/png;base64,{img_b64}"

    @classmethod
    @transaction.atomic
    def adicionar_saldo(
        cls,
        matricula: str,
        valor: Decimal,
        codigo_documento: str,
        operador=None,
    ) -> Tuple[Estudante, TransacaoFinanceira]:
        """
        Adiciona saldo ao cartão do estudante a partir da sua matrícula.
        O código_documento é estritamente obrigatório (ex: número da GRU, comprovante bancário).
        """
        if not codigo_documento or not isinstance(codigo_documento, str) or not codigo_documento.strip():
            raise ValidationError("O código do documento/comprovante é obrigatório para registrar a recarga.")

        doc_limpo = re.sub(r"\s+", " ", codigo_documento.strip()).upper()

        try:
            valor_decimal = Decimal(str(valor))
        except (InvalidOperation, ValueError):
            raise ValidationError("Valor da recarga inválido.")

        if not valor_decimal.is_finite():
            raise ValidationError("O valor da recarga deve ser um número finito.")

        valor_decimal = valor_decimal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if valor_decimal <= Decimal("0.00"):
            raise ValidationError("O valor da recarga deve ser estritamente superior a R$ 0,00.")
        if valor_decimal > MAX_RECARGA_VALOR:
            raise ValidationError(f"O valor máximo por operação de recarga é R$ {MAX_RECARGA_VALOR:.2f}.")

        estudante = Estudante.objects.select_for_update().filter(matricula=matricula).first()
        if not estudante:
            raise ValidationError(f"Estudante com matrícula '{matricula}' não encontrado.")

        if TransacaoFinanceira.objects.filter(
            tipo=TipoTransacao.RECARGA,
            codigo_documento=doc_limpo,
        ).exists():
            raise ValidationError(
                f"O comprovante '{doc_limpo}' já foi utilizado em uma recarga anterior."
            )

        saldo_anterior = estudante.saldo
        saldo_posterior = saldo_anterior + valor_decimal
        if saldo_posterior > MAX_SALDO_ESTUDANTE:
            raise ValidationError(
                f"Esta recarga ultrapassaria o teto máximo permitido de saldo (R$ {MAX_SALDO_ESTUDANTE:.2f})."
            )

        Estudante.objects.filter(pk=estudante.pk).update(
            saldo=F("saldo") + valor_decimal,
            atualizado_em=timezone.now(),
        )
        estudante.refresh_from_db(fields=["saldo", "atualizado_em"])

        try:
            with transaction.atomic():
                transacao = TransacaoFinanceira.objects.create(
                    estudante=estudante,
                    tipo=TipoTransacao.RECARGA,
                    valor=valor_decimal,
                    saldo_anterior=saldo_anterior,
                    saldo_posterior=saldo_anterior + valor_decimal,
                    codigo_documento=doc_limpo,
                    operador=operador,
                )
        except IntegrityError:
            raise ValidationError(
                f"O comprovante '{doc_limpo}' já foi utilizado em uma recarga anterior."
            )

        return estudante, transacao

    @classmethod
    @transaction.atomic
    def estornar_transacao(
        cls,
        transacao_id: int,
        operador,
        motivo: str,
    ) -> Tuple[Estudante, TransacaoFinanceira]:
        """
        Estorna uma transação financeira (RECARGA ou DEBITO_REFEICAO) de forma 100% append-only,
        gerando um novo lançamento AJUSTE_ESTORNO com valor > 0 e saldo_anterior/saldo_posterior auditados.
        """
        motivo_limpo = (motivo or "").strip()
        if len(motivo_limpo) < 5:
            raise ValidationError("Informe um motivo detalhado (mínimo 5 caracteres) para o estorno.")
        if operador is None:
            raise ValidationError("Operador obrigatório para realizar estorno financeiro.")

        orig = TransacaoFinanceira.objects.select_for_update().filter(pk=transacao_id).first()
        if not orig:
            raise ValidationError("Transação financeira não encontrada.")
        if orig.tipo == TipoTransacao.AJUSTE_ESTORNO:
            raise ValidationError("Não é permitido estornar um lançamento de estorno.")
        if orig.estornos.exists():
            raise ValidationError("Esta transação já foi estornada anteriormente.")

        estudante = Estudante.objects.select_for_update().get(pk=orig.estudante_id)
        saldo_anterior = estudante.saldo
        era_credito = orig.tipo == TipoTransacao.RECARGA or orig.saldo_posterior > orig.saldo_anterior

        if era_credito:
            if saldo_anterior < orig.valor:
                raise ValidationError(
                    f"Saldo atual do estudante (R$ {saldo_anterior:.2f}) é insuficiente para estornar esta recarga (R$ {orig.valor:.2f})."
                )
            saldo_posterior = saldo_anterior - orig.valor
            Estudante.objects.filter(pk=estudante.pk).update(
                saldo=F("saldo") - orig.valor,
                atualizado_em=timezone.now(),
            )
        else:
            saldo_posterior = saldo_anterior + orig.valor
            if saldo_posterior > MAX_SALDO_ESTUDANTE:
                raise ValidationError(
                    f"Este estorno ultrapassaria o teto máximo permitido de saldo (R$ {MAX_SALDO_ESTUDANTE:.2f})."
                )
            Estudante.objects.filter(pk=estudante.pk).update(
                saldo=F("saldo") + orig.valor,
                atualizado_em=timezone.now(),
            )

        estudante.refresh_from_db(fields=["saldo", "atualizado_em"])
        transacao_estorno = TransacaoFinanceira.objects.create(
            estudante=estudante,
            tipo=TipoTransacao.AJUSTE_ESTORNO,
            valor=orig.valor,
            saldo_anterior=saldo_anterior,
            saldo_posterior=saldo_posterior,
            codigo_documento=f"EST-{orig.pk}",
            transacao_origem=orig,
            motivo=motivo_limpo[:255],
            operador=operador,
        )
        return estudante, transacao_estorno

    @classmethod
    @transaction.atomic
    def ajustar_saldo(
        cls,
        matricula: str,
        valor: Decimal,
        operacao: str,
        codigo_documento: str,
        motivo: str,
        operador,
    ) -> Tuple[Estudante, TransacaoFinanceira]:
        """
        Realiza ajuste manual auditado (CREDITO ou DEBITO) usando TipoTransacao.AJUSTE_ESTORNO.
        """
        if operacao not in ("CREDITO", "DEBITO"):
            raise ValidationError("Operação de ajuste inválida. Use CREDITO ou DEBITO.")
        motivo_limpo = (motivo or "").strip()
        if len(motivo_limpo) < 5:
            raise ValidationError("Informe um motivo detalhado (mínimo 5 caracteres) para o ajuste.")

        try:
            valor_decimal = Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError):
            raise ValidationError("Valor do ajuste inválido.")

        if not valor_decimal.is_finite() or valor_decimal <= Decimal("0.00"):
            raise ValidationError("O valor do ajuste deve ser positivo.")

        estudante = Estudante.objects.select_for_update().filter(matricula=matricula).first()
        if not estudante:
            raise ValidationError(f"Estudante com matrícula '{matricula}' não encontrado.")

        saldo_anterior = estudante.saldo
        if operacao == "DEBITO":
            if saldo_anterior < valor_decimal:
                raise ValidationError("Saldo insuficiente para realizar o ajuste de débito.")
            saldo_posterior = saldo_anterior - valor_decimal
            Estudante.objects.filter(pk=estudante.pk).update(
                saldo=F("saldo") - valor_decimal,
                atualizado_em=timezone.now(),
            )
        else:
            saldo_posterior = saldo_anterior + valor_decimal
            if saldo_posterior > MAX_SALDO_ESTUDANTE:
                raise ValidationError("O ajuste ultrapassaria o teto máximo de saldo permitido.")
            Estudante.objects.filter(pk=estudante.pk).update(
                saldo=F("saldo") + valor_decimal,
                atualizado_em=timezone.now(),
            )

        estudante.refresh_from_db(fields=["saldo", "atualizado_em"])
        doc_limpo = re.sub(r"\s+", " ", (codigo_documento or "AJUSTE-ADMIN").strip()).upper()
        transacao = TransacaoFinanceira.objects.create(
            estudante=estudante,
            tipo=TipoTransacao.AJUSTE_ESTORNO,
            valor=valor_decimal,
            saldo_anterior=saldo_anterior,
            saldo_posterior=saldo_posterior,
            codigo_documento=doc_limpo[:120],
            motivo=motivo_limpo[:255],
            operador=operador,
        )
        return estudante, transacao
