from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


class ReportPDFService:
    @staticmethod
    def gerar_dossie_aluno_pdf(dossie: dict) -> bytes:
        buffer = BytesIO()
        p = canvas.Canvas(buffer, pagesize=A4)
        width, height = A4
        y = height - 50

        est = dossie.get("estudante")
        p.setFont("Helvetica-Bold", 14)
        p.drawString(50, y, "Bandex — Dossiê Institucional do Estudante")
        y -= 24

        p.setFont("Helvetica", 10)
        if est:
            p.drawString(50, y, f"Nome: {est.nome_completo}")
            y -= 16
            p.drawString(50, y, f"Matrícula: {est.matricula} | Categoria: {est.get_categoria_display()}")
            y -= 16
            p.drawString(50, y, f"Saldo Atual: R$ {est.saldo:.2f} | Status: {est.get_status_elegibilidade_display()}")
            y -= 24

        p.setFont("Helvetica-Bold", 11)
        p.drawString(50, y, "Resumo Financeiro e de Acessos")
        y -= 18
        p.setFont("Helvetica", 10)
        p.drawString(50, y, f"Total Recarregado: R$ {dossie.get('total_recarregado', 0):.2f}")
        y -= 15
        p.drawString(50, y, f"Total Debitado: R$ {dossie.get('total_debitado', 0):.2f}")
        y -= 15
        p.drawString(50, y, f"Total Estornado: R$ {dossie.get('total_estornado', 0):.2f}")
        y -= 22

        p.setFont("Helvetica-Bold", 11)
        p.drawString(50, y, "Últimos Acessos")
        y -= 16
        p.setFont("Helvetica", 9)
        for log in (dossie.get("historico_logs") or [])[:15]:
            if y < 60:
                p.showPage()
                y = height - 50
                p.setFont("Helvetica", 9)
            status_txt = "LIBERADO" if log.acesso_liberado else "BLOQUEADO"
            p.drawString(
                50,
                y,
                f"{log.data_hora.strftime('%d/%m/%Y %H:%M')} | {log.get_tipo_refeicao_display()} | {status_txt} | R$ {log.valor_cobrado:.2f}",
            )
            y -= 14

        p.showPage()
        p.save()
        return buffer.getvalue()
