"""Verificador que confere a pagina citada (fisica e/ou rotulo impresso) e o trecho contra o PDF."""
from __future__ import annotations

import re
from typing import Any

from .pagemap import construir_pagemap


def normalizar_texto(s: str) -> str:
    # unir hifenizacao de fim de linha e colapsar espacos
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s or "")
    return re.sub(r"\s+", " ", s).strip()


class VerificadorPDF:
    def __init__(self, pdf_path: str, max_paginas: int | None = None):
        from pypdf import PdfReader

        self.pdf_path = pdf_path
        self.mp = construir_pagemap(pdf_path, max_paginas=max_paginas)
        reader = PdfReader(pdf_path)
        n = self.mp["n_paginas_mapeadas"]
        self.textos_norm = [normalizar_texto(reader.pages[i].extract_text() or "") for i in range(n)]
        self.labels = [p["rotulo_impresso"] for p in self.mp["por_pagina"]]

    def verificar(self, chunk: dict[str, Any]) -> dict[str, Any]:
        quote = chunk.get("quote") or chunk.get("trecho_citado") or ""
        if not quote and chunk.get("text"):
            t = chunk["text"]
            # usar inicio e fim do texto do chunk (primeiros e ultimos 120 chars normalizados) como prova de presenca
            nt = normalizar_texto(t)
            quote = nt if len(nt) <= 240 else (nt[:120], nt[-120:])
        qnorm = normalizar_texto(quote) if isinstance(quote, str) else None
        q_pair = None if isinstance(quote, str) or not quote else (normalizar_texto(quote[0]), normalizar_texto(quote[1]))

        p_fis = chunk.get("pagina_fisica_inicio", chunk.get("pagina_fisica", chunk.get("page_phys", chunk.get("page"))))
        p_fis_end = chunk.get("pagina_fisica_fim", chunk.get("pagina_fisica_fim", chunk.get("page_end_phys", p_fis)))
        rot = chunk.get("rotulo_impresso_citado", chunk.get("rotulo_pagina_inicio", chunk.get("page_label")))
        # permissao de passar rotulo explicitamente citado pelo usuario no campo 'rotulo_citado'
        if "rotulo_citado" in chunk:
            rot = chunk["rotulo_citado"]

        def contem_na_pagina(p1: int, modo_par=False) -> bool:
            if p1 < 1 or p1 > len(self.textos_norm):
                return False
            t = self.textos_norm[p1 - 1]
            if modo_par and q_pair:
                return q_pair[0] in t and q_pair[1] in t
            if qnorm:
                return qnorm in t
            return True

        res: dict[str, Any] = {
            "pdf": self.pdf_path,
            "ok": True,
            "problemas": [],
            "detalhes": {},
        }

        # 1) Trecho presente na(s) pagina(s) fisica(s) citada(s)?
        if qnorm or q_pair:
            candidatas_citadas = list(range(int(p_fis), int(p_fis_end) + 1)) if p_fis is not None else []
            achou_na_citada = any(contem_na_pagina(p) for p in candidatas_citadas)
            res["detalhes"]["trecho_encontrado_na_faixa_fisica_citada"] = achou_na_citada
            if not achou_na_citada:
                onde = [i + 1 for i, t in enumerate(self.textos_norm) if (q_pair and q_pair[0] in t and q_pair[1] in t) or (qnorm and qnorm in t)]
                res["ok"] = False
                res["problemas"].append("O trecho citado NAO foi encontrado na pagina(s) fisica(s) indicada(s).")
                res["detalhes"]["paginas_fisicas_que_contem_o_trecho"] = onde[:20]
            else:
                if p_fis is not None and qnorm:
                    # em qual pagina exata esta
                    exatas = [p for p in candidatas_citadas if contem_na_pagina(p)]
                    res["detalhes"]["pagina_fisica_exata_do_trecho"] = exatas[0] if exatas else p_fis

        # 2) Coerencia entre pagina fisica informada e rotulo impresso citado
        if rot is not None:
            rot_s = str(rot).strip()
            fisicas_com_rotulo = self.mp["rotulo_para_fisicas"].get(rot_s, [])
            res["detalhes"]["paginas_fisicas_que_imprimem_esse_rotulo"] = fisicas_com_rotulo
            res["detalhes"]["rotulo_ambiguo_no_documento"] = len(fisicas_com_rotulo) > 1
            if p_fis is not None:
                r_da_pag = self.labels[int(p_fis) - 1] if 1 <= int(p_fis) <= len(self.labels) else None
                res["detalhes"]["rotulo_impresso_real_na_pagina_fisica_citada"] = r_da_pag
                bate = (r_da_pag is not None and str(r_da_pag) == rot_s)
                res["detalhes"]["pagina_fisica_corresponde_ao_rotulo_impresso_citado"] = bate
                if not bate:
                    res["ok"] = False
                    res["problemas"].append(
                        f"A pagina fisica {p_fis} imprime o rotulo '{r_da_pag}', NAO '{rot_s}'."
                    )
            else:
                # usuario citou SO rotulo impresso sem pagina fisica
                if not fisicas_com_rotulo:
                    res["ok"] = False
                    res["problemas"].append(f"Nenhuma pagina com rotulo impresso '{rot_s}' foi encontrada no PDF.")
                elif len(fisicas_com_rotulo) > 1:
                    # nao e erro do documento, mas e ambiguo para o auditor: precisa de pagina fisica junto
                    res["detalhes"]["aviso_ambiguidade"] = f"O rotulo impresso '{rot_s}' aparece em mais de uma pagina fisica ({fisicas_com_rotulo}). Informe a pagina fisica junto."

        # 3) Instrucao direta para o auditor
        if p_fis is not None and 1 <= int(p_fis) <= len(self.labels):
            real_lab = self.labels[int(p_fis) - 1]
            res["instrucao_para_o_auditor"] = (
                f"Abra no visualizador a PAGINA FISICA {int(p_fis)} (posicao no arquivo PDF)"
                + (f"; o numero impresso nessa pagina e '{real_lab}'." if real_lab is not None else " (pagina sem numero impresso legivel).")
            )
        elif rot is not None and res["detalhes"].get("paginas_fisicas_que_imprimem_esse_rotulo"):
            fis_list = res["detalhes"]["paginas_fisicas_que_imprimem_esse_rotulo"]
            res["instrucao_para_o_auditor"] = (
                f"O rotulo impresso '{rot}' corresponde a(s) pagina(s) fisica(s) {fis_list[:6]} no visualizador."
                + (" Ha ambiguidade: ha mais de uma pagina com esse rotulo impresso." if len(fis_list) > 1 else "")
            )
        return res
