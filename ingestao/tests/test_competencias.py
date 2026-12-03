import json
import tempfile
import unittest
from pathlib import Path

from enade.produtor import carregar_competencias


class TestCompetencias(unittest.TestCase):
    def test_carrega_json_ao_lado_do_manifesto(self):
        with tempfile.TemporaryDirectory() as pasta:
            (Path(pasta) / "competencias.json").write_text(
                json.dumps({"q-1": ["Ética"]}, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(carregar_competencias(Path(pasta) / "manifest.csv"), {"q-1": ["Ética"]})

    def test_sem_arquivo_devolve_vazio(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual(carregar_competencias(Path(pasta) / "manifest.csv"), {})


if __name__ == "__main__":
    unittest.main()