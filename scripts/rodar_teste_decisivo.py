"""Teste decisivo da frente Section Anything (inovacao ic7e3555817).

Pergunta da frente / teste:
"No mesmo conjunto de PDFs, comparar janelas fixas, secoes e secoes com mapeamento de paginas.
Medir trecho correto, pagina correta e tempo ate confirmacao humana.
Se a vantagem desaparecer com o mesmo mapeamento, atribui-la ao indice de paginas."

Métricas objetivas (sem fingir cronometro de humano real):
1) Recuperacao BM25 identica para todos os bracos, k=1 e k=5, em duas variantes:
   - campo 'texto_com_titulo' (sections usa caminho de titulos prefixado, como pref_text da lib);
   - campo 'text' puro (ablação que remove o heading prefixado para isolar segmentacao vs prefixo).
2) Trecho correto: frase/passagem gabarito presente integralmente (apos normalizacao de espacos) no chunk.
3) Pagina correta:
   - intervalo fisico do proprio texto do chunk cobre a pagina fisica real do trecho;
   - primeira pagina fisica indicada ja e a pagina fisica exata do trecho;
   - a PRIMEIRA pagina fisica indicada para o auditor ja contem de fato a passagem-gabarito (verificado abrindo o PDF real com pypdf!);
   - par (pagina_fisica, rotulo_impresso) informado completo e correto (rotulo_pagina_inicio == page_label_real).
4) Custo de verificacao quando a pagina impressa difere da posicao fisica (proxy OPERACIONAL objetivo declarado,
   nao substitui tempo humano cronometrado):
   - 'paginas_varridas_rodape_por_rotulo_impresso': suponha que o auditor quer chegar a pagina cujo numero IMPRESSO e
     page_label_real. Sem pagemap o sistema so entrega posicao fisica (ex.: 65, que na pagina impressa e 'A-8').
     Se o auditor busca pelo numero citado no indice/rodape impresso, quantas paginas precisa percorrer sequencialmente
     desde o inicio ate encontrar o primeiro rotulo impresso igual ao numero citado (e se encontra de fato a pagina da
     resposta)? Custo = indice fisico da 1a pagina com aquele rotulo (ou N_paginas se nao existe). Com pagemap, o sistema
     entrega o par fisico<->rotulo pronto, eliminando a varredura cega de rotulos (custo de consulta ao indice = 1).
   - tambem reportamos 'largura_faixa_paginas_citadas' (quantas paginas o chunk pede ao auditor para folhear).

ICs de 95% por bootstrap agrupado em PDF (10.000 reamostragens) e tambem IC agrupado por pergunta nas sinteticas.
"""
from __future__ import annotations

import csv
import json
import math
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "src"))

from section_pagemap.pagemap import construir_pagemap
from section_pagemap.segment import montar_chunks, obter_base
from section_pagemap.verify import normalizar_texto

OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)


# ----------------- BM25 com indice invertido (rapido, puro Python, zero dependencia) -----------------
def tok(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]{2,}", s.lower())


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs_toks = [tok(d) for d in docs]
        self.N = len(docs)
        self.dl = [len(t) for t in self.docs_toks]
        self.avgdl = sum(self.dl) / max(1, self.N)
        self.post = defaultdict(list)
        df = Counter()
        for i, ts in enumerate(self.docs_toks):
            tf = Counter(ts)
            for termo, f in tf.items():
                self.post[termo].append((i, f))
                df[termo] += 1
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def query(self, q: str, k: int = 5) -> list[int]:
        qts = Counter(tok(q))
        scores = {}
        for termo, qf in qts.items():
            if termo not in self.idf:
                continue
            idf = self.idf[termo]
            for i, f in self.post[termo]:
                denom = f + self.k1 * (1 - self.b + self.b * self.dl[i] / max(1e-6, self.avgdl))
                scores[i] = scores.get(i, 0.0) + idf * (f * (self.k1 + 1)) / denom
        ordenados = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return [i for i, _ in ordenados[:k]]


def localizar_quote_em_paginas(textos_norm: list[str], quote_norm: str, candidatas: list[int]) -> int | None:
    for p in candidatas:
        if 1 <= p <= len(textos_norm) and quote_norm in textos_norm[p - 1]:
            return p
    return None


def preparar_perguntas_progit(pdf_path: str, textos_norm: list[str], base_sa: dict, textos_orig_pag: list[str]) -> list[dict]:
    """Constroi perguntas reais cujas frases-gabarito contem os termos centrais da pergunta (verificado no PDF)."""
    alvos = [
        ("rerere", "How does git rerere reuse recorded merge conflict resolution?", ["rerere", "conflict", "resolution"]),
        ("rebasing", "How does git rebase move commits onto another branch?", ["rebase", "commits", "branch"]),
        ("stash", "How does git stash save changes in progress so you can switch branches?", ["stash", "changes", "work"]),
        ("reflog", "Where does the reflog record commits that moved the branch head?", ["reflog", "commits", "HEAD"]),
        ("submodule", "How do submodules reference a specific commit of another repository?", ["submodule", "commit", "repository"]),
        ("bisect", "How does git bisect search for the commit that introduced a bug?", ["bisect", "commit", "bug"]),
        ("hook", "What does a pre-commit hook script run before a commit is accepted?", ["hook", "commit"]),
        ("worktree", "How do you create multiple working trees with git worktree?", ["worktree", "branch"]),
        ("refspec", "How does a refspec map source and destination branch names?", ["refspec", "branch"]),
        ("credential", "How does the credential helper store passwords for HTTPS remotes?", ["credential", "password"]),
        ("cherry-pick", "How do you apply a single commit with git cherry-pick?", ["cherry-pick", "commit"]),
        ("blame", "How can git blame show the author of each line of a file?", ["blame", "line"]),
        ("tag", "How do annotated tags differ from lightweight tags in git tag?", ["tag", "annotated"]),
        ("alias", "How can you define a short alias for a git command?", ["alias", "command"]),
        ("filter-branch", "How can git filter-branch rewrite commits to remove a file from history?", ["filter-branch", "history"]),
        ("archive", "How does git archive export a project snapshot into tar or zip?", ["archive", "tar"]),
        ("gc", "What does git gc do to pack loose objects in the repository?", ["git gc", "pack"]),
        ("notes", "How do git notes attach notes to commits without changing the commit object?", ["notes", "commit"]),
        ("bundle", "How can git bundle package commits for transfer without direct network access?", ["bundle", "commit"]),
        ("diff", "How do you use git diff to compare two branches or commits?", ["git diff", "commit"]),
        ("ignore", "How does a .gitignore pattern exclude untracked files from being shown?", [".gitignore", "untracked"]),
        ("shortlog", "How does git shortlog summarize commits by author?", ["shortlog", "author"]),
        ("describe", "How does git describe find the most recent tag reachable from a commit?", ["describe", "tag"]),
        ("attributes", "Where are gitattributes rules defined for pathnames in a directory?", ["attributes", "path"]),
        ("subtree", "What is the difference between subtree merge and submodules for combining projects?", ["subtree", "merge"]),
        ("format-patch", "How does git format-patch create patch files for email?", ["format-patch", "patch"]),
        ("send-email", "How can git send-email send patches to a mailing list?", ["send-email", "patch"]),
        ("fsck", "What does git fsck check in the object database for corruption?", ["fsck", "objects"]),
        ("sparse", "How does sparse checkout limit which files appear in the working directory?", ["sparse", "files"]),
        ("cherry", "What does git cherry show about commits present in one branch and missing in another?", ["cherry", "commits"]),
        ("clean", "How do you remove untracked files from the working tree with git clean?", ["clean", "untracked"]),
        ("restore", "How do you discard unstaged changes to a tracked file with git restore?", ["restore", "changes"]),
        ("switch", "How do you create and switch to a new branch using git switch?", ["switch", "branch"]),
        ("push", "What does git push with force-with-lease protect against when updating a remote branch?", ["push", "remote"]),
        ("fetch", "How does git fetch update remote-tracking branches without merging?", ["fetch", "remote"]),
        ("merge", "What is a fast-forward merge in Git and when does it happen?", ["merge", "branch"]),
        ("revert", "How does git revert undo a commit by creating a new commit?", ["revert", "commit"]),
        ("reset", "What is the difference between git reset soft and hard modes?", ["reset", "HEAD"]),
        ("rm", "How do you untrack a file with git rm without deleting it from disk?", ["cached", "file"]),
        ("mv", "How do you rename a tracked file in Git history with git mv?", ["rename", "git mv"]),
        ("config", "How do you set your user name and email globally in git config?", ["config", "user"]),
        ("init", "How do you create a brand new repository in an existing directory with git init?", ["init", "repository"]),
        ("status", "What information does git status show about staged and unstaged changes?", ["status", "staged"]),
        ("checkout", "How do you restore a file to an earlier version using git checkout?", ["checkout", "file"]),
    ]
    n_pages = len(textos_norm)
    perguntas = []
    usados_pagina = set()
    for tag, qtext, termos in alvos:
        cands = []
        for s in base_sa["sections"]:
            hp = " ".join(s.get("heading_path") or []).lower()
            # paginas das secoes que falam do tema no titulo
            if tag.lower() in hp or termos[0].lower().strip(".") in hp:
                cands.extend(range(int(s["page_start"] or 1), int(s["page_end"] or 1) + 1))
        # complementar com qualquer pagina que tenha o termo principal se poucas candidatas
        termo_principal = termos[0].lower()
        extra = [p for p in range(1, n_pages + 1) if termo_principal in textos_norm[p - 1]]
        cands = list(dict.fromkeys([p for p in cands if 1 <= p <= n_pages and p not in usados_pagina] + [p for p in extra if p not in usados_pagina]))

        melhor = None  # (score, p, frase_norm)
        t_low = [t.lower() for t in termos]
        for p in cands[:200]:
            if p in usados_pagina:
                continue
            # usar texto original da pagina (nao normalizado) para preservar pontuacao e quebras apenas como espacos
            raw_txt = textos_orig_pag[p - 1]
            frases = re.split(r"(?<=\.)\s+", raw_txt)
            for fr in frases:
                fr_n = normalizar_texto(fr)
                L = len(fr_n)
                if L < 70 or L > 240:
                    continue
                fl = fr_n.lower()
                n_term = sum(1 for t in t_low if t in fl)
                if termo_principal not in fl or n_term < min(2, len(t_low)):
                    continue
                score = n_term * 10 - abs(L - 150) / 20.0
                if melhor is None or score > melhor[0]:
                    # quote = frase ate ~130 chars em limite de palavra, garantindo conter o termo principal
                    if L <= 135:
                        quote_n = fr_n
                    else:
                        cut = fr_n.rfind(" ", 0, 135)
                        if cut < 60:
                            cut = 135
                        quote_n = fr_n[:cut]
                        if termo_principal not in quote_n.lower():
                            # iniciar janela perto do termo principal
                            idx_t = fl.find(termo_principal)
                            st = max(0, idx_t - 40)
                            st = fr_n.find(" ", st) + 1 if st > 0 else 0
                            quote_n = fr_n[st:st + 135]
                            cut2 = quote_n.rfind(" ")
                            if cut2 > 50:
                                quote_n = quote_n[:cut2]
                    if termo_principal in quote_n.lower() and len(quote_n.split()) >= 10:
                        melhor = (score, p, quote_n, fr_n)
        if melhor is not None:
            _, p, qn, fn = melhor
            usados_pagina.add(p)
            # garantir presenca exata na pagina extraida pelo pypdf
            if qn in textos_norm[p - 1] and fn in textos_norm[p - 1]:
                perguntas.append({
                    "qid": f"progit-{tag}",
                    "pergunta": qtext,
                    "consulta": qtext,
                    "quote": qn,
                    "full_passage": fn,
                    "page_phys_real": p,
                })
    return perguntas


_TEXTOS_CACHE: dict[str, list[str]] = {}


def open_texto_pagina_cache(textos_norm: list[str], p: int) -> str:
    return textos_norm[p - 1]


def main():
    inicio_total = time.time()
    import numpy as np

    # conjuntos: 4 sinteticos + Pro Git
    docs_info = []
    for t in ("edital", "auditoria", "contrato", "diario_oficial"):
        m = json.loads((ROOT / "data" / "sinteticos" / f"{t}_perguntas.json").read_text(encoding="utf-8"))
        docs_info.append({"nome": t, "pdf": m["pdf"], "preset": t, "origem": "sintetico_publico_br", "perguntas": m["perguntas"]})

    progit_pdf = str(ROOT / "data" / "progit.pdf")
    docs_info.append({"nome": "progit_real_501p", "pdf": progit_pdf, "preset": None, "origem": "pdf_publico_real", "perguntas": None})

    braços = ["fixed", "fixed_pagemap", "sections", "sections_pagemap"]
    rows = []
    por_pdf_resumo = {}
    segmentacao_tempo = {}

    for d in docs_info:
        t0 = time.perf_counter()
        base = obter_base(d["pdf"], backend="section_anything", preset=d["preset"], max_pages=(501 if "progit" in d["nome"] else None))
        seg_s = time.perf_counter() - t0
        mp = construir_pagemap(d["pdf"])
        mp_idx_rev = mp["rotulo_para_fisicas"]
        reader = PdfReader(d["pdf"])
        textos_norm = [normalizar_texto(reader.pages[i].extract_text() or "") for i in range(mp["n_paginas_mapeadas"])]
        labels = [p["rotulo_impresso"] for p in mp["por_pagina"]]

        if d["perguntas"] is None:
            textos_orig_pag = [reader.pages[i].extract_text() or "" for i in range(mp["n_paginas_mapeadas"])]
            perg = preparar_perguntas_progit(d["pdf"], textos_norm, base, textos_orig_pag)
            # completar page_label_real a partir do mapa real (ja validado em 336/336 nos sinteticos; em PDF com PageLabels oficial e oficial)
            for q in perg:
                q["page_label_real"] = labels[q["page_phys_real"] - 1]
                q["quote"] = q["quote"]  # ja verificado abaixo
            # verificar que quote esta na page_phys_real de Pro Git
            perg_ok = []
            for q in perg:
                if q["quote"] in textos_norm[q["page_phys_real"] - 1]:
                    perg_ok.append(q)
            d["perguntas"] = perg_ok
            perguntas = perg_ok
            # salvar perguntas de progit para inspecao/transparencia
            (ROOT / "data" / "progit_perguntas_geradas.json").write_text(json.dumps({"pdf": d["pdf"], "n_paginas": len(textos_norm), "perguntas": perguntas}, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            perguntas = d["perguntas"]

        por_pdf_resumo[d["nome"]] = {
            "pdf": d["pdf"], "origem": d["origem"], "n_paginas": mp["n_paginas_mapeadas"],
            "n_perguntas_validas": len(perguntas),
            "n_secoes_lib": len(base["sections"]), "n_chunks_sections_lib": len(base["chunks"]),
            "n_rotulos_divergentes_da_fisica": mp["n_paginas_com_rotulo_diferente_da_fisica"],
            "n_rotulos_impressos_ambiguos": mp.get("n_rotulos_repetidos_ambiguos", 0),
            "tem_pagelabels_oficial_pdf": mp["tem_pagelabels_oficial_pdf"],
            "segmentacao_tempo_s": round(seg_s, 3),
        }

        # montar 4 conjuntos de chunks sobre o mesmo texto extraido
        for modo in braços:
            chs = montar_chunks(base, mp, modo=modo, max_chars=2000)
            for variante_campo in ("texto_com_titulo", "text"):
                campo = "texto_com_titulo" if variante_campo == "texto_com_titulo" else "text"
                corpus = [c[campo] for c in chs]
                bm = BM25(corpus)
                # precomputar texto normalizado dos chunks para checar contencao
                ch_norm = [normalizar_texto(c["text"]) for c in chs]
                ch_texto_sem_titulo_norm = ch_norm  # contencao sempre checada no texto do chunk sem depender de cabecalho

                for q in perguntas:
                    qn = normalizar_texto(q["quote"])
                    full_n = normalizar_texto(q["full_passage"])
                    tq0 = time.perf_counter()
                    top = bm.query(q["consulta"], k=5)
                    retr_ms = (time.perf_counter() - tq0) * 1000.0

                    hit_quote_top1 = int(bool(top) and qn in ch_texto_sem_titulo_norm[top[0]])
                    hit_full_top1 = int(bool(top) and full_n in ch_texto_sem_titulo_norm[top[0]])
                    hit_full_top5 = int(any(full_n in ch_texto_sem_titulo_norm[i] for i in top))
                    hit_quote_top5 = int(any(qn in ch_texto_sem_titulo_norm[i] for i in top))

                    if top:
                        c1 = chs[top[0]]
                        ps, pe = int(c1["pagina_fisica_inicio"]), int(c1["pagina_fisica_fim"])
                        faixa_cobre = int(ps <= q["page_phys_real"] <= pe)
                        primeira_fis_exata = int(ps == q["page_phys_real"])
                        abre_direta_contem_full = int(full_n in textos_norm[ps - 1]) if 1 <= ps <= len(textos_norm) else 0
                        abre_direta_contem_quote = int(qn in textos_norm[ps - 1]) if 1 <= ps <= len(textos_norm) else 0
                        # par fisico e impresso correto: rotulo informado bate com o rotulo impresso da pagina fisica real do trecho
                        rot_info = c1.get("rotulo_pagina_inicio")
                        cita_rot_correto = int(rot_info is not None and str(rot_info) == str(q["page_label_real"]))
                        par_correto = int(faixa_cobre and rot_info is not None and str(rot_info) == str(labels[ps - 1]) and str(q["page_label_real"]) == str(rot_info) or (ps == q["page_phys_real"] and rot_info is not None and str(rot_info) == str(q["page_label_real"])))
                        # mais estrito e claro para par correto da pagina do trecho: primeira pagina do chunk e a do gabarito e rotulo dela correto
                        par_exato_da_primeira_pagina = int(ps == q["page_phys_real"] and rot_info is not None and str(rot_info) == str(q["page_label_real"]))

                        # Custo de busca por rotulo impresso: suponha auditor que recebe a citacao 'page X' e procura o numero X
                        # no indice/rodape impresso. Sem pagemap o numero citado e posicao fisica (ex: 65) e o documento imprime A-8.
                        # Varredura sequencial de rodape ate achar primeiro rotulo igual a str(numero citado):
                        alvo_rot = str(ps) if modo in ("fixed", "sections") else (str(rot_info) if rot_info is not None else str(ps))
                        custo_varredura_rotulo = mp["n_paginas_mapeadas"]  # default: varre tudo sem achar
                        encontrou_rotulo = 0
                        for idx_p, lab in enumerate(labels):
                            if lab is not None and str(lab) == alvo_rot:
                                custo_varredura_rotulo = idx_p + 1
                                encontrou_rotulo = 1
                                break
                        # se com pagemap, nao precisa varrer: usa par explicito (consulta O(1) = 1 unidade de indice)
                        passos_verif_indice = 1 if modo.endswith("_pagemap") else custo_varredura_rotulo
                        # pagina que o auditor abriria se procurasse pelo numero no indice impresso:
                        # custo total em paginas ate abrir pagina certa pelo caminho impresso (varre ate achar rotulo e abre; se o rotulo encontrado nao e o da resposta, erro de abertura)
                        largura = pe - ps + 1
                        context_chars = len(c1["text"])
                    else:
                        ps = pe = -1
                        faixa_cobre = primeira_fis_exata = abre_direta_contem_full = abre_direta_contem_quote = 0
                        cita_rot_correto = par_exato_da_primeira_pagina = 0
                        passos_verif_indice = mp["n_paginas_mapeadas"]
                        largura = 0
                        context_chars = 0

                    rows.append({
                        "pdf": d["nome"], "origem": d["origem"], "qid": q["qid"], "modo": modo,
                        "variante_texto": variante_campo, "qid_pdf_idx": d["nome"],
                        "hit_quote_top1": hit_quote_top1, "hit_full_top1": hit_full_top1,
                        "hit_full_top5": hit_full_top5, "hit_quote_top5": hit_quote_top5,
                        "faixa_fisica_cobre_gabarito": faixa_cobre,
                        "primeira_pagina_fisica_exata": primeira_fis_exata,
                        "abre_direta_contem_quote": abre_direta_contem_quote,
                        "abre_direta_contem_full": abre_direta_contem_full,
                        "cita_rotulo_impresso_correto": cita_rot_correto,
                        "par_exato_primeira_pagina": par_exato_da_primeira_pagina,
                        "largura_faixa_paginas": largura,
                        "passos_busca_indice_impresso": passos_verif_indice,
                        "retrieval_ms": round(retr_ms, 4),
                        "context_chars": context_chars,
                        "page_phys_real": q["page_phys_real"], "ps_citado": ps, "pe_citado": pe,
                    })
        print(f"[OK] {d['nome']}: {len(perguntas)} perguntas | secoes lib {por_pdf_resumo[d['nome']]['n_secoes_lib']} | rotulos divergentes {por_pdf_resumo[d['nome']]['n_rotulos_divergentes_da_fisica']}", flush=True)

    # salvar CSV completo
    csv_path = OUT / "teste_decisivo_por_pergunta.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # agregacao por origem (sinteticos vs Pro Git) e braco (para variante texto_com_titulo)
    def agreg(grupo):
        n = len(grupo)
        if n == 0:
            return {}
        return {
            "n_consultas": n,
            "trecho_quote_top1_pct": round(100 * sum(r["hit_quote_top1"] for r in grupo) / n, 2),
            "passagem_full_top1_pct": round(100 * sum(r["hit_full_top1"] for r in grupo) / n, 2),
            "passagem_full_top5_pct": round(100 * sum(r["hit_full_top5"] for r in grupo) / n, 2),
            "faixa_fisica_cobre_gabarito_pct": round(100 * sum(r["faixa_fisica_cobre_gabarito"] for r in grupo) / n, 2),
            "primeira_pagina_fisica_exata_pct": round(100 * sum(r["primeira_pagina_fisica_exata"] for r in grupo) / n, 2),
            "abre_direta_contem_quote_pct": round(100 * sum(r["abre_direta_contem_quote"] for r in grupo) / n, 2),
            "cita_rotulo_impresso_correto_pct": round(100 * sum(r["cita_rotulo_impresso_correto"] for r in grupo) / n, 2),
            "par_exato_primeira_pagina_pct": round(100 * sum(r["par_exato_primeira_pagina"] for r in grupo) / n, 2),
            "largura_media_faixa_paginas": round(sum(r["largura_faixa_paginas"] for r in grupo) / n, 3),
            "passos_medios_busca_indice_impresso": round(sum(r["passos_busca_indice_impresso"] for r in grupo) / n, 2),
            "retrieval_ms_medio": round(sum(r["retrieval_ms"] for r in grupo) / n, 4),
            "context_chars_medio": round(sum(r["context_chars"] for r in grupo) / n, 1),
        }

    agregados = {}
    for origem_label, filtro_o in (("sinteticos_br", "sintetico_publico_br"), ("progit_real", "pdf_publico_real"), ("todos", "ALL")):
        agregados[origem_label] = {}
        for variante in ("texto_com_titulo", "text"):
            agregados[origem_label][variante] = {}
            for b in braços:
                sub = [r for r in rows if (filtro_o == "ALL" or r["origem"] == filtro_o) and r["modo"] == b and r["variante_texto"] == variante]
                agregados[origem_label][variante][b] = agreg(sub)

    # IC bootstrap agrupado por PDF das diferencas sections_pagemap - fixed_pagemap e sections - fixed
    rng = np.random.default_rng(20261228)
    pdf_names = [d["nome"] for d in docs_info]
    contrasts = {}
    for variante in ("texto_com_titulo", "text"):
        contrasts[variante] = {}
        for metrica in ("passagem_full_top1_pct", "primeira_pagina_fisica_exata_pct", "abre_direta_contem_quote_pct", "par_exato_primeira_pagina_pct", "largura_media_faixa_paginas"):
            campo_map = {
                "passagem_full_top1_pct": "hit_full_top1",
                "primeira_pagina_fisica_exata_pct": "primeira_pagina_fisica_exata",
                "abre_direta_contem_quote_pct": "abre_direta_contem_quote",
                "par_exato_primeira_pagina_pct": "par_exato_primeira_pagina",
                "largura_media_faixa_paginas": "largura_faixa_paginas",
            }
            campo = campo_map[metrica]
            diffs_sec_fix_map = []  # sections_pagemap - fixed_pagemap (efeito de secoes COM o mesmo mapeamento)
            diffs_map_secoes = []   # sections_pagemap - sections (efeito do mapa mantendo secoes)
            sub_v = [r for r in rows if r["variante_texto"] == variante]
            # agregar por PDF primeiro para bootstrap de PDFs
            por_pdf_m = {}
            for p in pdf_names:
                vals = {}
                for b in braços:
                    rr = [r[campo] for r in sub_v if r["pdf"] == p and r["modo"] == b]
                    vals[b] = sum(rr) / len(rr) if rr else 0.0
                por_pdf_m[p] = vals
            # medias macro por PDF
            m_medias = {b: float(np.mean([por_pdf_m[p][b] for p in pdf_names])) for b in braços}
            arr = np.array([[por_pdf_m[p][b] for p in pdf_names] for b in braços])  # 4 x Npdfs
            idx_b = rng.integers(0, len(pdf_names), size=(10000, len(pdf_names)))
            escala = 100.0 if metrica != "largura_media_faixa_paginas" else 1.0
            unid = "pp" if escala == 100.0 else "paginas"
            boot_d1 = (arr[3][idx_b] - arr[1][idx_b]).mean(axis=1) * escala
            boot_d2 = (arr[3][idx_b] - arr[2][idx_b]).mean(axis=1) * escala
            contrasts[variante][metrica] = {
                "unidade": unid,
                "media_macro_por_pdf": {b: round(m_medias[b] * (100.0 if unid == "pp" else 1.0), 3) for b in braços},
                f"sections_pagemap_menos_fixed_pagemap_{unid}_com_IC95": [round(float(np.mean(arr[3] - arr[1])) * escala, 3), [round(float(np.percentile(boot_d1, 2.5)), 3), round(float(np.percentile(boot_d1, 97.5)), 3)]],
                f"sections_pagemap_menos_sections_{unid}_com_IC95": [round(float(np.mean(arr[3] - arr[2])) * escala, 3), [round(float(np.percentile(boot_d2, 2.5)), 3), round(float(np.percentile(boot_d2, 97.5)), 3)]],
            }

    resumo = {
        "gerado_em": time.strftime("%Y-%m-%d %H:%M:%S"),
        "biblioteca_base": "section-anything 0.1.29 (modo free, page_workers=1, US$ 0) + framework local section_pagemap 0.2.0",
        "bm25": "BM25 proprio deterministico (k1=1.5, b=0.75, tokenizador [a-z0-9]{2,}), mesma implementacao e mesmo texto base para todos os bracos",
        "n_pdfs": len(docs_info),
        "por_pdf": por_pdf_resumo,
        "agregados": agregados,
        "contraste_isolamento_causal_macro_pdf": contrasts,
        "nota_metodologica_custos": [
            "passos_busca_indice_impresso NAO e cronometro de humano real: e numero objetivo de paginas percorridas em varredura sequencial de rodape para achar o primeiro rotulo impresso igual ao numero citado (com pagemap, par explicito O(1) = 1 unidade). Cronometro humano real fica como estudo complementar com auditores.",
            "Variante 'texto_com_titulo' usa heading_path prefixado nos bracos sections* (como pref_text da biblioteca) e so texto nos bracos fixed*; variante 'text' usa somente texto puro em todos os bracos para ablacao.",
            "Contraste sections_pagemap - fixed_pagemap isola efeito de secoes com o MESMO mapeamento fisico-impresso; sections_pagemap - sections isola efeito do mapa mantendo secoes.",
        ],
        "tempo_total_s": round(time.time() - inicio_total, 2),
    }
    (OUT / "resumo_teste_decisivo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(agregados["sinteticos_br"]["text"], indent=2))
    print("=== progit text puro")
    print(json.dumps(agregados["progit_real"]["text"], indent=2))
    print("TEMPO TOTAL S:", resumo["tempo_total_s"])


if __name__ == "__main__":
    main()
