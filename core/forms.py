from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from core.constants import TipoComponenteCardapio
from core.models import Estudante, ComponenteCardapio, CardapioRefeicao, PerfilFuncionario, PontoDeEntrada
from core.services.credit_service import CreditService, MAX_WEBCAM_IMAGE_BYTES
from core.validators import validar_matricula_estrita

User = get_user_model()


class FuncionarioCreateForm(forms.ModelForm):
    username = forms.CharField(
        label="Nome de Usuário (Login)",
        widget=forms.TextInput(attrs={
            "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white font-mono",
            "placeholder": "Ex: operador1, maria.caixa",
            "autocomplete": "off",
        }),
    )
    password = forms.CharField(
        label="Senha de Acesso",
        widget=forms.PasswordInput(attrs={
            "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            "placeholder": "Defina a senha do funcionário",
            "autocomplete": "new-password",
        }),
    )

    class Meta:
        model = PerfilFuncionario
        fields = [
            "nome_completo",
            "pode_acessar_catraca",
            "pode_acessar_central",
            "pode_acessar_admin",
            "pode_acessar_cardapios",
            "pode_acessar_estoque",
            "ativo",
        ]
        widgets = {
            "nome_completo": forms.TextInput(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
                "placeholder": "Nome completo do funcionário",
            }),
            "pode_acessar_catraca": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_central": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_admin": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_cardapios": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_estoque": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "ativo": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
        }

    def clean_username(self):
        uname = self.cleaned_data.get("username", "").strip()
        if not uname:
            raise forms.ValidationError("O nome de usuário não pode ser vazio.")
        if User.objects.filter(username__iexact=uname).exists():
            raise forms.ValidationError("Este nome de usuário já está cadastrado no sistema.")
        return uname

    def clean_password(self):
        password = self.cleaned_data.get("password", "")
        uname = self.cleaned_data.get("username", "")
        validate_password(password, user=User(username=uname) if uname else None)
        return password

    def save(self, commit=True):
        username = self.cleaned_data["username"]
        password = self.cleaned_data["password"]
        perfil = super().save(commit=False)

        if not commit:
            user = User(username=username, is_active=perfil.ativo)
            user.set_password(password)
            perfil.user = user
            return perfil

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                password=password,
                is_active=perfil.ativo,
            )
            perfil.user = user
            perfil.save()
        return perfil


class FuncionarioUpdateForm(forms.ModelForm):
    nova_senha = forms.CharField(
        required=False,
        label="Alterar Senha (deixe em branco para manter a atual)",
        widget=forms.PasswordInput(attrs={
            "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            "placeholder": "Nova senha (opcional)",
            "autocomplete": "new-password",
        }),
    )

    def __init__(self, *args, request_user=None, **kwargs):
        self.request_user = request_user
        super().__init__(*args, **kwargs)

    class Meta:
        model = PerfilFuncionario
        fields = [
            "nome_completo",
            "pode_acessar_catraca",
            "pode_acessar_central",
            "pode_acessar_admin",
            "pode_acessar_cardapios",
            "pode_acessar_estoque",
            "ativo",
        ]
        widgets = {
            "nome_completo": forms.TextInput(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "pode_acessar_catraca": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_central": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_admin": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_cardapios": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "pode_acessar_estoque": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
            "ativo": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
        }

    def clean_nova_senha(self):
        nova_senha = self.cleaned_data.get("nova_senha")
        if nova_senha:
            user = getattr(self.instance, "user", None)
            validate_password(nova_senha, user=user)
        return nova_senha

    def clean(self):
        cleaned = super().clean()
        alvo_user = getattr(self.instance, "user", None)
        if alvo_user and alvo_user.is_superuser:
            if not (self.request_user and self.request_user.is_superuser):
                raise forms.ValidationError("Apenas superusuários podem alterar o cadastro ou a senha de um superusuário.")

        if self.request_user and alvo_user and alvo_user.pk == self.request_user.pk:
            if cleaned.get("ativo") is False:
                raise forms.ValidationError("Você não pode desativar sua própria conta.")
            if cleaned.get("pode_acessar_admin") is False and not self.request_user.is_superuser:
                raise forms.ValidationError("Você não pode remover sua própria permissão administrativa.")
        return cleaned

    def save(self, commit=True):
        perfil = super().save(commit=False)
        nova_senha = self.cleaned_data.get("nova_senha")

        if not commit:
            return perfil

        with transaction.atomic():
            perfil.save()
            user_update_fields = []
            if perfil.user.is_active != perfil.ativo:
                perfil.user.is_active = perfil.ativo
                user_update_fields.append("is_active")
            if nova_senha:
                perfil.user.set_password(nova_senha)
                user_update_fields.append("password")
            if user_update_fields:
                perfil.user.save(update_fields=user_update_fields)
        return perfil


class PontoDeEntradaForm(forms.ModelForm):
    class Meta:
        model = PontoDeEntrada
        fields = ["codigo", "nome", "ativo"]
        widgets = {
            "codigo": forms.TextInput(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white font-mono",
                "placeholder": "Ex: catraca-04, entrada-sul",
            }),
            "nome": forms.TextInput(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
                "placeholder": "Ex: Catraca 04 - Entrada Leste",
            }),
            "ativo": forms.CheckboxInput(attrs={
                "class": "w-6 h-6 text-emerald-600 rounded-lg",
            }),
        }


class EstudanteForm(forms.ModelForm):
    foto_base64 = forms.CharField(required=False, max_length=7_500_000, widget=forms.HiddenInput())

    class Meta:
        model = Estudante
        fields = [
            "matricula",
            "nome_completo",
            "pronome",
            "categoria",
            "status_elegibilidade",
            "motivo_inelegibilidade",
            "permite_dois_almocos_por_janta",
            "permite_duas_jantas_por_almoco",
            "foto",
        ]
        widgets = {
            "matricula": forms.TextInput(attrs={
                "class": "w-full h-16 px-5 bg-white dark:bg-slate-900 border-2 border-zinc-300 dark:border-slate-700 rounded-2xl text-zinc-950 dark:text-white font-mono text-xl font-bold focus:border-zinc-900 dark:focus:border-emerald-500 focus:outline-none focus:ring-4 focus:ring-emerald-500/20",
                "maxlength": "11",
                "pattern": "^[0-9]{1,11}$",
                "placeholder": "Ex: 1 ou 00000000001",
            }),
            "nome_completo": forms.TextInput(attrs={
                "class": "w-full h-14 px-4 bg-white dark:bg-slate-900 border-2 border-zinc-300 dark:border-slate-700 rounded-2xl text-zinc-950 dark:text-white text-base font-bold focus:border-zinc-900 dark:focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500",
                "placeholder": "Nome completo do estudante",
            }),
            "pronome": forms.TextInput(attrs={
                "class": "w-full h-14 px-4 bg-white dark:bg-slate-900 border-2 border-zinc-300 dark:border-slate-700 rounded-2xl text-zinc-950 dark:text-white text-base font-bold focus:border-zinc-900 dark:focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500",
                "placeholder": "Ex: Ele/Dele, Ela/Dela",
            }),
            "categoria": forms.Select(attrs={
                "class": "w-full h-14 px-4 bg-white dark:bg-slate-900 border-2 border-zinc-300 dark:border-slate-700 rounded-2xl text-zinc-950 dark:text-white text-base font-bold focus:border-zinc-900 dark:focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500",
            }),
            "status_elegibilidade": forms.Select(attrs={
                "class": "w-full h-14 px-4 bg-white dark:bg-slate-900 border-2 border-zinc-300 dark:border-slate-700 rounded-2xl text-zinc-950 dark:text-white text-base font-bold focus:border-zinc-900 dark:focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500",
            }),
            "motivo_inelegibilidade": forms.TextInput(attrs={
                "class": "w-full h-14 px-4 bg-white dark:bg-slate-900 border-2 border-zinc-300 dark:border-slate-700 rounded-2xl text-zinc-950 dark:text-white text-base focus:border-zinc-900 dark:focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500",
                "placeholder": "Opcional: motivo do trancamento, etc.",
            }),
            "permite_dois_almocos_por_janta": forms.CheckboxInput(attrs={
                "class": "w-7 h-7 text-emerald-600 bg-white dark:bg-slate-900 border-2 border-zinc-400 dark:border-slate-600 rounded-xl",
            }),
            "permite_duas_jantas_por_almoco": forms.CheckboxInput(attrs={
                "class": "w-7 h-7 text-emerald-600 bg-white dark:bg-slate-900 border-2 border-zinc-400 dark:border-slate-600 rounded-xl",
            }),
        }

    def clean_matricula(self):
        mat = self.cleaned_data.get("matricula", "")
        validar_matricula_estrita(mat)
        return mat

    def clean_foto(self):
        foto = self.cleaned_data.get("foto")
        if not foto or not hasattr(foto, "read"):
            return foto
        if getattr(foto, "size", 0) > MAX_WEBCAM_IMAGE_BYTES:
            raise forms.ValidationError("A foto enviada excede o limite máximo permitido (5 MB).")
        dados = foto.read()
        if not dados:
            return None
        return CreditService.sanitizar_imagem_bytes(dados, max_bytes=MAX_WEBCAM_IMAGE_BYTES)


class ComponenteCardapioForm(forms.ModelForm):
    class Meta:
        model = ComponenteCardapio
        fields = ["nome", "tipo", "valor_energetico_kcal", "ingredientes"]
        widgets = {
            "nome": forms.TextInput(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
                "placeholder": "Nome do item culinário",
            }),
            "tipo": forms.Select(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "valor_energetico_kcal": forms.NumberInput(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
                "step": "0.1",
                "placeholder": "Kcal por porção",
            }),
            "ingredientes": forms.Textarea(attrs={
                "class": "w-full px-4 py-3 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white text-sm",
                "rows": 3,
                "placeholder": "Ex: 0.5ml de azeite, 60g arroz cru, 0.3g sal, 1.5g alho",
            }),
        }


class CardapioRefeicaoForm(forms.ModelForm):
    class Meta:
        model = CardapioRefeicao
        fields = [
            "data_refeicao",
            "tipo_refeicao",
            "proteina_principal",
            "opcao_vegana",
            "guarnicao",
            "bebida",
            "fruta",
            "acompanhamentos",
            "saladas",
        ]
        widgets = {
            "data_refeicao": forms.DateInput(attrs={
                "type": "date",
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "tipo_refeicao": forms.Select(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "proteina_principal": forms.Select(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "opcao_vegana": forms.Select(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "guarnicao": forms.Select(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "bebida": forms.Select(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "fruta": forms.Select(attrs={
                "class": "w-full h-12 px-4 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white",
            }),
            "acompanhamentos": forms.SelectMultiple(attrs={
                "class": "w-full px-4 py-2 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white h-28",
            }),
            "saladas": forms.SelectMultiple(attrs={
                "class": "w-full px-4 py-2 bg-white dark:bg-slate-900 border border-zinc-300 dark:border-slate-700 rounded-xl text-zinc-900 dark:text-white h-28",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["acompanhamentos"].queryset = ComponenteCardapio.objects.filter(
            tipo=TipoComponenteCardapio.ACOMPANHAMENTO,
            ativo=True,
        ).order_by("nome")
        self.fields["saladas"].queryset = ComponenteCardapio.objects.filter(
            tipo=TipoComponenteCardapio.SALADA,
            ativo=True,
        ).order_by("nome")
