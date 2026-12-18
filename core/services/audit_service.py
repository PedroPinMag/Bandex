from core.models import AuditEvent


class AuditService:
    @staticmethod
    def registrar(operador, acao: str, alvo_modelo: str = "", alvo_id: str = "", detalhes: dict | None = None, ip_origem: str | None = None) -> AuditEvent:
        return AuditEvent.objects.create(
            operador=operador,
            acao=acao,
            alvo_modelo=alvo_modelo,
            alvo_id=str(alvo_id),
            detalhes=detalhes or {},
            ip_origem=ip_origem,
        )
