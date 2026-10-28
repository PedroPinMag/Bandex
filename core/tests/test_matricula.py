from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from core.constants import CategoriaEstudante, StatusElegibilidade, TipoComponenteCardapio, TipoRefeicao
from core.models import Estudante, ComponenteCardapio, CardapioRefeicao
from core.validators import validar_matricula_estrita


class MatriculaEModelosTestCase(TestCase):
    def test_validador_matricula_estrita_sucesso(self):
        # Casos válidos: de 1 a 11 dígitos numéricos
        validar_matricula_estrita("1")
        validar_matricula_estrita("01")
        validar_matricula_estrita("00000000001")
        validar_matricula_estrita("12345678901")

    def test_validador_matricula_estrita_falhas(self):
        # Mais de 11 dígitos
        with self.assertRaises(ValidationError):
            validar_matricula_estrita("123456789012")
        # Vazia
        with self.assertRaises(ValidationError):
            validar_matricula_estrita("")
        # Caracteres alfabéticos ou especiais
        with self.assertRaises(ValidationError):
            validar_matricula_estrita("12345A")
        with self.assertRaises(ValidationError):
            validar_matricula_estrita("123-4")
        # Tipos não string
        with self.assertRaises(ValidationError):
            validar_matricula_estrita(12345)  # type: ignore

    def test_distincao_matricula_com_zeros_a_esquerda(self):
        """
        Garante que '1' e '00000000001' são registros completamente distintos
        e podem coexistir sem colisão no banco de dados.
        """
        e1 = Estudante.objects.create(
            matricula="1",
            nome_completo="Estudante Um",
            categoria=CategoriaEstudante.GERAL,
            saldo=Decimal("20.00"),
        )
        e2 = Estudante.objects.create(
            matricula="00000000001",
            nome_completo="Estudante Onze Digitos",
            categoria=CategoriaEstudante.BOLSISTA,
            saldo=Decimal("0.00"),
        )

        self.assertNotEqual(e1.pk, e2.pk)
        self.assertEqual(e1.matricula, "1")
        self.assertEqual(e2.matricula, "00000000001")

        busca1 = Estudante.objects.get(matricula="1")
        busca2 = Estudante.objects.get(matricula="00000000001")
        self.assertEqual(busca1.nome_completo, "Estudante Um")
        self.assertEqual(busca2.nome_completo, "Estudante Onze Digitos")

    def test_regras_bolsista_e_alojado_auto_permissoes(self):
        """
        Verifica que Estudantes Bolsistas ou Alojados sempre têm as permissões
        de troca de refeição habilitadas automaticamente ao salvar.
        """
        bolsista = Estudante.objects.create(
            matricula="2026001",
            nome_completo="Bolsista Teste",
            categoria=CategoriaEstudante.BOLSISTA,
            permite_dois_almocos_por_janta=False,
            permite_duas_jantas_por_almoco=False,
        )
        self.assertTrue(bolsista.permite_dois_almocos_por_janta)
        self.assertTrue(bolsista.permite_duas_jantas_por_almoco)
        self.assertTrue(bolsista.is_isento)
        self.assertTrue(bolsista.is_elegivel)

        alojado = Estudante.objects.create(
            matricula="2026002",
            nome_completo="Alojado Teste",
            categoria=CategoriaEstudante.ALOJADO,
        )
        self.assertTrue(alojado.permite_dois_almocos_por_janta)
        self.assertTrue(alojado.permite_duas_jantas_por_almoco)
        self.assertTrue(alojado.is_isento)

        geral = Estudante.objects.create(
            matricula="2026003",
            nome_completo="Geral Teste",
            categoria=CategoriaEstudante.GERAL,
            permite_dois_almocos_por_janta=False,
            permite_duas_jantas_por_almoco=False,
        )
        self.assertFalse(geral.permite_dois_almocos_por_janta)
        self.assertFalse(geral.permite_duas_jantas_por_almoco)
        self.assertFalse(geral.is_isento)

    def test_status_elegibilidade(self):
        estudante = Estudante.objects.create(
            matricula="2026004",
            nome_completo="Trancado Teste",
            status_elegibilidade=StatusElegibilidade.TRANCADO,
            motivo_inelegibilidade="Trancamento voluntário",
        )
        self.assertFalse(estudante.is_elegivel)
