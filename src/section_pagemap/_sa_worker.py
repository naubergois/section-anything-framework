"""Worker executado em subprocesso isolado com PYTHONPATH apontando para a lib section_anything.

Nao importa nada do nosso pacote (evita misturar versoes de pydantic/pdfplumber do vendor com o ambiente).
Uso: python3 _sa_worker.py <pdf_path> <out_json> <max_pages>
"""
import json
import sys


def main():
    pdf_path, out_json = sys.argv[1], sys.argv[2]
    max_pages = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    from section_anything import section

    kwargs = {"page_workers": 1}
    if max_pages > 0:
        kwargs["max_pages"] = max_pages
    tree = section(pdf_path, "free", **kwargs)
    lines = []
    if tree.extraction is not None and getattr(tree.extraction, "lines", None):
        for l in tree.extraction.lines:
            lines.append({"start": int(l.start), "end": int(l.end), "page": int(l.page), "text": l.text})
    chunks = []
    for c in tree.chunks(prefix=False):
        chunks.append({
            "heading_path": list(c.heading_path or []),
            "text": c.text or "",
            "start": c.start,
            "end": c.end,
            "page_start": c.page_start,
            "page_end": c.page_end,
            "text_page_start": c.text_page_start if c.text_page_start is not None else c.page_start,
            "text_page_end": c.text_page_end if c.text_page_end is not None else c.page_end,
        })
    secs = []
    for s in tree.sections:
        secs.append({
            "title": s.get("title", ""),
            "level": s.get("level", 1),
            "heading_path": list(s.get("heading_path") or []),
            "page_start": s.get("page_start"),
            "page_end": s.get("page_end"),
            "start": s.get("start"),
            "end": s.get("end"),
        })
    data = {
        "text": tree.text,
        "lines": lines,
        "chunks": chunks,
        "sections": secs,
        "n_pages": tree.pages if isinstance(tree.pages, int) else None,
        "warnings": list(tree.warnings or []),
        "library": "section-anything",
        "mode": "free",
        "cost_usd": tree.cost_usd,
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
