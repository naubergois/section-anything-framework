"""Gera 4 PDFs sinteticos longos em portugues com numeracao impressa divergente da posicao fisica.

Versao 3 (fluxo continuo realista com reportlab.platypus):
- Texto flui continuamente por multiplas paginas, com secoes de tamanhos variados (titulos em alturas diferentes),
  evitando o layout artificial de '1 secao curta por pagina' que ativa falso positivo de removedor de running heads.
- Capa sem numero; pre-texto com romanos; corpo reiniciando em arabe 1; Anexo I com A-1..; Anexo II reiniciando em 1..
  (ambiguidade proposital para exigir o par pagina fisica + rotulo impresso).
- O gabarito de cada pergunta (page_phys_real e page_label_real) e obtido DEPOIS de renderizar o PDF: localizamos a
  unica pagina fisica cujo texto extraido contem a frase-gabarito e lemos o rotulo impresso que nosso callback onPage
  imprimiu naquela posicao fisica. Depois confirmamos que nenhuma outra pagina tem o mesmo quote.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, PageBreak, NextPageTemplate
from pypdf import PdfReader

ROMANOS_MAP = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]


def romano(n: int) -> str:
    out = []
    for val, s in ROMANOS_MAP:
        while n >= val:
            out.append(s)
            n -= val
    return "".join(out)


def norm(s: str) -> str:
    return " ".join(s.split())


TEMAS = [
    ("medicamentos", "medicamentos basicos e insumos laboratoriais para unidades de saude"),
    ("obras", "reforma de unidades basicas de saude com acessibilidade universal"),
    ("transporte", "transporte sanitario de urgencia em carater continuado"),
    ("alimentacao", "generos alimenticios da agricultura familiar para merenda escolar"),
    ("energia", "sistemas fotovoltaicos e eficiencia energetica em predios publicos"),
    ("informatica", "licencas de software, virtualizacao e redes para data center"),
    ("capacitacao", "formacao de servidores em gestao publica e controle interno"),
    ("manutencao", "manutencao de sistemas prediais hidraulicos e eletricos"),
    ("mobiliario", "mobiliario ergonomico e arquivamento para auditorias"),
    ("consultoria", "reestruturacao de fluxos de pagamento e empenho"),
]

CLAUSULAS = [
    "A apresentacao de proposta encontra-se condicionada ao atendimento integral das exigencias de habilitacao juridica previstas neste instrumento, sob pena de desclassificacao sumaria nos termos do edital.",
    "O prazo de validade das propostas nao podera ser inferior ao periodo minimo necessario para a conclusao das fases de julgamento, recurso administrativo e homologacao da licitacao.",
    "Sera admitida substituicao de amostra somente quando comprovada falha de fabricacao devidamente atestada pelo orgao fiscalizador competente, mediante laudo tecnico especifico.",
    "As garantias contratuais deverao ser prestadas em especie aceita pela administracao, observados os limites, percentuais e prazos de validade previstos na legislacao vigente.",
    "A inadimplencia parcial nao autoriza a rescisao automatica do contrato sem previa notificacao formal escrita e oportunidade real de defesa do contratado em prazo legal.",
    "O recebimento definitivo dos servicos ocorrera mediante termo circunstanciado assinado por comissao tecnica designada pela autoridade competente apos verificacao em campo.",
    "Eventuais reajustes de precos serao processados exclusivamente mediante repactuacao prevista em ata de registro de precos valida e publicada oficialmente.",
    "Os materiais empregados devem possuir certificado de conformidade tecnica emitido por entidade credenciada junto ao orgao metrologico nacional, sem aceitacao de declaracoes informais.",
    "A remuneracao sera paga em parcelas mensais correspondentes aos servicos efetivamente executados e aferidos por fiscal de contrato designado por portaria.",
    "Fica vedada a subcontratacao da totalidade dos servicos principais objeto da presente contratacao sob pena de aplicacao das sancoes administrativas cabiveis.",
    "As multas por atraso serao calculadas sobre o valor da parcela em atraso e lancadas em conta vinculada somente apos o transito em julgado do processo sancionador.",
    "Os registros de quantidades executadas integrarao as medicoes periodicas encaminhadas ao setor de contabilidade para processamento conforme calendario de pagamento.",
    "O executor do servico devera adotar todas as medidas de seguranca ocupacional exigidas pelas normas regulamentadoras aplicaveis ao ambiente de trabalho e a disposicao dos equipamentos.",
    "A documentacao fiscal comprobatória deve conter discriminacao clara das verbas tributarias incidentes sobre cada item fornecido, permitindo auditoria independente dos encargos.",
    "O cronograma fisico-financeiro sera revisto a cada trimestre para refletir o avanco real da execucao e eventuais aditivos de valor ou de prazo regularmente aprovados.",
    "Qualquer alteracao de escopo dependera de termo aditivo formal previamente autorizado e publicado no veiculo oficial de divulgacao, vedada modificacao verbal por simples acordo.",
    "A fiscalizacao podera exigir relatorios complementares sempre que verificar desconformidade entre o executado e o plano de trabalho aprovado na ocasiao da outorga.",
    "Os equipamentos cedidos permanecerao sob responsabilidade tecnica da contratada durante todo o periodo de vigencia da manutencao preventiva e corretiva.",
    "A participacao de empresas consorciadas exige apresentacao de termo de compromisso consorcial com indicacao formal do lider de representacao perante a administracao.",
    "O fornecedor devera manter estoque minimo operacional para atendimento emergencial das unidades demandantes sem cobranca de taxa adicional de pronta entrega.",
    "As especificacoes tecnicas descritas no termo de referencia possuem carater minimo e nao admitem equiparacao generica sem prova documental de desempenho equivalente.",
    "A apreciacao de pedidos de esclarecimentos sobre este documento ficara sob responsabilidade da comissao designada conforme calendario previamente divulgado no portal.",
    "O envio de declaracao de disponibilidade de mao de obra local constitui requisito complementar de elegibilidade para participacao no presente procedimento.",
    "A higienizacao e acondicionamento das embalagens deverao seguir padrao sanitario estabelecido pela autoridade de vigilancia em saude municipal competente.",
    "As amostras coletadas para ensaio laboratorial seguirao cadeia de custodia documentada, com identificacao unica de lote, data e horario de retirada e responsavel pelo transporte.",
    "Os veiculos destinados ao transporte de materiais sensiveis devem comprovar manutencao preventiva anual e equipamento de controle termico calibrado por laboratorio acreditado.",
]


class DocComRotulos(BaseDocTemplate):
    """Doc que controla qual rotulo imprimir no rodape conforme a secao logica corrente (corpo/arabe, romano, A- etc.)."""

    def __init__(self, filename, modo_rotulo_inicial, **kw):
        super().__init__(filename, pagesize=A4, **kw)
        self.rotulo_corrente = 1
        self.modo_corrente = modo_rotulo_inicial  # 'none' | 'roman' | 'arabic' | 'A' | 'arabic_reinicio'
        self.mapa_fisico_rotulo_impresso = {}

    def handle_pageEnd(self):
        super().handle_pageEnd()

    def afterPage(self):
        pass


def make_on_page(docref):
    def on_page(canv, doc):
        phys = doc.page
        # modo_vem de attributo atualizado por marcadores de fluxo (antes do page end)
        modo = docref.modo_corrente
        if not hasattr(docref, "_rot"):
            docref._rot = {}
        # usar estado de contagem especifico por serie para garantir inicio exato em 1 e i
        if not hasattr(docref, "counters"):
            docref.counters = {"roman": 0, "arabic": 0, "A": 0, "arabic_reinicio": 0}
        if modo == "none":
            rot = None
        else:
            docref.counters[modo] += 1
            n = docref.counters[modo]
            if modo == "roman":
                rot = romano(n)
            elif modo == "A":
                rot = f"A-{n}"
            else:
                rot = str(n)
        docref.mapa_fisico_rotulo_impresso[phys] = rot
        canv.saveState()
        canv.setFont("Helvetica", 7.5)
        canv.drawString(20 * mm, A4[1] - 12 * mm, "Documento publico de referencia — controle administrativo")
        if rot is not None:
            canv.setFont("Helvetica", 9)
            canv.drawCentredString(A4[0] / 2, 12 * mm, rot)
        canv.restoreState()
    return on_page


class MudarModoRotulo:
    """Flowable nulo que troca o modo de numeracao do documento antes da proxima pagina quebrar."""

    def __init__(self, doc, novo_modo):
        self.doc = doc
        self.novo_modo = novo_modo
        self.width = 0
        self.height = 0

    def wrap(self, availWidth, availHeight):
        return (0, 0)

    def draw(self):
        # so seria chamado na pagina atual — nao usar para trocar sem PageBreak
        pass


def gerar_pdf_tipo(tipo: str, out_dir: Path, n_secoes: int = 34, seed: int = 1) -> dict:
    rng = random.Random(seed + len(tipo) * 31)
    pdf_path = out_dir / f"{tipo}.pdf"
    doc_holder = {}
    mapa_rot = {}

    # styles
    st_title = ParagraphStyle("T0", fontName="Helvetica-Bold", fontSize=16, leading=20, spaceAfter=10)
    st_h1 = ParagraphStyle("H1", fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=14, spaceAfter=8, keepWithNext=True)
    st_h2 = ParagraphStyle("H2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=10, spaceAfter=5, keepWithNext=True)
    st_body = ParagraphStyle("B", fontName="Helvetica", fontSize=10, leading=13.5, spaceAfter=7)

    doc = BaseDocTemplate(str(pdf_path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=22 * mm, bottomMargin=20 * mm)
    doc.mapa_fisico_rotulo_impresso = {}
    doc.counters = {"roman": 0, "arabic": 0, "A": 0, "arabic_reinicio": 0}
    templates = []
    for tid in ("capa", "roman", "arabic", "A", "arabic_reinicio"):
        def make_t(t_id):
            def on_page(canv, d):
                phys = d.page
                modo = "none" if t_id == "capa" else t_id
                if modo == "none":
                    rot = None
                else:
                    d.counters[modo] += 1
                    n = d.counters[modo]
                    rot = romano(n) if modo == "roman" else (f"A-{n}" if modo == "A" else str(n))
                d.mapa_fisico_rotulo_impresso[phys] = rot
                canv.saveState()
                canv.setFont("Helvetica", 7.5)
                canv.drawString(20 * mm, A4[1] - 12 * mm, "Documento publico de referencia — controle administrativo")
                if rot is not None:
                    canv.setFont("Helvetica", 9)
                    canv.drawCentredString(A4[0] / 2, 12 * mm, rot)
                canv.restoreState()
            return on_page
        templates.append(PageTemplate(id=tid, frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id=f"f_{tid}")], onPage=make_t(tid)))
    doc.addPageTemplates(templates)
    story = []

    # 1. Capa (modo none)
    story += [NextPageTemplate("roman" if tipo in ("edital", "auditoria", "contrato") else "capa"), Spacer(1, 40 * mm), Paragraph(f"DOCUMENTO {tipo.upper()}", st_title), Paragraph("Edicao de teste controlado para avaliacao de segmentacao e rastreabilidade de pagina.", st_body), PageBreak()]

    # 2. Pre-texto (roman ou none)
    # ja trocado por NextPageTemplate no fim da capa
    for k in range(1, 4):
        story.append(Paragraph(f"Sumario e notas preliminares — parte {k}", st_h1))
        for _ in range(4 + k):
            story.append(Paragraph(rng.choice(CLAUSULAS), st_body))
    story.append(NextPageTemplate("arabic"))
    story.append(PageBreak())

    # 3. Corpo arabe reiniciando em 1
    # lista de fatos (nao colocamos o indice exato da pagina; descobriremos depois da renderizacao)
    fatos = []  # dicts com pergunta, consulta, quote, full_passage
    for s in range(1, n_secoes + 1):
        slug, desc = TEMAS[(s - 1) % len(TEMAS)]
        proc = f"{2026}/{s*17 + 3}"
        lote_n = (s % 11) + 1
        story.append(Paragraph(f"{s} Disposicoes gerais sobre {desc}", st_h1))
        for _ in range(rng.randint(1, 2)):
            story.append(Paragraph(rng.choice(CLAUSULAS), st_body))

        dias_prazo = 15 + (s * 13) % 55
        fato_a = f"O prazo maximo de entrega correspondente ao Lote {lote_n} do Processo {proc} foi fixado em {dias_prazo} dias corridos, contados a partir da publicacao da ordem de servico."
        story.append(Paragraph(fato_a, st_body))
        for _ in range(rng.randint(2, 3)):
            story.append(Paragraph(rng.choice(CLAUSULAS), st_body))

        story.append(Paragraph(f"{s}.1 Fiscalizacao, medicao e criterios de pagamento do contrato {s}", st_h2))
        pct_tec = round(2.0 + ((s * 7) % 35) * 0.5, 1)
        fato_b = f"Para a execucao do lote {lote_n} vinculado ao Processo {proc}, a aliquota tecnica de fiscalizacao especial foi estabelecida em {pct_tec:.1f} por cento do valor liquidado."
        story.append(Paragraph(fato_b, st_body))
        for _ in range(rng.randint(2, 4)):
            story.append(Paragraph(rng.choice(CLAUSULAS), st_body))

        fatos.append({
            "qid": f"{tipo}-Q{s:02d}-a",
            "pergunta": f"Qual e o prazo maximo de entrega em dias corridos fixado para o Lote {lote_n} do Processo {proc}?",
            "consulta": f"Qual e o prazo maximo de entrega em dias corridos fixado para o Lote {lote_n} do Processo {proc}?",
            "quote": f"Lote {lote_n} do Processo {proc} foi fixado em {dias_prazo} dias corridos",
            "full_passage": fato_a,
        })
        fatos.append({
            "qid": f"{tipo}-Q{s:02d}-b",
            "pergunta": f"Qual foi a aliquota tecnica de fiscalizacao especial estabelecida para o lote {lote_n} do Processo {proc}?",
            "consulta": f"Qual foi a aliquota tecnica de fiscalizacao especial estabelecida para o lote {lote_n} do Processo {proc}?",
            "quote": f"lote {lote_n} vinculado ao Processo {proc}, a aliquota tecnica de fiscalizacao especial foi estabelecida em {pct_tec:.1f} por cento",
            "full_passage": fato_b,
        })

    story.append(NextPageTemplate("A"))
    story.append(PageBreak())
    for k in range(1, 21):
        story.append(Paragraph(f"ANEXO I — Demonstrativo orcamentario complementar {k}" if k == 1 else f"I.{k} Quadro detalhado do Anexo I ({k})", st_h1 if k == 1 else st_h2))
        sala = f"I-{k*3 + 5}"
        cap_val = round(120.5 + k * 6.75, 2)
        fato_an = f"A reserva orcamentaria destinada a cobertura do item da sala {sala} no Anexo I foi aprovada no montante de R$ {cap_val:.2f} por unidade de servico."
        story.append(Paragraph(rng.choice(CLAUSULAS), st_body))
        story.append(Paragraph(fato_an, st_body))
        for _ in range(rng.randint(3, 5)):
            story.append(Paragraph(rng.choice(CLAUSULAS), st_body))
        fatos.append({
            "qid": f"{tipo}-ANXI-{k:02d}",
            "pergunta": f"Qual o montante aprovado por unidade para a reserva da sala {sala} no Anexo I?",
            "consulta": f"Qual o montante aprovado por unidade para a reserva da sala {sala} no Anexo I?",
            "quote": f"sala {sala} no Anexo I foi aprovada no montante de R$ {cap_val:.2f}",
            "full_passage": fato_an,
        })

    story.append(NextPageTemplate("arabic_reinicio"))
    story.append(PageBreak())
    for k in range(1, 21):
        story.append(Paragraph(f"ANEXO II — Quadros gerais de indicadores {k}" if k == 1 else f"II.{k} Registro auxiliar de indicadores do Anexo II ({k})", st_h1 if k == 1 else st_h2))
        sala = f"II-{k*4 + 2}"
        cap_val = round(210.25 + k * 9.4, 2)
        fato_an = f"A reserva orcamentaria destinada a cobertura do item da sala {sala} no Anexo II foi aprovada no montante de R$ {cap_val:.2f} por unidade de servico."
        story.append(Paragraph(rng.choice(CLAUSULAS), st_body))
        story.append(Paragraph(fato_an, st_body))
        for _ in range(rng.randint(3, 5)):
            story.append(Paragraph(rng.choice(CLAUSULAS), st_body))
        fatos.append({
            "qid": f"{tipo}-ANXII-{k:02d}",
            "pergunta": f"Qual o montante aprovado por unidade para a reserva da sala {sala} no Anexo II?",
            "consulta": f"Qual o montante aprovado por unidade para a reserva da sala {sala} no Anexo II?",
            "quote": f"sala {sala} no Anexo II foi aprovada no montante de R$ {cap_val:.2f}",
            "full_passage": fato_an,
        })

    doc.build(story)
    mapa_fis_rot = doc.mapa_fisico_rotulo_impresso

    # descobrir posicao real da frase-gabarito no PDF compilado
    reader = PdfReader(str(pdf_path))
    textos_pag = [norm(p.extract_text() or "") for p in reader.pages]
    perguntas_validas = []
    for q in fatos:
        qn = norm(q["quote"])
        fn = norm(q["full_passage"])
        paginas_quote = [i + 1 for i, t in enumerate(textos_pag) if qn in t]
        paginas_full = [i + 1 for i, t in enumerate(textos_pag) if fn in t]
        if len(paginas_quote) == 1 and len(paginas_full) == 1 and paginas_quote == paginas_full:
            phys = paginas_full[0]
            q2 = dict(q)
            q2["page_phys_real"] = phys
            q2["page_label_real"] = mapa_fis_rot[phys]
            perguntas_validas.append(q2)
    # exigir pelo menos 45 perguntas validas (se texto curto, ajustar n_secoes nao e necessario — normalmente ~70)

    meta = {
        "tipo": tipo, "pdf": str(pdf_path), "n_paginas": len(reader.pages),
        "preset": tipo, "perguntas": perguntas_validas,
        "rotulo_por_pagina_fisica_gerador": {str(k): v for k, v in sorted(mapa_fis_rot.items())},
    }
    (out_dir / f"{tipo}_perguntas.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "data" / "sinteticos"
    out.mkdir(parents=True, exist_ok=True)
    resumo = {}
    for i, t in enumerate(("edital", "auditoria", "contrato", "diario_oficial")):
        m = gerar_pdf_tipo(t, out, n_secoes=105, seed=100 + i)
        resumo[t] = {"n_paginas": m["n_paginas"], "n_perguntas": len(m["perguntas"]), "pdf": m["pdf"]}
        print(t, resumo[t])
    (out / "indice_sinteticos.json").write_text(json.dumps(resumo, indent=2, ensure_ascii=False))
