import base64
import io
import re
import qrcode
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional, Tuple
from PIL import Image
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from core.constants import TipoTransacao
from core.models import Estudante, TransacaoFinanceira
from core.validators import validar_matricula_estrita

MAX_WEBCAM_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


class CreditService:
    @staticmethod
    def processar_foto_base64(foto_base64: str, matricula: str) -> Optional[ContentFile]:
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
        except Exception as e:
            raise ValidationError(f"Falha ao decodificar imagem Base64 da webcam: {e}")

        if len(dados_binarios) > MAX_WEBCAM_IMAGE_BYTES:
            raise ValidationError("A foto enviada excede o limite máximo permitido (5 MB).")

        try:
            with Image.open(io.BytesIO(dados_binarios)) as img:
                img.verify()
                formato = (img.format or "JPEG").lower()
        except Exception:
            raise ValidationError("O arquivo enviado não é uma imagem válida.")

        extensao = "jpg" if formato == "jpeg" else ("png" if formato == "png" else "jpg")
        matricula_segura = re.sub(r"[^0-9A-Za-z_-]", "", str(matricula or ""))[:20] or "aluno"
        timestamp = int(timezone.now().timestamp())
        nome_arquivo = f"webcam_{matricula_segura}_{timestamp}.{extensao}"
        return ContentFile(dados_binarios, name=nome_arquivo)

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

        doc_limpo = codigo_documento.strip()

        try:
            valor_decimal = Decimal(str(valor))
        except (InvalidOperation, ValueError):
            raise ValidationError("Valor da recarga inválido.")

        if not valor_decimal.is_finite() or valor_decimal <= Decimal("0.00"):
            raise ValidationError("O valor da recarga deve ser um número finito estritamente superior a R$ 0,00.")

        valor_decimal = valor_decimal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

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

        estudante.saldo = saldo_posterior
        estudante.save(update_fields=["saldo", "atualizado_em"])

        transacao = TransacaoFinanceira.objects.create(
            estudante=estudante,
            tipo=TipoTransacao.RECARGA,
            valor=valor_decimal,
            saldo_anterior=saldo_anterior,
            saldo_posterior=saldo_posterior,
            codigo_documento=doc_limpo,
            operador=operador,
        )

        return estudante, transacao
