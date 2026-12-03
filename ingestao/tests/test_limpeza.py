import unittest

from enade.limpeza import limpar_texto, tabela_pagina_inteira


class TestLimpeza(unittest.TestCase):
    def test_ligaduras(self):
        self.assertEqual(limpar_texto("Insti tuto de Geografi a"), "Instituto de Geografia")
        self.assertEqual(limpar_texto("a justi fi cati va correta"), "a justificativa correta")
        self.assertEqual(limpar_texto("htt ps://x.gov.br"), "https://x.gov.br")
        self.assertEqual(limpar_texto("sejam repeti ti vas"), "sejam repetitivas")
        self.assertEqual(limpar_texto("Estatí sti ca"), "Estatística")

    def test_nao_junta_pronome(self):
        self.assertEqual(limpar_texto("isto e para ti mesmo"), "isto e para ti mesmo")

    def test_marca_dagua_e_rascunho(self):
        bruto = "Explique o conceito. RASCUNHO 1 2 3 4 5 22 Rodape *R08202*333** LOGO VALIDINEP2023VALIDIN3P2023"
        self.assertEqual(limpar_texto(bruto), "Explique o conceito.")

    def test_tabela_pagina_inteira(self):
        self.assertTrue(tabela_pagina_inteira({"tipo": "tabela", "bbox": [29.8, 79.4, 537.2, 738.1]}))
        self.assertFalse(tabela_pagina_inteira({"tipo": "tabela", "bbox": [50, 100, 300, 200]}))
        self.assertFalse(tabela_pagina_inteira({"tipo": "imagem", "bbox": [0, 0, 595, 842]}))


if __name__ == "__main__":
    unittest.main()