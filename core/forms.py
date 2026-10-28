from django import forms
from core.models import Estudante, ComponenteCardapio, CardapioRefeicao
from core.validators import validar_matricula_estrita


class EstudanteForm(forms.ModelForm):
    foto_base64 = forms.CharField(required=False, widget=forms.HiddenInput())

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
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white font-mono focus:ring-2 focus:ring-emerald-500",
                "maxlength": "11",
                "pattern": "^[0-9]{1,11}$",
                "placeholder": "Ex: 1 ou 00000000001",
            }),
            "nome_completo": forms.TextInput(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white focus:ring-2 focus:ring-emerald-500",
                "placeholder": "Nome completo do estudante",
            }),
            "pronome": forms.TextInput(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white focus:ring-2 focus:ring-emerald-500",
                "placeholder": "Ex: Ele/Dele, Ela/Dela",
            }),
            "categoria": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white focus:ring-2 focus:ring-emerald-500",
            }),
            "status_elegibilidade": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white focus:ring-2 focus:ring-emerald-500",
            }),
            "motivo_inelegibilidade": forms.TextInput(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white focus:ring-2 focus:ring-emerald-500",
                "placeholder": "Opcional: motivo do trancamento, conclusão, etc.",
            }),
            "permite_dois_almocos_por_janta": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 text-emerald-600 bg-slate-900 border-slate-700 rounded focus:ring-emerald-500",
            }),
            "permite_duas_jantas_por_almoco": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 text-emerald-600 bg-slate-900 border-slate-700 rounded focus:ring-emerald-500",
            }),
        }

    def clean_matricula(self):
        mat = self.cleaned_data.get("matricula", "")
        validar_matricula_estrita(mat)
        return mat


class ComponenteCardapioForm(forms.ModelForm):
    class Meta:
        model = ComponenteCardapio
        fields = ["nome", "tipo", "valor_energetico_kcal"]
        widgets = {
            "nome": forms.TextInput(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
                "placeholder": "Nome do item culinário",
            }),
            "tipo": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "valor_energetico_kcal": forms.NumberInput(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
                "step": "0.1",
                "placeholder": "Kcal por porção",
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
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "tipo_refeicao": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "proteina_principal": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "opcao_vegana": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "guarnicao": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "bebida": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "fruta": forms.Select(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white",
            }),
            "acompanhamentos": forms.SelectMultiple(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white h-28",
            }),
            "saladas": forms.SelectMultiple(attrs={
                "class": "w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-white h-28",
            }),
        }
