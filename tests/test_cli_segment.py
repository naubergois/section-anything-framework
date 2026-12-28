import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from section_pagemap.cli import main
from section_pagemap.pagemap import construir_pagemap
from section_pagemap.segment import montar_chunks, obter_base


class TestSegmentacaoCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pdf = str(ROOT / "data" / "sinteticos" / "contrato.pdf")

    def test_backend_builtin_estrutura_e_paginas_validas(self):
        base = obter_base(self.pdf, backend="builtin", preset="contrato")
        self.assertGreater(len(base["sections"]), 20)
        mp = construir_pagemap(self.pdf)
        ch = montar_chunks(base, mp, "sections_pagemap")
        self.assertGreater(len(ch), 10)
        for c in ch:
            self.assertGreaterEqual(c["pagina_fisica_inicio"], 1)
            self.assertGreaterEqual(c["pagina_fisica_fim"], c["pagina_fisica_inicio"])
            self.assertLessEqual(c["pagina_fisica_fim"], mp["n_paginas_mapeadas"])
            self.assertIn("rotulo_pagina_inicio", c)

    def test_cli_completo_quatro_modos_e_verify(self):
        with tempfile.TemporaryDirectory() as td:
            mp_out = Path(td) / "mapa.json"
            rc = main(["pagemap", self.pdf, "--out", str(mp_out)])
            self.assertEqual(rc, 0)
            self.assertTrue(mp_out.exists())

            for modo in ("fixed", "fixed_pagemap", "sections", "sections_pagemap"):
                out = Path(td) / f"{modo}.jsonl"
                rc = main(["segment", self.pdf, "--out", str(out), "--preset", "contrato", "--backend", "builtin", "--modo", modo])
                self.assertEqual(rc, 0)
                rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
                self.assertGreater(len(rows), 5)
                tem_rot = any("rotulo_pagina_inicio" in r for r in rows)
                self.assertEqual(tem_rot, modo.endswith("_pagemap"))

            # verify de chunk valido retorna 0
            valido = Path(td) / "bom.json"
            valido.write_text(json.dumps({"text": "Registro tecnico CHAVE-CONTRATO"}), encoding="utf-8")
            # text longo generico pode nao estar inteiro; usar quote real de uma pergunta
            q = json.loads((ROOT / "data" / "sinteticos" / "contrato_perguntas.json").read_text(encoding="utf-8"))["perguntas"][0]
            valido.write_text(json.dumps({"quote": q["quote"], "pagina_fisica": q["page_phys_real"]}), encoding="utf-8")
            self.assertEqual(main(["verify", self.pdf, "--chunk", str(valido)]), 0)
            invalido = Path(td) / "ruim.json"
            invalido.write_text(json.dumps({"quote": q["quote"], "pagina_fisica": 1}), encoding="utf-8")
            self.assertEqual(main(["verify", self.pdf, "--chunk", str(invalido)]), 2)


if __name__ == "__main__":
    unittest.main()
