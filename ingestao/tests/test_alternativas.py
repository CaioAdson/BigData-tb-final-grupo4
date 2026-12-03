import unittest

from enade.extrator import parse_bloco


class TestAlternativas(unittest.TestCase):
    def test_alternativas_numericas_mantem_ultimo_numero(self):
        textos = ["Qual sera a saida do programa?", "A 10 1 0", "B 10 1 11",
                  "C 11 11 11", "D 15 12 2", "E 15 13 0"]
        alts = parse_bloco(textos, False)["alternativas"]
        self.assertEqual([a["texto"] for a in alts],
                         ["10 1 0", "10 1 11", "11 11 11", "15 12 2", "15 13 0"])

    def test_remove_numero_de_pagina_da_ultima_alternativa(self):
        textos = ["Escolha a opcao correta.", "A Primeira.", "B Segunda.",
                  "C Terceira.", "D Quarta.", "E Ultima opcao. 17"]
        alts = parse_bloco(textos, False)["alternativas"]
        self.assertEqual(alts[-1]["texto"], "Ultima opcao.")


if __name__ == "__main__":
    unittest.main()