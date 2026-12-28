"""Presets de segmentacao para documentos publicos brasileiros (padroes de regex de titulos)."""
import re

_PRE_NUM_COMUM = [
    # 1. TITULO / 1.1 Titulo / 1.1.1 Titulo (nao pega referencia de pagina solta)
    (r"^\s*(\d+(?:\.\d+){0,5})\s*[.–-]?\s+([A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9].{2,110})\s*$", None),
    (r"^\s*(CAP[ÍI]TULO|Cap[íi]tulo)\s+([IVXLC0-9]+)\b.*$", 1),
    (r"^\s*(SE[ÇC][ÃA]O|Se[çc][ãa]o)\s+([IVXLC0-9]+)\b.*$", 1),
    (r"^\s*(ANEXO|Anexo|AP[ÊE]NDICE|Ap[êe]ndice)\s+([A-Z0-9IVX]+)\b.*$", 1),
]

PRESETS = {
    "edital": {
        "nome": "edital",
        "max_chars": 1800,
        "padroes_extra": [
            (r"^\s*(DO OBJETO|DA LICITA[ÇC][ÃA]O|DAS CONDI[ÇC][ÕO]ES|DO HABILITA|DO LOTE|DOS CRIT[ÉE]RIOS|TERMOS DE REFER[ÊE]NCIA|MINUTA DO CONTRATO|ORIENTA[ÇC][ÕO]ES)\b.*$", 1),
            (r"^\s*(\d{1,2})\s*[-.]\s*([A-ZÁÉÍÓÚÂÊÔÃÕÇ].{4,110})$", 2),
        ],
    },
    "auditoria": {
        "nome": "auditoria",
        "max_chars": 1800,
        "padroes_extra": [
            (r"^\s*(SUM[ÁA]RIO EXECUTIVO|RELAT[ÓO]RIO DE AUDITORIA|ACHADO|CONCLUS[ÃA]O|RECOMENDA[ÇC][ÕO]ES|ACHADO DE AUDITORIA)\b.*$", 1),
            (r"^\s*(\d+\.\d+)\s+([A-ZÁÉÍÓÚÂÊÔÃÕÇ].{2,110})$", 2),
        ],
    },
    "contrato": {
        "nome": "contrato",
        "max_chars": 1600,
        "padroes_extra": [
            (r"^\s*(CL[ÁA]USULA)\s+([A-Z]+|PRIMEIRA|SEGUNDA|TERCEIRA|QUARTA|QUINTA|S[ÉE]TIMA|S[ÉE]TIMA)\b.*$", 1),
            (r"^\s*(Art\.?|ARTIGO)\s*(\d{1,4})\s*[º°.]?", 2),
        ],
    },
    "diario_oficial": {
        "nome": "diario_oficial",
        "max_chars": 1500,
        "padroes_extra": [
            (r"^\s*(PORTARIA|RESOLU[ÇC][ÃA]O|DECRETO|INSTRU[ÇC][ÃA]O NORMATIVA|EDITAL|CONTRATO|AVISO)\s+(N[º°.]*\s*)?[0-9/.\-A-Z]+\b.*$", 1),
            (r"^\s*(Art\.?|ARTIGO)\s*(\d{1,4})\s*[º°.]?", 2),
        ],
    },
}


def compilar_padroes(preset_nome: str | None = None):
    extras = PRESETS.get(preset_nome or "", {}).get("padroes_extra", [])
    compiled = []
    for pat, _ in extras + _PRE_NUM_COMUM:
        compiled.append(re.compile(pat))
    return compiled


def nivel_de_titulo(texto: str) -> int:
    s = texto.strip()
    m = re.match(r"^(\d+(?:\.\d+)*)", s)
    if m and not re.match(r"^\d{4}$", m.group(1)):
        return min(1 + m.group(1).count("."), 6)
    if re.match(r"^(ANEXO|AP[ÊE]NDICE|CAP[ÍI]TULO|SE[ÇC][ÃA]O)\b", s, re.I):
        return 1
    if re.match(r"^(Art\.?|ARTIGO)\b", s):
        return 3
    return 2
