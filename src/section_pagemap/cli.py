"""CLI do framework Section Anything (pdf por secao com pagina fisica e impressa conferivel).

Uso:
  python -m section_pagemap.cli segment documento.pdf --out trechos.jsonl --preset edital --modo sections_pagemap
  python -m section_pagemap.cli pagemap documento.pdf --out mapa.json
  python -m section_pagemap.cli verify documento.pdf --chunk trecho.json   (ou --json-citacao '{"pagina_fisica":300,"rotulo_citado":"294","quote":"..."}')
"""
from __future__ import annotations

import argparse
import json
import sys

from .pagemap import construir_pagemap
from .presets import PRESETS
from .segment import montar_chunks, obter_base
from .verify import VerificadorPDF


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="section-anything-fw", description="Divide PDFs longos por seção e entrega página física e rótulo impresso conferíveis.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("segment", help="Divide um PDF em trechos JSONL (ou JSON com --json-lista)")
    sp.add_argument("pdf")
    sp.add_argument("--out", required=True, help="Caminho de saída (.jsonl por padrão)")
    sp.add_argument("--preset", choices=sorted(PRESETS.keys()), default=None, help="Preset de documento público brasileiro")
    sp.add_argument("--backend", choices=["auto", "section_anything", "builtin"], default="auto")
    sp.add_argument("--modo", choices=["sections_pagemap", "sections", "fixed", "fixed_pagemap"], default="sections_pagemap")
    sp.add_argument("--max-chars", type=int, default=None, help="Tamanho máximo (ou passo de janela no modo fixed); padrão do preset ou 2000")
    sp.add_argument("--max-pages", type=int, default=None)
    sp.add_argument("--vendor", default=None, help="Pasta com section-anything instalado via pip --target")
    sp.add_argument("--json-lista", action="store_true", help="Grava lista JSON em vez de JSONL")

    mp = sub.add_parser("pagemap", help="Extrai e grava o mapa página física <-> rótulo impresso")
    mp.add_argument("pdf")
    mp.add_argument("--out", required=True)
    mp.add_argument("--max-pages", type=int, default=None)

    vp = sub.add_parser("verify", help="Confere página citada e trecho contra o PDF; sai com código 0 se ok, 2 se não confere")
    vp.add_argument("pdf")
    vp.add_argument("--chunk", help="Arquivo JSON com um objeto de trecho/citação")
    vp.add_argument("--json-citacao", help="JSON literal da citação, ex.: {\"pagina_fisica\": 300, \"rotulo_citado\": \"294\"}")
    vp.add_argument("--max-pages", type=int, default=None)

    args = ap.parse_args(argv)

    if args.cmd == "pagemap":
        out = construir_pagemap(args.pdf, max_paginas=args.max_pages)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(f"Mapa salvo em {args.out}: {out['n_paginas_mapeadas']} páginas mapeadas, {out['n_paginas_com_rotulo_diferente_da_fisica']} com rótulo diferente da posição física.")
        return 0

    if args.cmd == "segment":
        max_chars = args.max_chars or PRESETS.get(args.preset or "", {}).get("max_chars", 2000)
        base = obter_base(args.pdf, backend=args.backend, preset=args.preset, max_pages=args.max_pages, vendor_dir=args.vendor)
        mp = construir_pagemap(args.pdf, max_paginas=args.max_pages)
        chunks = montar_chunks(base, mp, modo=args.modo, max_chars=max_chars)
        with open(args.out, "w", encoding="utf-8") as f:
            if args.json_lista:
                json.dump(chunks, f, ensure_ascii=False, indent=2)
            else:
                for c in chunks:
                    f.write(json.dumps(c, ensure_ascii=False) + "\n")
        print(f"{len(chunks)} trechos gravados em {args.out} (modo={args.modo}, backend={base['library']}, preset={args.preset or 'nenhum'}).")
        return 0

    if args.cmd == "verify":
        if args.chunk:
            obj = json.loads(open(args.chunk, encoding="utf-8").read())
        elif args.json_citacao:
            obj = json.loads(args.json_citacao)
        else:
            print("Informe --chunk ou --json-citacao", file=sys.stderr)
            return 1
        # Se vier chunk completo de segmentacao *_pagemap, o rotulo que ele mesmo afirma e o rotulo_pagina_inicio;
        # conferimos se o par afirmado bate com o PDF e se o texto existe ali.
        ver = VerificadorPDF(args.pdf, max_paginas=args.max_pages)
        res = ver.verificar(obj)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 2

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
