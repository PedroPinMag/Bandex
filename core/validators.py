import re
from django.core.exceptions import ValidationError

REGEX_MATRICULA = re.compile(r"\A[0-9]{1,11}\Z")


def validar_matricula_estrita(valor: str) -> None:
    """
    Validador estrito para a matrícula do estudante.
    A matrícula deve ser composta exclusivamente por 1 a 11 dígitos numéricos (0-9).
    A representação em string é preservada integralmente:
    '1' é rigorosamente diferente de '00000000001'.
    """
    if not isinstance(valor, str):
        raise ValidationError("A matrícula deve ser fornecida como texto (string).")
    if not REGEX_MATRICULA.fullmatch(valor):
        raise ValidationError(
            "A matrícula deve conter exclusivamente de 1 a 11 dígitos numéricos (0-9), "
            "preservando rigorosamente zeros à esquerda."
        )
