# Section Anything + PageMap (`section_pagemap`)

Framework em Python para dividir **PDFs longos em trechos por seção** e entregar, para cada trecho, **o par `(página física no arquivo, rótulo impresso no rodapé)`**, além de um **verificador programático** que abre o PDF original e confere se a citação está correta.

Público-alvo: documentos públicos brasileiros (editais, relatórios de auditoria, contratos e publicações de Diário Oficial), que frequentemente têm capa sem número, pré-texto em algarismos romanos, corpo reiniciando em 1 e anexos com numeração própria (`A-1`, `B-1` ou até reinício de 1 a 10 — o que torna o número impresso ambíguo sem a posição física).

## 1. Relação com a biblioteca `section-anything`

Este pacote é uma extensão e não substitui nem altera o código da biblioteca oficial:

- **Biblioteca base:** `section-anything==0.1.29` (instalada localmente em `vendor/`, executada em subprocesso isolado), do tutorial *"Chunk Long PDFs by Section with Page Numbers You Can Check"* (Medium: https://medium.com/@abhyankarharshal22/chunk-long-pdfs-by-section-with-page-numbers-you-can-check-402fee3b453a).
- **Limitação medida da base:** o campo de página da biblioteca (`text_page_start` / `text_page_end`) informa **posição física no arquivo**, não o número impresso na página. Em *Pro Git* (501 páginas, usado pelo autor no tutorial), a página física 300 tem rótulo impresso **294**, e **501 de 501** páginas têm rótulo diferente da posição física. Nos documentos brasileiros de teste, 72–74 de cada 74–75 páginas divergem.
- **O que acrescentamos:**
  1. **Mapa físico ↔ impresso (`pagemap.py`):** lê `/PageLabels` oficial do PDF quando presente; caso contrário lê o rodapé via `pypdf` (romanos e arábicos) e interpola de forma conservadora; marca rótulos repetidos ambíguos.
  2. **Segmentação por seções + par de páginas (`segment.py`):** usa `tree.chunks()` da biblioteca oficial ou um segmentador próprio por regex (`--backend builtin`, sem depender da biblioteca externa) e anexa `par_pagina_fisica_e_impressa` e `citacao_conferivel`.
  3. **Presets brasileiros (`presets.py`):** `edital`, `auditoria`, `contrato`, `diario_oficial`.
  4. **Verificador contra o PDF (`verify.py`):** confere se o trecho (ou início e fim do chunk) realmente está na faixa de páginas físicas citada e se o rótulo impresso citado bate com aquela página física (avisando sobre rótulo repetido em anexos).

## 2. Instalação

Requisitos: Python 3.10+ (`pypdf`, `reportlab`).

Sem biblioteca externa (backend `builtin`, usa apenas `pypdf`):

```bash
python3 -m pip install pypdf reportlab
export PYTHONPATH=src
```

Com a biblioteca oficial `section-anything` 0.1.29 em pasta isolada `vendor/` (recomendado para reproduzir os testes):

```bash
python3 -m pip install --target vendor section-anything==0.1.29
export PYTHONPATH=src
```

> Para documentos de mais de 500 páginas, passe `--max-pages 501` (ou maior): o padrão da biblioteca é 500 páginas (*Pro Git* só é lido inteiro com `max_pages=501`).

## 3. Uso pela CLI

O comando é `python3 -m section_pagemap.cli` (ou o entry point `section-anything-fw` se instalado com `pip install .`).

### 3.1 Dividir um PDF (`segment`)

Padrão recomendado (`sections_pagemap`, backend `auto` → `section_anything` com fallback para `builtin`):

```bash
PYTHONPATH=src python3 -m section_pagemap.cli segment data/sinteticos/edital.pdf \
  --preset edital --backend auto --modo sections_pagemap \
  --vendor vendor --out results/meu_edital.jsonl
```

Verificar todos os trechos gerados contra o PDF real (código de saída `0` = tudo confere; `2` = alguma citação falhou):

```bash
# Verificar uma citacao pontual (pagina fisica 300, rotulo impresso 294)
PYTHONPATH=src python3 -m section_pagemap.cli verify data/meu.pdf \
  --json-citacao '{"pagina_fisica": 300, "rotulo_citado": "294"}'
echo $?   # 0 se confere; 2 se nao confere
```

Para verificar em lote um arquivo `.jsonl` gerado pelo `segment` basta chamar `VerificadorPDF` na API Python (exemplo na seção 6) — foi assim que os **254/254 trechos (100%)** de `results/exemplo_edital_sections_pagemap.jsonl` foram aprovados no PDF real.

### 3.2 Extrair só o mapa de páginas (`pagemap`)

```bash
PYTHONPATH=src python3 -m section_pagemap.cli pagemap data/sinteticos/edital.pdf \
  --out results/meu_pagemap.json --max-pages 500
```

### 3.3 Modos de segmentação

| `--modo` | Segmentação | Entrega rótulo impresso? | Quando usar |
|---|---|---|---|
| `sections_pagemap` (**padrão**) | Por seções | Sim (par física + impresso) | Produção de citações conferíveis por humanos |
| `sections` | Por seções | Não (só física) | Consumo por máquina que já sabe posições físicas |
| `fixed_pagemap` | Janelas fixas (`--max-chars`) | Sim | Comparar com corte fixo mantendo o mapa |
| `fixed` | Janelas fixas | Não | Baseline clássico do artigo |

### 3.4 Presets disponíveis (`--preset`)

- `edital` (`max_chars=1800`): DO OBJETO, DA LICITAÇÃO, DO HABILITA..., 1. DO OBJETO etc.
- `auditoria` (`max_chars=1800`): SUMÁRIO EXECUTIVO, ACHADO DE AUDITORIA, CONCLUSÃO, RECOMENDAÇÕES etc.
- `contrato` (`max_chars=1600`): CLÁUSULA PRIMEIRA..., Art. 1º etc.
- `diario_oficial` (`max_chars=1500`): PORTARIA Nº..., RESOLUÇÃO..., DECRETO..., Art. ... etc.

Todos também reconhecem `1.`, `1.1.`, `CAPÍTULO`, `SEÇÃO`, `ANEXO`, `APÊNDICE`. Use `--max-chars` para sobrescrever o tamanho máximo do preset.

## 4. Campos entregues em cada trecho (JSONL)

Exemplo real de `results/exemplo_edital_sections_pagemap.jsonl` (capa, sem número impresso):

```json
{
  "chunk_index": 0,
  "modo": "sections_pagemap",
  "backend": "section-anything",
  "heading_path": ["DOCUMENTO EDITAL"],
  "secao": "DOCUMENTO EDITAL",
  "text": "...",
  "texto_com_titulo": "DOCUMENTO EDITAL\n\n...",
  "pagina_fisica_inicio": 1,
  "pagina_fisica_fim": 1,
  "secao_pagina_fisica_inicio": 1,
  "secao_pagina_fisica_fim": 2,
  "largura_faixa_paginas_citadas": 1,
  "rotulo_pagina_inicio": null,
  "rotulo_pagina_fim": null,
  "par_pagina_fisica_e_impressa": {
    "inicio": {"fisica": 1, "impresso": null},
    "fim": {"fisica": 1, "impresso": null}
  },
  "citacao_conferivel": "Página física 1 do arquivo PDF (sem rótulo impresso legível)"
}
```

Quando há rótulo impresso, `citacao_conferivel` tem a forma `"Página física 65 do arquivo PDF (página impressa 'A-1')"` — e se o mesmo rótulo existir em mais de um anexo, o verificador avisa da ambiguidade para o par física+rótulo ser obrigatório.

## 5. API Python

```python
from section_pagemap.pagemap import construir_pagemap
from section_pagemap.segment import obter_base, montar_chunks
from section_pagemap.verify import VerificadorPDF

pdf = "data/sinteticos/edital.pdf"  # ou o caminho do seu PDF

base = obter_base(pdf, backend="auto", preset="edital", vendor_dir="vendor")
mp = construir_pagemap(pdf)
chunks = montar_chunks(base, mp, modo="sections_pagemap", max_chars=1800)

ver = VerificadorPDF(pdf)
aprovados = sum(ver.verificar(c)["ok"] for c in chunks)
print(f"{aprovados}/{len(chunks)} trechos conferem no PDF")
```

## 6. Testes

```bash
PYTHONPATH=src TMPDIR=/tmp python3 -m unittest discover -s tests -v
```

Cobertura atual: 6 testes unitários cobrindo CLI (`segment`/`verify`, exit codes 0 e 2), detecção de rótulo incorreto, trecho inexistente na página citada, rótulo ambíguo e `/PageLabels` romano/árabe.

## 7. Resultado do teste decisivo (resumo)

Relatório completo gerado diretamente dos dados: [`results/relatorio_teste_decisivo.md`](results/relatorio_teste_decisivo.md).
Arquivos brutos: `results/resumo_teste_decisivo.json` e `results/teste_decisivo_por_pergunta.csv`.

- **Documentos:** 4 PDFs sintéticos brasileiros longos (74–75 páginas, 1.000 perguntas com gabarito lido do PDF renderizado) + 1 PDF público real (*Pro Git*, 501 páginas, 40 perguntas verificadas). Custo de API: **US$ 0,00** (modo `free`, sem modelo).
- **Efeito das seções com o MESMO mapa de páginas** (`sections_pagemap` − `fixed_pagemap`, bootstrap macro por PDF, IC95): primeira página física exata **+24,66 pp [+12,06; +35,52]** e faixa declarada **−0,41 página [−0,48; −0,33]**. Ou seja: a vantagem de página física **vem da segmentação por seções**, não do mapa.
- **Efeito do mapa mantendo seções** (`sections_pagemap` − `sections`): acerto de trecho e de página física mudam **0,00 pp**, mas a citação do **par física + rótulo impresso correto salta +73,00 pp [+43,96; +88,96]** (0% → precisão das seções). Nos sintéticos BR, rótulo correto passa de **0% para 87,5%** e a busca do número impresso cai de ~40–43 páginas varridas para **1 consulta**.
- **Limites declarados:**
  - Tempo de confirmação humana **não foi cronometrado com pessoas reais** (reportamos largura de faixa, passos de busca no índice e verificação programática como proxies objetivas).
  - Em *Pro Git* com BM25 **lexical puro** (sem embeddings nem expansão de consulta), recall top-1 da passagem exata foi baixo nos quatro braços (`fixed` 22,5%, `sections` 17,5%); para produção é necessária recuperação híbrida/reranking antes da citação.
  - Lição prática de engenharia: linhas repetidas desenhadas manualmente na mesma posição vertical disparam o removedor de cabeçalho/rodapé (`furniture`) da biblioteca base. O gerador de PDFs de teste usa fluxo Platypus (`NextPageTemplate`) e apenas remove falsos cabeçalhos reais. Por isso `montar_chunks` usa por padrão `texto_fonte='lib'` (`c.text`, exatamente o texto que a biblioteca entrega após o filtro dela), garantindo que o trecho citado bate com o PDF original.

## 8. Reproduzir o teste decisivo completo

```bash
python3 scripts/gerar_pdfs_teste.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
TMPDIR=/Volumes/NAUBER/pesquisas-borda/.cache/tmp PYTHONPATH=src \
  python3 scripts/rodar_teste_decisivo.py
```

## 9. Estado de publicação (pendente de decisão do Nauber)

- **Código versionado localmente** nesta pasta (Git local, sem `push`).
- **Repositório remoto ainda NÃO publicado por nós.** O card #4 menciona publicar no Origin `nauber-gois-dev/pesquisa` (repositório privado que hoje retorna 404 para outros agentes / sem credencial de push confirmada neste Mac) ou em um repositório GitHub do Nauber (`naubergois/pesquisa`). Fica aguardando a escolha explícita do Nauber antes de qualquer push.
