"""Segmentacao de PDFs longos por secoes (backend oficial section_anything ou builtin PT-BR) ou janelas fixas.

Todos os modos trabalham sobre o MESMO texto extraido (texto completo do backend) para que a comparacao
do experimento isole segmentacao e mapa de paginas, sem misturar diferenca de extrator de texto.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from .pagemap import construir_pagemap
from .presets import PRESETS, compilar_padroes, nivel_de_titulo

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_VENDOR = ROOT / "vendor"
DEFAULT_CACHE_DIR = ROOT / "cache_sa"


def _fingerprint(pdf_path: str) -> str:
    st = os.stat(pdf_path)
    h = hashlib.sha256(str(st.st_size).encode())
    with open(pdf_path, "rb") as f:
        h.update(f.read(1 << 20))
        if st.st_size > (1 << 20) + 65536:
            f.seek(-65536, os.SEEK_END)
            h.update(f.read(65536))
    return h.hexdigest()[:24]


def _carregar_via_section_anything(pdf_path: str, max_pages: int | None, vendor_dir: str | None, cache_dir: str | None, usar_cache: bool = True) -> dict[str, Any]:
    vendor = Path(vendor_dir) if vendor_dir else DEFAULT_VENDOR
    if not vendor.exists():
        raise RuntimeError(f"Pasta vendor da biblioteca section-anything nao encontrada: {vendor}. Instale com pip install --target {vendor} section-anything.")
    cdir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
    cdir.mkdir(parents=True, exist_ok=True)
    key = f"{_fingerprint(pdf_path)}_{max_pages or 0}_sa0129"
    cache_file = cdir / f"{key}.json"
    if usar_cache and cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    env = dict(os.environ)
    env["PYTHONPATH"] = str(vendor)
    # manter TMPDIR fora do SSD quando ja redirecionado pelo usuario; nao forcar gravacao em /tmp
    worker = Path(__file__).resolve().parent / "_sa_worker.py"
    cmd = [sys.executable, str(worker), pdf_path, str(cache_file) + ".tmp", str(max_pages or 0)]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode != 0 or not Path(str(cache_file) + ".tmp").exists():
        raise RuntimeError(f"section_anything falhou no PDF {pdf_path}:\n{proc.stderr[-1500:]}")
    os.replace(str(cache_file) + ".tmp", cache_file)
    return json.loads(cache_file.read_text(encoding="utf-8"))


def _spans_de_lines(lines: list[dict], n_paginas: int) -> list[tuple[int, int, int]]:
    """Lista ordenada por char_start de (char_start, char_end, pagina_fisica) cobrindo cada linha."""
    return sorted((l["start"], l["end"], l["page"]) for l in lines)


class OffsetMap:
    """Converte offsets de caracteres [a, b) do texto global em paginas fisicas (1-indexadas)."""

    def __init__(self, spans: list[tuple[int, int, int]], n_paginas: int, text_len: int):
        # spans = (char_start, char_end, page)
        self.spans = sorted(spans, key=lambda s: s[0])
        self.starts = [s[0] for s in self.spans]
        self.n_paginas = n_paginas
        self.text_len = text_len

    def pagina_de_offset(self, pos: int) -> int:
        pos = max(0, min(pos, max(0, self.text_len - 1)))
        # achar ultimo span com start <= pos
        i = bisect.bisect_right(self.starts, pos) - 1
        if i < 0:
            return self.spans[0][2] if self.spans else 1
        # se pos esta numa lacuna entre linhas (\n), pertence a pagina da linha anterior ou proxima
        return self.spans[i][2]

    def faixa(self, a: int | None, b: int | None, fb_start: int, fb_end: int) -> tuple[int, int]:
        if a is None or b is None or b <= a:
            return fb_start, fb_end
        p1 = self.pagina_de_offset(a)
        # usar b-1 pois [a,b) e aberto no fim; se b-1 cair em separador \n da pagina seguinte nao estica indevidamente:
        p2 = self.pagina_de_offset(b - 1)
        if p2 < p1:
            p2 = p1
        return p1, p2


def _carregar_builtin(pdf_path: str, max_pages: int | None, preset: str | None) -> dict[str, Any]:
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    n_pages = len(reader.pages)
    n = min(n_pages, max_pages) if max_pages else n_pages
    partes = []
    spans = []
    pos = 0
    for p in range(1, n + 1):
        t = reader.pages[p - 1].extract_text() or ""
        partes.append(t)
        spans.append((pos, pos + len(t), p))
        pos += len(t) + 1  # +1 do '\n' separador
    texto = "\n".join(partes)
    padroes = compilar_padroes(preset)
    max_chars = PRESETS.get(preset or "", {}).get("max_chars", 1800)

    # encontrar ocorrencias de titulos com suas posicoes no texto
    marcos = []
    cursor = 0
    for pag in range(1, n + 1):
        bloco = partes[pag - 1]
        offset_bloco = cursor
        cursor += len(bloco) + 1
        for linha in bloco.splitlines():
            ls = linha.strip()
            if not ls or len(ls) > 130:
                continue
            ok = False
            for rx in padroes:
                if rx.search(ls):
                    ok = True
                    break
            if ok:
                # nivel especifico do regex se preset indicou grupo 2
                lvl = nivel_de_titulo(ls)
                for rx in padroes:
                    m = rx.search(ls)
                    if m and rx.groups == 2 and m.group(2):
                        # aditivo: '1.1' no grupo 1 ou grupo 2 explicito
                        if re.fullmatch(r"\d+(?:\.\d+)*", m.group(1)):
                            lvl = min(1 + m.group(1).count("."), 6)
                        else:
                            lvl = 2
                        break
                idx = texto.find(linha, offset_bloco)
                if idx != -1 and idx < offset_bloco + len(bloco):
                    marcos.append((idx, idx + len(linha), ls, lvl))
        offset_bloco = cursor

    # deduplicar marcos na mesma posicao
    vistos = set()
    marcos_u = []
    for m in sorted(marcos):
        if m[0] not in vistos:
            vistos.add(m[0])
            marcos_u.append(m)

    sections = []
    stack: list[tuple[int, str]] = []
    for k, (a, b, title, lvl) in enumerate(marcos_u):
        end = marcos_u[k + 1][0] if k + 1 < len(marcos_u) else len(texto)
        while stack and stack[-1][0] >= lvl:
            stack.pop()
        path = [t for _, t in stack] + [title]
        stack.append((lvl, title))
        sections.append({
            "title": title, "level": lvl, "heading_path": path,
            "start": a, "end": max(a, end), "page_start": None, "page_end": None,
        })
    if not sections and texto.strip():
        sections = [{"title": "(Texto integral)", "level": 1, "heading_path": ["(Texto integral)"], "start": 0, "end": len(texto), "page_start": None, "page_end": None}]

    omap = OffsetMap(spans, n, len(texto))
    for s in sections:
        p1, p2 = omap.faixa(s["start"], s["end"], 1, n)
        s["page_start"], s["page_end"] = p1, p2

    # dividir cada secao em pedacos <= max_chars por quebras de paragrafo/linha
    chunks = []
    for si, s in enumerate(sections):
        a, b = s["start"], s["end"]
        # pular cabecalho puro sem corpo? manter regra transparente: inclui titulo + corpo da secao propria
        cortes = []
        cur = a
        while cur < b:
            fim = min(cur + max_chars, b)
            if fim < b:
                nl = texto.rfind("\n", cur + max_chars // 2, fim)
                if nl != -1:
                    fim = nl
            ped = texto[cur:fim].strip()
            if len(ped) >= 40 or cur + max_chars >= b:
                # recalcular offsets sem bordas de espaco para start/end exatos do texto
                sa = texto.find(ped[:40], cur, fim) if ped else cur
                if sa == -1:
                    sa = cur
                ea = sa + len(ped)
                p1, p2 = omap.faixa(sa, ea, s["page_start"], s["page_end"])
                cortes.append((si, s["heading_path"], ped, sa, ea, s["page_start"], s["page_end"], p1, p2))
            cur = max(fim, cur + 1) if fim > cur else cur + max_chars
        for item in cortes:
            chunks.append({
                "heading_path": item[1], "text": item[2], "start": item[3], "end": item[4],
                "page_start": item[5], "page_end": item[6], "text_page_start": item[7], "text_page_end": item[8],
            })

    return {"text": texto, "lines": [{"start": a, "end": e, "page": p} for a, e, p in spans], "chunks": chunks, "sections": sections, "n_pages": n, "library": "builtin", "mode": "free", "cost_usd": 0.0}


def obter_base(pdf_path: str, backend: str = "auto", preset: str | None = None, max_pages: int | None = None, vendor_dir: str | None = None, cache_dir: str | None = None) -> dict[str, Any]:
    if backend == "auto":
        backend = "section_anything" if (Path(vendor_dir) if vendor_dir else DEFAULT_VENDOR).exists() else "builtin"
    if backend == "section_anything":
        return _carregar_via_section_anything(pdf_path, max_pages, vendor_dir, cache_dir)
    return _carregar_builtin(pdf_path, max_pages, preset)


def montar_chunks(base: dict[str, Any], mp: dict[str, Any], modo: str, max_chars: int = 2000, max_paginas_secao: bool = False, texto_fonte: str = "lib") -> list[dict[str, Any]]:
    """
    modo: 'fixed' | 'fixed_pagemap' | 'sections' | 'sections_pagemap'
    - fixed / sections nao expoem rotulo impresso nos campos de citacao (reproduzem ferramenta base que conta so pagina fisica);
    - *_pagemap expoem o par (pagina_fisica, rotulo_impresso) do proprio texto e o indice reverso de rotulos para checagem.
    - max_paginas_secao=True simula usar page_start/page_end da secao inteira em vez de text_page_start/end do chunk.
    """
    if modo not in ("fixed", "fixed_pagemap", "sections", "sections_pagemap"):
        raise ValueError(f"Modo invalido: {modo}")
    tem_map = modo.endswith("_pagemap")
    omap = OffsetMap(_spans_de_lines(base["lines"], mp["n_paginas_mapeadas"]), mp["n_paginas_mapeadas"], len(base["text"]))
    labels = [p["rotulo_impresso"] for p in mp["por_pagina"]]

    bruto: list[dict[str, Any]] = []
    if modo.startswith("fixed"):
        txt = base["text"]
        for i in range(0, len(txt), max_chars):
            piece = txt[i:i + max_chars]
            if not piece.strip():
                continue
            # span exato do texto nao-vazio
            left = i + (len(piece) - len(piece.lstrip()))
            right = i + len(piece.rstrip())
            tps, tpe = omap.faixa(left, right, 1, mp["n_paginas_mapeadas"])
            bruto.append({
                "heading_path": [], "text": piece, "start": left, "end": right,
                "page_start": tps, "page_end": tpe, "text_page_start": tps, "text_page_end": tpe,
            })
    else:
        for c in base["chunks"]:
            item = dict(c)
            if texto_fonte == "span" and c.get("start") is not None and c.get("end") is not None and c["end"] > c["start"]:
                item["text"] = base["text"][c["start"]:c["end"]].strip()
            if max_paginas_secao:
                item["text_page_start"] = c["page_start"]
                item["text_page_end"] = c["page_end"]
            bruto.append(item)

    out = []
    for idx, c in enumerate(bruto):
        hp = list(c.get("heading_path") or [])
        ps = int(c["text_page_start"] or 1)
        pe = int(c["text_page_end"] or ps)
        rl1 = labels[ps - 1] if 1 <= ps <= len(labels) else None
        rl2 = labels[pe - 1] if 1 <= pe <= len(labels) else None
        d = {
            "chunk_index": idx,
            "modo": modo,
            "backend": base["library"],
            "heading_path": hp,
            "secao": " > ".join(hp) if hp else "(sem seção — janela fixa)",
            "text": c["text"],
            "texto_com_titulo": (" > ".join(hp) + "\n\n" + c["text"]) if hp else c["text"],
            "pagina_fisica_inicio": ps,
            "pagina_fisica_fim": pe,
            "secao_pagina_fisica_inicio": c.get("page_start"),
            "secao_pagina_fisica_fim": c.get("page_end"),
            "largura_faixa_paginas_citadas": pe - ps + 1,
        }
        if tem_map:
            d["rotulo_pagina_inicio"] = rl1
            d["rotulo_pagina_fim"] = rl2
            d["par_pagina_fisica_e_impressa"] = {
                "inicio": {"fisica": ps, "impresso": rl1},
                "fim": {"fisica": pe, "impresso": rl2},
            }
            # citacao amigavel inequivoca: ambos os numeros explicitamente nomeados
            if rl1 is not None and str(rl1) != str(ps):
                cit = f"Página física {ps} do arquivo PDF (rótulo impresso no documento: {rl1})"
            elif rl1 is not None:
                cit = f"Página {ps} (física e impressa coincidem)"
            else:
                cit = f"Página física {ps} do arquivo PDF (sem rótulo impresso legível)"
            if pe != ps:
                cit += f" até página física {pe}" + (f" (impresso {rl2})" if rl2 is not None else "")
            d["citacao_conferivel"] = cit
        else:
            # No modo sem pagemap so se informa a posicao do PDF, igual a biblioteca base que avisa contar paginas do PDF
            d["citacao_conferivel"] = f"page {ps}" + (f"–{pe}" if pe != ps else "") + " (posição física do PDF; rótulo impresso não fornecido)"
        out.append(d)
    return out
