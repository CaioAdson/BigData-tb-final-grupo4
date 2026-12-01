import copy
import unittest
import requests
from unittest.mock import Mock, patch

from enade.llm import (
    revisar_documento,
    _validar_integridade_textual,
)


def criar_documento():
    return {
        "id": "teste-2023-fg-001",
        "area": "Computacao",
        "curso": "Engenharia de Computacao",
        "ano": 2023,
        "tipo_prova": "FG",
        "tipo_questao": "objetiva",
        "numero": 1,
        "anulada": False,
        "texto_base": "Os anti gos sistemas.",
        "enunciado": "Assinale a alternativa correta.",
        "alternativas": [
            {"letra": "A", "texto": "Primeira."},
            {"letra": "B", "texto": "Segunda."},
            {"letra": "C", "texto": "Terceira."},
            {"letra": "D", "texto": "Quarta."},
            {"letra": "E", "texto": "Quinta."},
        ],
        "gabarito": "D",
        "competencias": [],
        "objetos_conhecimento": [],
        "midia": [{"tipo": "imagem", "status": "pendente"}],
        "midia_pendente": True,
        "origem": {
            "pdf": "prova.pdf",
            "pagina_inicio": 3,
            "pagina_fim": 4,
        },
        "texto_bruto": "Os anti gos sistemas.",
        "texto_completo": "Os anti gos sistemas.",
        "qualidade": {
            "segmentacao_incerta": False,
            "alternativas_incompletas": False,
            "sem_gabarito": False,
        },
    }


def resposta_ollama(conteudo):
    resposta = Mock()
    resposta.raise_for_status.return_value = None
    resposta.json.return_value = {
        "message": {
            "content": conteudo,
        }
    }
    return resposta


class TestRevisaoLLM(unittest.TestCase):

    @patch("enade.llm.requests.post")
    def test_corrige_texto_e_preserva_metadados(self, post):
        documento = criar_documento()
        original = copy.deepcopy(documento)

        conteudo = """
        {
          "texto_base": "Os antigos sistemas.",
          "enunciado": "Assinale a alternativa correta.",
          "alternativas": [
            {"letra": "A", "texto": "Primeira."},
            {"letra": "B", "texto": "Segunda."},
            {"letra": "C", "texto": "Terceira."},
            {"letra": "D", "texto": "Quarta."},
            {"letra": "E", "texto": "Quinta."}
          ],
          "requer_revisao": false,
          "motivos_revisao": []
        }
        """

        post.return_value = resposta_ollama(conteudo)

        revisado, relatorio = revisar_documento(documento)

        self.assertEqual(relatorio["status"], "revisado")
        self.assertEqual(revisado["texto_base"], "Os antigos sistemas.")
        self.assertEqual(revisado["gabarito"], original["gabarito"])
        self.assertEqual(revisado["origem"], original["origem"])
        self.assertEqual(revisado["midia"], original["midia"])
        self.assertEqual(revisado["texto_bruto"], original["texto_bruto"])
        self.assertEqual(
            [a["letra"] for a in revisado["alternativas"]],
            ["A", "B", "C", "D", "E"],
        )
        self.assertEqual(
            revisado["texto_completo"],
            "Os antigos sistemas.\nAssinale a alternativa correta.\n"
            "Primeira.\nSegunda.\nTerceira.\nQuarta.\nQuinta.",
        )

    @patch("enade.llm.requests.post")
    def test_rejeita_alteracao_das_alternativas(self, post):
        documento = criar_documento()

        conteudo = """
        {
          "texto_base": "Os antigos sistemas.",
          "enunciado": "Assinale a alternativa correta.",
          "alternativas": [
            {"letra": "A", "texto": "Primeira."},
            {"letra": "B", "texto": "Segunda."},
            {"letra": "C", "texto": "Terceira."},
            {"letra": "E", "texto": "Quinta."}
          ],
          "requer_revisao": false,
          "motivos_revisao": []
        }
        """

        post.return_value = resposta_ollama(conteudo)

        revisado, relatorio = revisar_documento(documento)

        self.assertEqual(relatorio["status"], "rejeitado")
        self.assertEqual(revisado, documento)

    @patch("enade.llm.requests.post")
    def test_preserva_original_quando_ia_pede_revisao(self, post):
        documento = criar_documento()

        conteudo = """
        {
          "texto_base": "Os antigos sistemas.",
          "enunciado": "Assinale a alternativa correta.",
          "alternativas": [
            {"letra": "A", "texto": "Primeira."},
            {"letra": "B", "texto": "Segunda."},
            {"letra": "C", "texto": "Terceira."},
            {"letra": "D", "texto": "Quarta."},
            {"letra": "E", "texto": "Quinta."}
          ],
          "requer_revisao": true,
          "motivos_revisao": ["Trecho com OCR duvidoso."]
        }
        """

        post.return_value = resposta_ollama(conteudo)

        revisado, relatorio = revisar_documento(documento)

        self.assertEqual(relatorio["status"], "requer_revisao")
        self.assertEqual(revisado, documento)

    @patch("enade.llm.requests.post")
    def test_preserva_original_quando_ollama_falha(self, post):
        documento = criar_documento()
        post.side_effect = requests.ConnectionError("erro simulado")

        revisado, relatorio = revisar_documento(documento)

        self.assertEqual(relatorio["status"], "erro")
        self.assertEqual(revisado, documento)


    @patch("enade.llm.requests.post")
    def test_rejeita_resposta_que_remove_trechos(self, post):
        documento = criar_documento()

        conteudo = """
        {
          "texto_base": "Sistemas.",
          "enunciado": "Assinale a alternativa correta.",
          "alternativas": [
            {"letra": "A", "texto": "Primeira."},
            {"letra": "B", "texto": "Segunda."},
            {"letra": "C", "texto": "Terceira."},
            {"letra": "D", "texto": "Quarta."},
            {"letra": "E", "texto": "Quinta."}
          ],
          "requer_revisao": false,
          "motivos_revisao": []
        }
        """

        post.return_value = resposta_ollama(conteudo)

        revisado, relatorio = revisar_documento(documento)

        self.assertEqual(relatorio["status"], "rejeitado")
        self.assertEqual(revisado, documento)


    def test_rejeita_remocao_do_bloco_rascunho(self):
        documento = criar_documento()
        documento["tipo_questao"] = "discursiva"
        documento["texto_base"] = ""
        documento["alternativas"] = []

        documento["enunciado"] = (
            "Contexto da questão. " * 80
            + "RASCUNHO 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15"
        )

        resposta = {
            "texto_base": "",
            "enunciado": "Contexto da questão. " * 80,
            "alternativas": [],
        }

        resultado = _validar_integridade_textual(
            documento,
            resposta,
        )

        self.assertFalse(resultado)

    def test_aceita_rascunho_com_espacos_normalizados(self):
        documento = criar_documento()
        documento["tipo_questao"] = "discursiva"
        documento["texto_base"] = ""
        documento["alternativas"] = []

        documento["enunciado"] = (
            "Contexto da questão. " * 80
            + "RASCUNHO 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15"
        )

        resposta = {
            "texto_base": "",
            "enunciado": (
                "Contexto da questão. " * 80
                + "RASCUNHO\n1 2 3 4 5 6 7 8 9 10 11 12 13 14 15"
            ),
            "alternativas": [],
        }

        resultado = _validar_integridade_textual(
            documento,
            resposta,
        )

        self.assertTrue(resultado)

if __name__ == "__main__":
    unittest.main()
