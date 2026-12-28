"""Mapa pagina fisica <-> rotulo impresso para PDFs longos brasileiros.

Combina:
1) /PageLabels do PDF quando definido explicitamente no catalogo (rotulo oficial logico);
2) leitura de rodape/cabecalho via pypdf (numeros arabicos, romanos, codigos de anexo 'A-1', 'Página 12 de 80');
3) interpolacao conservadora de buracos entre rotulos numericos da MESMA serie (mesmo prefixo/sufixo)
   quando a aritmetica fecha exatamente; caso contrario deixa None (nunca inventa numero para capa).

Indices de pagina fisica sao SEMPRE 1-indexados (1 = primeira pagina do arquivo PDF).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

ROMANOS = {"i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx"}

_PADROES = [
    # (regex, grupo do rotulo) — aplicados primeiro nas ultimas linhas (rodape), depois primeiras (cabecalho)
    (re.compile(r"^\s*(?:p[áa]gina|pag\.?|p\.)\s*([0-9]{1,4}|[ivxlcdm]+)\s*(?:(?:de|/)\s*[0-9]{1,4})?\s*$", re.I), 1),
    (re.compile(r"^\s*(?:fls?\.?|folha)\s*([0-9]{1,4})\s*(?:/\s*[0-9]{1,4})?\s*$", re.I), 1),
    (re.compile(r"^\s*([A-Z]{1,3}-[0-9]{1,4}|[A-Z]-\d{1,4})\s*$", re.I), 1),
    (re.compile(r"^\s*[-–—]?\s*([0-9]{1,4}|[ivxlcdm]{1,7})\s*[-–—]?\s*$", re.I), 1),
    (re.compile(r".*\b([0-9]{1,4})\s*/\s*[0-9]{1,4}\s*$"), 1),
]


def normalizar_rotulo(txt: str) -> str:
    t = txt.strip().lower()
    if t in ROMANOS:
        return t
    m = re.fullmatch(r"([a-z]{1,3}-)?0*([0-9]+)", t)
    if m:
        pref = m.group(1).upper() if m.group(1) else ""
        return f"{pref}{int(m.group(2))}"
    return txt.strip()


def extrair_rotulo_pagina(texto: str) -> str | None:
    if not texto:
        return None
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    if not linhas:
        return None
    candidatos = linhas[-4:] + linhas[:3]
    for linha in candidatos:
        for rx, g in _PADROES:
            m = rx.match(linha)
            if m:
                return normalizar_rotulo(m.group(g))
    return None


def _partes_serie(rot: str) -> tuple[str, str]:
    """Separa prefixo nao numerico e numero final para checar se estamos na mesma serie de numeracao."""
    m = re.fullmatch(r"([^0-9]*)(\d+)([^0-9]*)", rot)
    if not m:
        return ("", "")
    return (m.group(1).upper(), m.group(3))


def construir_pagemap(pdf_path: str, max_paginas: int | None = None) -> dict[str, Any]:
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    n_total = len(reader.pages)
    n = min(n_total, max_paginas) if max_paginas else n_total
    root = reader.trailer["/Root"]
    tem_pagelabels_pdf = "/PageLabels" in root
    pl = list(reader.page_labels) if len(reader.page_labels) >= n else []
    if pl and len(pl) < n_total:
        pl = pl + [str(i + 1) for i in range(len(pl), n_total)]

    paginas: dict[int, dict[str, Any]] = {}
    explicitos: dict[int, str | None] = {}

    for p in range(1, n + 1):
        txt = ""
        try:
            txt = reader.pages[p - 1].extract_text() or ""
        except Exception:
            txt = ""
        if tem_pagelabels_pdf and pl and p - 1 < len(pl):
            rot = normalizar_rotulo(str(pl[p - 1]))
            fonte = "pdf_pagelabels"
            # checagem suave contra rodape quando ha numero de rodape legivel
            rodape = extrair_rotulo_pagina(txt)
            explicitos[p] = rot
        else:
            rodape = extrair_rotulo_pagina(txt)
            rot = rodape
            fonte = "rodape_detectado" if rodape is not None else "nao_detectado"
            explicitos[p] = rot
        paginas[p] = {
            "pagina_fisica": p,
            "rotulo_impresso": rot,
            "fonte_rotulo": fonte,
            "rotulo_impresso_rodape_leitura": rodape,
            "diverge_da_posicao_fisica": (rot is not None and str(rot) != str(p)),
        }

    # Preenchimento conservador de buracos entre dois rotulos numericos da mesma serie
    p_preenchida = {p: paginas[p]["rotulo_impresso"] for p in range(1, n + 1)}
    for a in range(1, n + 1):
        ra = p_preenchida[a]
        if ra is None:
            continue
        b = a + 1
        while b <= n and p_preenchida[b] is None:
            b += 1
        if b > n:
            break
        rb = p_preenchida[b]
        if _partes_serie(ra) == _partes_serie(rb) and re.search(r"\d", ra) and re.search(r"\d", rb):
            pref, suf = _partes_serie(ra)
            na = int(re.sub(r"\D", "", ra))
            nb = int(re.sub(r"\D", "", rb))
            if nb - na == (b - a):
                for k in range(1, b - a):
                    nova = f"{pref}{na + k}{suf}" if suf else f"{pref}{na + k}"
                    paginas[a + k]["rotulo_impresso"] = nova
                    paginas[a + k]["fonte_rotulo"] = "sequencia_interpolada"
                    paginas[a + k]["diverge_da_posicao_fisica"] = (str(nova) != str(a + k))

    # Indice reverso: rotulo -> lista de paginas fisicas (para detectar ambiguidade de anexos que reiniciam em 1)
    reverso: dict[str, list[int]] = {}
    for p in range(1, n + 1):
        r = paginas[p]["rotulo_impresso"]
        if r is not None:
            reverso.setdefault(str(r), []).append(p)
    reverso = {k: sorted(v) for k, v in sorted(reverso.items(), key=lambda kv: kv[1][0])}

    n_divergentes = sum(1 for p in range(1, n + 1) if paginas[p]["diverge_da_posicao_fisica"])
    n_sem_rotulo = sum(1 for p in range(1, n + 1) if paginas[p]["rotulo_impresso"] is None)
    return {
        "pdf": pdf_path,
        "n_paginas_arquivo": n_total,
        "n_paginas_mapeadas": n,
        "tem_pagelabels_oficial_pdf": bool(tem_pagelabels_pdf),
        "n_paginas_com_rotulo_diferente_da_fisica": n_divergentes,
        "n_paginas_sem_rotulo_determinado": n_sem_rotulo,
        "n_rotulos_repetidos_ambiguos": sum(1 for v in reverso.values() if len(v) > 1),
        "por_pagina": [paginas[p] for p in range(1, n + 1)],
        "rotulo_para_fisicas": reverso,
    }


def lista_labels_de_mapa(mp: dict[str, Any]) -> list[str | None]:
    return [p["rotulo_impresso"] for p in mp["por_pagina"]]
