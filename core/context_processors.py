from core.permissions import (
    _get_perfil_ativo,
    funcionario_pode_catraca,
    funcionario_pode_central,
    funcionario_pode_admin,
    funcionario_pode_cardapios,
    funcionario_pode_estoque,
)


def perfil_usuario(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {
            "pode_catraca": False,
            "pode_central": False,
            "pode_admin": False,
            "pode_cardapios": False,
            "pode_estoque": False,
            "funcionario_nome": "",
        }

    perfil = _get_perfil_ativo(user)
    nome = perfil.nome_completo if perfil and perfil.nome_completo else user.username

    return {
        "pode_catraca": funcionario_pode_catraca(user),
        "pode_central": funcionario_pode_central(user),
        "pode_admin": funcionario_pode_admin(user),
        "pode_cardapios": funcionario_pode_cardapios(user),
        "pode_estoque": funcionario_pode_estoque(user),
        "funcionario_nome": nome,
    }
