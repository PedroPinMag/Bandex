from django.contrib import messages
from django.contrib.auth.mixins import AccessMixin
from django.http import JsonResponse
from django.shortcuts import redirect


def _get_perfil_ativo(user):
    if not user or not user.is_authenticated:
        return None
    perfil = getattr(user, "_cached_perfil_funcionario", None)
    if perfil is None and not getattr(user, "_cached_perfil_checked", False):
        perfil = getattr(user, "perfil_funcionario", None)
        user._cached_perfil_funcionario = perfil
        user._cached_perfil_checked = True
    if perfil and perfil.ativo:
        return perfil
    return None


def funcionario_pode_catraca(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = _get_perfil_ativo(user)
    return bool(perfil and perfil.pode_acessar_catraca)


def funcionario_pode_central(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = _get_perfil_ativo(user)
    return bool(perfil and perfil.pode_acessar_central)


def funcionario_pode_admin(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = _get_perfil_ativo(user)
    return bool(perfil and perfil.pode_acessar_admin)


def funcionario_pode_cardapios(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = _get_perfil_ativo(user)
    return bool(perfil and (perfil.pode_acessar_cardapios or perfil.pode_acessar_admin))


def funcionario_pode_estoque(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = _get_perfil_ativo(user)
    return bool(perfil and (perfil.pode_acessar_estoque or perfil.pode_acessar_admin))


def _is_api_request(request) -> bool:
    return (
        request.path.startswith("/api/")
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in request.headers.get("Accept", "")
    )


class BasePermissaoModuloMixin(AccessMixin):
    permissao_func = None
    mensagem_negado = "Você não possui permissão para acessar este módulo."

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            if _is_api_request(request):
                return JsonResponse({"error": "Autenticação obrigatória."}, status=401)
            return self.handle_no_permission()
        if self.permissao_func and not self.permissao_func(request.user):
            if _is_api_request(request):
                return JsonResponse({"error": self.mensagem_negado}, status=403)
            messages.error(request, self.mensagem_negado)
            return redirect("core:portal")
        return super().dispatch(request, *args, **kwargs)


# Mixins para Class-Based Views
class PermissaoCatracaMixin(BasePermissaoModuloMixin):
    permissao_func = staticmethod(funcionario_pode_catraca)
    mensagem_negado = "Você não possui permissão para acessar o módulo de Catracas."


class PermissaoCentralMixin(BasePermissaoModuloMixin):
    permissao_func = staticmethod(funcionario_pode_central)
    mensagem_negado = "Você não possui permissão para acessar a Central de Créditos."


class PermissaoAdminMixin(BasePermissaoModuloMixin):
    permissao_func = staticmethod(funcionario_pode_admin)
    mensagem_negado = "Você não possui permissão para acessar a Administração do sistema."


class PermissaoCardapiosMixin(BasePermissaoModuloMixin):
    permissao_func = staticmethod(funcionario_pode_cardapios)
    mensagem_negado = "Você não possui permissão para acessar o módulo de Cardápios & Nutrição."


class PermissaoEstoqueMixin(BasePermissaoModuloMixin):
    permissao_func = staticmethod(funcionario_pode_estoque)
    mensagem_negado = "Você não possui permissão para acessar o módulo de Estoque & Almoxarifado."
