import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from section_pagemap.pagemap import construir_pagemap, extrair_rotulo_pagina
from section_pagemap.verify import VerificadorPDF


class TestPagemapEVerify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pdf = str(ROOT / "data" / "sinteticos" / "edital.pdf")
        cls.perg = json.loads((ROOT / "data" / "sinteticos" / "edital_perguntas.json").read_text(encoding="utf-8"))["perguntas"]
        cls.mp = construir_pagemap(cls.pdf)
        cls.ver = VerificadorPDF(cls.pdf)

    def test_pagemap_divergencias_e_ambiguidade(self):
        self.assertGreater(self.mp["n_paginas_mapeadas"], 30)
        self.assertEqual(self.mp["por_pagina"][0]["rotulo_impresso"], None)  # capa sem numero
        self.assertGreater(self.mp["n_paginas_com_rotulo_diferente_da_fisica"], int(0.8 * self.mp["n_paginas_mapeadas"]))
        self.assertGreater(self.mp["n_rotulos_repetidos_ambiguos"], 3)  # Anexo II reinicia em 1

    def test_extrair_rotulos_formatos(self):
        self.assertEqual(extrair_rotulo_pagina("texto\n\nPágina 12 de 80"), "12")
        self.assertEqual(extrair_rotulo_pagina("conteudo\nA-7"), "A-7")
        self.assertEqual(extrair_rotulo_pagina("texto\n- iv -"), "iv")

    def test_verify_citacao_correta_e_erro_de_troca_de_anexo(self):
        q = [x for x in self.perg if x["qid"].startswith("edital-ANXII-")][2]
        res_ok = self.ver.verificar({"quote": q["quote"], "pagina_fisica": q["page_phys_real"]})
        self.assertTrue(res_ok["ok"], res_ok)

        # pegar pagina do corpo que imprime o MESMO rotulo impresso (ex.: '3')
        fisicas_mesmo_rot = self.mp["rotulo_para_fisicas"][str(q["page_label_real"])]
        self.assertGreater(len(fisicas_mesmo_rot), 1)
        outra = [f for f in fisicas_mesmo_rot if f != q["page_phys_real"]][0]
        res_err = self.ver.verificar({"quote": q["quote"], "pagina_fisica": outra, "rotulo_citado": str(q["page_label_real"])})
        self.assertFalse(res_err["ok"])
        self.assertIn(q["page_phys_real"], res_err["detalhes"]["paginas_fisicas_que_contem_o_trecho"])
        self.assertIn("instrucao_para_o_auditor", res_ok)

    def test_verify_rotulo_sem_fisica_sinaliza_ambiguidade_e_rotulo_errado(self):
        res_rot = self.ver.verificar({"quote": self.perg[-1]["quote"], "rotulo_citado": str(self.perg[-1]["page_label_real"])})
        self.assertIn("paginas_fisicas_que_imprimem_esse_rotulo", res_rot["detalhes"])
        res_div = self.ver.verificar({"pagina_fisica": 40, "rotulo_citado": "9999"})
        self.assertFalse(res_div["ok"])
        self.assertTrue(any("imprime o rotulo" in m for m in res_div["problemas"]))


if __name__ == "__main__":
    unittest.main()
