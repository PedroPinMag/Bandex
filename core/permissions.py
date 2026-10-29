from functools import wraps
from django.contrib import messages
from django.contrib.auth.mixins import AccessMixin
from django.shortcuts import redirect


def funcionario_pode_catraca(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = getattr(user, "perfil_funcionario", None)
    return bool(perfil and perfil.ativo and perfil.pode_acessar_catraca)


def funcionario_pode_central(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = getattr(user, "perfil_funcionario", None)
    return bool(perfil and perfil.ativo and perfil.pode_acessar_central)


def funcionario_pode_admin(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = getattr(user, "perfil_funcionario", None)
    return bool(perfil and perfil.ativo and perfil.pode_acessar_admin)


def funcionario_pode_cardapios(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = getattr(user, "perfil_funcionario", None)
    return bool(perfil and perfil.ativo and (perfil.pode_acessar_cardapios or perfil.pode_acessar_admin))


def funcionario_pode_estoque(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = getattr(user, "perfil_funcionario", None)
    return bool(perfil and perfil.ativo and (perfil.pode_acessar_estoque or perfil.pode_acessar_admin))


# Mixins para Class-Based Views
class PermissaoCatracaMixin(AccessMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not funcionario_pode_catraca(request.user):
            messages.error(request, "Você não possui permissão para acessar o módulo de Catracas.")
            return redirect("core:portal")
        return super().dispatch(request, *args, **kwargs)


class PermissaoCentralMixin(AccessMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not funcionario_pode_central(request.user):
            messages.error(request, "Você não possui permissão para acessar a Central de Créditos.")
            return redirect("core:portal")
        return super().dispatch(request, *args, **kwargs)


class PermissaoAdminMixin(AccessMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not funcionario_pode_admin(request.user):
            messages.error(request, "Você não possui permissão para acessar a Administração do sistema.")
            return redirect("core:portal")
        return super().dispatch(request, *args, **kwargs)


class PermissaoCardapiosMixin(AccessMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not funcionario_pode_cardapios(request.user):
            messages.error(request, "Você não possui permissão para acessar o módulo de Cardápios & Nutrição.")
            return redirect("core:portal")
        return super().dispatch(request, *args, **kwargs)


class PermissaoEstoqueMixin(AccessMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not funcionario_pode_estoque(request.user):
            messages.error(request, "Você não possui permissão para acessar o módulo de Estoque & Almoxarifado.")
            return redirect("core:portal")
        return super().dispatch(request, *args, **kwargs)
