import io

import openpyxl
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase

from core.constants import CategoriaEstudante, StatusElegibilidade
from core.models import Estudante, PerfilFuncionario
from core.services.student_batch_service import StudentBatchService

User = get_user_model()


class StudentBatchTestCase(TestCase):
    def setUp(self):
        self.user_central = User.objects.create_user(username="batch_central", password="BatchPassword!2026")
        PerfilFuncionario.objects.create(
            user=self.user_central,
            nome_completo="Operador Lote",
            pode_acessar_central=True,
            ativo=True,
        )
        self.user_admin = User.objects.create_user(username="batch_admin", password="BatchPassword!2026")
        PerfilFuncionario.objects.create(
            user=self.user_admin,
            nome_completo="Admin Lote",
            pode_acessar_admin=True,
            ativo=True,
        )

    def test_importar_csv_preserva_zeros_a_esquerda_e_ativa_troca_bolsista(self):
        csv_bytes = (
            "matricula;nome_completo;categoria;status_elegibilidade;pronome;motivo_inelegibilidade\n"
            "00000000042;Ana Bolsista;BOLSISTA;ATIVO;Ela/Dela;\n"
        ).encode("utf-8")
        arq = SimpleUploadedFile("alunos.csv", csv_bytes, content_type="text/csv")

        preview = StudentBatchService.validar_planilha(arq)
        self.assertEqual(len(preview["erros_por_linha"]), 0)
        res = StudentBatchService.aplicar_importacao(preview["linhas_validas"], operador=self.user_central)
        self.assertEqual(res["criados"], 1)

        est = Estudante.objects.get(matricula="00000000042")
        self.assertEqual(est.categoria, CategoriaEstudante.BOLSISTA)
        self.assertTrue(est.permite_dois_almocos_por_janta)
        self.assertTrue(est.permite_duas_jantas_por_almoco)

    def test_importar_xlsx_com_linha_invalida_nao_grava_nada_e_reporta_erro(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["matricula", "nome_completo", "categoria", "status_elegibilidade"])
        ws.append(["123456", "Aluno Valido", "GERAL", "ATIVO"])
        ws.append(["ABC-INVALIDO", "Aluno Ruim", "GERAL", "ATIVO"])
        buf = io.BytesIO()
        wb.save(buf)
        wb.close()

        arq = SimpleUploadedFile("alunos.xlsx", buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        preview = StudentBatchService.validar_planilha(arq)
        self.assertEqual(len(preview["erros_por_linha"]), 1)
        self.assertEqual(Estudante.objects.count(), 0)

    def test_importacao_nao_altera_saldo_existente_em_atualizacao(self):
        Estudante.objects.create(matricula="555001", nome_completo="Antigo Nome", saldo="35.50")
        csv_bytes = "matricula;nome_completo;categoria\n555001;Novo Nome;ALOJADO\n".encode("utf-8")
        arq = SimpleUploadedFile("upd.csv", csv_bytes, content_type="text/csv")

        preview = StudentBatchService.validar_planilha(arq)
        res = StudentBatchService.aplicar_importacao(preview["linhas_validas"], operador=self.user_central)
        self.assertEqual(res["atualizados"], 1)

        est = Estudante.objects.get(matricula="555001")
        self.assertEqual(est.nome_completo, "Novo Nome")
        self.assertEqual(str(est.saldo), "35.50")
        self.assertTrue(est.permite_dois_almocos_por_janta)

    def test_acao_lote_analise_alunos_restrita_a_admin(self):
        est = Estudante.objects.create(matricula="555002", nome_completo="Aluno Trancado")
        c = Client()
        c.force_login(self.user_central)
        resp_neg = c.post(
            "/administracao/alunos/acao-lote/",
            {"estudante_ids[]": [est.pk], "novo_status": StatusElegibilidade.TRANCADO, "motivo": "Semestre"},
        )
        self.assertEqual(resp_neg.status_code, 302)
        est.refresh_from_db()
        self.assertEqual(est.status_elegibilidade, StatusElegibilidade.ATIVO)

        c.force_login(self.user_admin)
        resp_ok = c.post(
            "/administracao/alunos/acao-lote/",
            {"estudante_ids[]": [est.pk], "novo_status": StatusElegibilidade.TRANCADO, "motivo": "Trancamento 2026.2"},
        )
        self.assertEqual(resp_ok.status_code, 302)
        est.refresh_from_db()
        self.assertEqual(est.status_elegibilidade, StatusElegibilidade.TRANCADO)
