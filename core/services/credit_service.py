import base64
import io
import qrcode
from decimal import Decimal
from typing import Optional, Tuple
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from core.constants import TipoTransacao
from core.models import Estudante, TransacaoFinanceira
from core.validators import validar_matricula_estrita


class CreditService:
    @staticmethod
    def processar_foto_base64(foto_base64: str, matricula: str) -> Optional[ContentFile]:
        """
        Converte uma string Base64 originada de HTML5 Canvas/Webcam
        em um ContentFile pronto para ser salvo em ImageField.
        """
        if not foto_base64 or not isinstance(foto_base64, str):
            return None

        # Remove header 'data:image/jpeg;base64,' se presente
        if "," in foto_base64:
            foto_base64 = foto_base64.split(",", 1)[1]

        try:
            dados_binarios = base64.b64decode(foto_base64)
            timestamp = int(timezone.now().timestamp())
            nome_arquivo = f"webcam_{matricula}_{timestamp}.jpg"
            return ContentFile(dados_binarios, name=nome_arquivo)
        except Exception as e:
            raise ValidationError(f"Falha ao decodificar imagem Base64 da webcam: {e}")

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

        valor_decimal = Decimal(str(valor))
        if valor_decimal <= Decimal("0.00"):
            raise ValidationError("O valor da recarga deve ser estritamente superior a R$ 0,00.")

        estudante = Estudante.objects.select_for_update().filter(matricula=matricula).first()
        if not estudante:
            raise ValidationError(f"Estudante com matrícula '{matricula}' não encontrado.")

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
            codigo_documento=codigo_documento.strip(),
            operador=operador,
        )

        return estudante, transacao
