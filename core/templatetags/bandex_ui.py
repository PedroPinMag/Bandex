from django import template

register = template.Library()


@register.filter
def brl(value) -> str:
    try:
        return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "R$ 0,00"


@register.simple_tag
def status_badge(status: str) -> str:
    mapa = {
        "ATIVO": "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300",
        "ABERTO": "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
        "APROVADO": "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300",
        "DISPENSADA": "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300",
        "CANCELADO": "bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300",
        "CANCELADA": "bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300",
        "VENCIDO": "bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300",
        "QUARENTENA": "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
    }
    return mapa.get(str(status).upper(), "bg-zinc-100 text-zinc-700 dark:bg-slate-800 dark:text-slate-300")
