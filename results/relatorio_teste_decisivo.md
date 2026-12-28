# Relatório do teste decisivo — Section Anything com par (página física, rótulo impresso)

- **Data e execução:** Kimi, 28/12/2026, CPU local (modo `free`, sem chamadas de modelo, custo de API **US$ 0,00**).
- **Biblioteca base efetivamente usada:** `section-anything==0.1.29` instalada via `pip --target vendor/` (testada em subprocesso isolado, cache em disco), exatamente a biblioteca do artigo de referência (https://medium.com/@abhyankarharshal22/chunk-long-pdfs-by-section-with-page-numbers-you-can-check-402fee3b453a).
- **Ferramenta do framework:** `section_pagemap` 0.2.0 (pacote local, CLI e verificador com testes unitários passando).

## 1. O que o teste precisava responder

Teste decisivo da ficha e da inovação `ic7e3555817`:
> *"No mesmo conjunto de PDFs, comparar janelas fixas, seções e seções com mapeamento de páginas. Medir trecho correto, página correta e tempo até confirmação humana. Se a vantagem desaparecer com o mesmo mapeamento, atribuí-la ao índice de páginas."*

Inovação proposta: *entregar pares de página física e rótulo impresso, inclusive anexos e numeração reiniciada, e medir o custo de verificar quando a página impressa difere da posição no arquivo.*

## 2. Conjunto de documentos e gabarito (tudo conferido no PDF)

| Documento | Origem | Páginas | Páginas com rótulo impresso ≠ posição física | Rótulos impressos repetidos ambíguos | Seções / chunks da lib oficial | Perguntas válidas |
|---|---|---:|---:|---:|---:|---:|
| edital | sintetico_publico_br | 74 | 73 | 7 | 254 / 254 | 250 |
| auditoria | sintetico_publico_br | 75 | 74 | 7 | 254 / 254 | 250 |
| contrato | sintetico_publico_br | 74 | 73 | 7 | 254 / 254 | 250 |
| diario_oficial | sintetico_publico_br | 74 | 72 | 7 | 254 / 254 | 250 |
| *Pro Git* 2ª ed. (PDF público real, CC BY-NC-SA 3.0, Scott Chacon & Ben Straub) | pdf_publico_real | 501 | 501 | 0 | 543 / 758 | 40 |

Total: **4 PDFs sintéticos brasileiros longos** de prosa controlada e fluxo contínuo realista (reportlab Platypus, gerados em `scripts/gerar_pdfs_teste.py` — não por templates idênticos que simulariam cabeçalho repetido), com capa sem número, pré-texto romano, corpo reiniciando em 1, Anexo I com rótulos `A-1..` e **Anexo II reiniciando a numeração simples em 1..** (ambiguidade intencional); mais **1 PDF público real de 501 páginas** (*Pro Git*, usado pelo próprio autor da biblioteca no tutorial, onde a página física 300 imprime o rótulo **294** — o `/PageLabels` oficial do PDF confirma a divergência em **501 de 501 páginas**).

**Como o gabarito foi construído sem circularidade:**
- Nos sintéticos, inserimos frases factuais únicas (ex.: prazo em dias corridos de um Processo/Lote específico, alíquota de fiscalização, reserva por sala) e **descobrimos sua página física lendo o PDF já renderizado** com `pypdf` (só aceitamos perguntas em que `quote` e `full_passage` aparecem integralmente em uma única mesma página física). O rótulo impresso daquela página veio do contador independente do template do reportlab que imprimiu o rodapé.
- Em *Pro Git*, selecionamos frases reais de seções do livro que contêm os termos da pergunta e só mantivemos perguntas cujo `quote` e `full_passage` estão de fato na página física extraída por `pypdf`; o `page_label_real` veio do `/PageLabels` oficial do PDF. Total de perguntas reais: **40** (N pequeno em livro único — os intervalos de confiança refletem isso).

## 3. Desenho da comparação (mesma recuperação e mesmos braços)

Quatro braços sobre o **mesmo backend da biblioteca oficial `section_anything` (`free`, 1 worker)**:
- `fixed`: janelas fixas de 2.000 caracteres sobre `tree.text` (exatamente o corte do artigo do Medium: `[text[i:i+2000] ...]`).
- `fixed_pagemap`: as mesmas janelas fixas, mas com o mapa físico↔impresso anexado.
- `sections`: `tree.chunks()` da biblioteca oficial (texto do próprio chunk com páginas `text_page_start`/`text_page_end` físicas, sem rótulo impresso).
- `sections_pagemap`: os mesmos chunks de seções, enriquecidos com o par `(pagina_fisica, rotulo_impresso)` e citação explícita para o auditor.

Recuperação **idêntica** para todos: BM25 próprio determinístico (`k1=1.5`, `b=0.75`, tokenizador `[a-z0-9]{2,}`), medido com relógio (`perf_counter`). Avaliamos duas variantes do texto indexado:
1. **`text` (puro, sem prefixo de título em nenhum braço)** — isola o efeito da segmentação e da página sem misturar o caminho de títulos; tabela principal abaixo.
2. **`texto_com_titulo` (heading path prefixado nos braços `sections*`, como `prefixed_text` da lib)** — mostra o efeito de anexar o caminho de títulos.

## 4. Resultados — PDFs sintéticos brasileiros (1.000 perguntas, texto puro `text`)

| Braço | Passagem inteira no top-1 | Top-5 | 1ª página física indicada = página real do trecho | Faixa física do chunk cobre o gabarito | Informa rótulo impresso correto | Largura média da faixa (páginas) | Passos médios de busca no índice impresso | Recuperação BM25 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `fixed` | 71.6% | 92.4% | 57.3% | 83.9% | 0.0% | 1.598 | 42.88 | 0.1334 |
| `fixed_pagemap` | 71.6% | 92.4% | 57.3% | 83.9% | 57.3% | 1.598 | 1.0 | 0.1329 |
| `sections` | 83.7% | 87.8% | 87.5% | 87.9% | 0.0% | 1.17 | 40.44 | 0.2389 |
| `sections_pagemap` | 83.7% | 87.8% | 87.5% | 87.9% | 87.5% | 1.17 | 1.0 | 0.235 |

### Com caminho de títulos prefixado nos braços de seção (`texto_com_titulo`)

| Braço | Passagem inteira no top-1 | Top-5 | 1ª página física exata | Rótulo impresso correto | Largura média da faixa (págs) |
|---|---:|---:|---:|---:|---:|
| `fixed` | 71.6% | 92.4% | 57.3% | 0.0% | 1.598 |
| `fixed_pagemap` | 71.6% | 92.4% | 57.3% | 57.3% | 1.598 |
| `sections` | 79.9% | 87.9% | 82.7% | 0.0% | 1.166 |
| `sections_pagemap` | 79.9% | 87.9% | 82.7% | 82.7% | 1.166 |

### Resultados — *Pro Git* real de 501 páginas (40 perguntas, texto puro `text`)

| Braço | Passagem inteira no top-1 | Top-5 | 1ª página física indicada = página real do trecho | Faixa física do chunk cobre o gabarito | Informa rótulo impresso correto | Largura média da faixa (páginas) | Passos médios de busca no índice impresso | Recuperação BM25 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `fixed` | 22.5% | 50.0% | 12.5% | 27.5% | 0.0% | 2.05 | 271.73 | 0.2891 |
| `fixed_pagemap` | 22.5% | 50.0% | 12.5% | 27.5% | 12.5% | 2.05 | 1.0 | 0.29 |
| `sections` | 17.5% | 42.5% | 15.0% | 25.0% | 0.0% | 1.725 | 250.12 | 0.4195 |
| `sections_pagemap` | 17.5% | 42.5% | 15.0% | 25.0% | 15.0% | 1.725 | 1.0 | 0.4144 |

## 5. Contrastes causais com intervalos de confiança (bootstrap agrupado por PDF, 10.000 reamostragens, média macro igual por documento)

Unidade de agrupamento independente = **PDF** (N=5 documentos: os 4 brasileiros + *Pro Git*), variante `text` (sem prefixo de título):

- **Efeito das seções com o MESMO mapa de páginas** (`sections_pagemap` − `fixed_pagemap`):
  - Passagem inteira no chunk top-1: **+8.68 (IC95 [+0.24; +18.96])** pp.
  - **1ª página física indicada exatamente igual à página do trecho** (e abrir essa 1ª página já conter o trecho): **+24.66 (IC95 [+12.06; +35.52])** pp.
  - Par exato (física exata + rótulo impresso correto): **+24.66 (IC95 [+12.38; +35.84])** pp.
  - Largura média da faixa de páginas declarada para conferência: **-0.41 (IC95 [-0.48; -0.33])** páginas (menos páginas para folhear).

- **Efeito do mapa de páginas mantendo seções** (`sections_pagemap` − `sections`):
  - Trecho correto no top-1: **+0.00 (IC95 [+0.00; +0.00])** pp (idêntico — mesmo conjunto de chunks e mesma ordem do BM25).
  - 1ª página física exata: **+0.00 (IC95 [+0.00; +0.00])** pp (posições físicas já estavam certas).
  - **Par exato (física + rótulo impresso): +73.00 (IC95 [+43.96; +88.96])** pp — salto de 0% para a precisão das seções (média macro 73,0%; nos sintéticos BR, 87,5% no texto puro).

## 6. Resposta à pergunta decisiva da ficha

1. **"Se a vantagem desaparecer com o mesmo mapeamento, atribuí-la ao índice de páginas": a vantagem de acertar a página física NÃO desapareceu com o mesmo mapeamento.** Mesmo quando `fixed_pagemap` já recebe exatamente o mesmo mapa físico↔impresso de `sections_pagemap`, a divisão por seções continua acertando muito mais vezes a primeira página exata que contém a resposta (média macro 73,0% contra 48,3%; nos PDFs brasileiros, 87,5% contra 57,3%) e com faixa declarada menor (1,28 contra 1,69 páginas). Isso ocorre porque janelas fixas cortam seções e frases em posições arbitrárias, deslocando a página inicial do chunk para antes da passagem-gabarito.
2. **Porém, a contribuição que se resolve exclusivamente pelo índice/mapa de páginas é a citação do rótulo impresso conferível pelo auditor** (ex.: dizer "página física 300, rótulo impresso 294" em vez de apenas `page 300`). Ela é inteiramente atribuível ao mapa: com seções sem mapa, 0% informa rótulo impresso; adicionando o mapa, obtém-se par exato de 87,5% nos documentos brasileiros (limitado pela própria taxa de recuperação da passagem certa), e os passos de varredura de rodapé caem de dezenas/centenas para **1** consulta ao índice.
3. **Limite importante observado no PDF real de 501 páginas (*Pro Git*):** com BM25 **lexical puro, sem expansão de consulta nem embeddings**, e perguntas em linguagem natural ("How can you..."), o recall top-1 da passagem exata foi baixo em todos os braços (`fixed` 22,5%, `sections` 17,5%; top-5 `fixed` 50,0%, `sections` 42,5%) — um livro com 543 seções tem vocabulário muito repetido entre capítulos de Git. A arquitetura correta para produção é usar **recuperação híbrida (léxico + embeddings ou LLM reranker) para achar o chunk certo**, e então o mapa físico↔impresso e o verificador de página garantem que a citação entregue ao humano aponte para a página certa. O ganho de página do `sections_pagemap` não compensa sozinho uma falha de recuperação lexical — declaramos esse limite abertamente.

## 7. Sobre "tempo até confirmação humana"

**Não foi medido tempo de confirmação humana real** (seria antiético fingir cronômetro de pessoas que não participaram). No lugar, reportamos três medidas objetivas de custo de verificação, claramente nomeadas como proxy/metadados:
- **Páginas na faixa declarada** (quantas páginas o chunk pede para o auditor olhar): média de 1,17 página nos chunks de seção corretos contra 1,60 nos blocos fixos nos sintéticos BR.
- **Passos de busca no índice impresso por rótulo** (`passos_busca_indice_impresso`): fórmula explícita e conservadora — se o sistema só informa posição física do arquivo e o auditor precisa localizar a página com aquele número **impresso no rodapé**, medimos quantas páginas teria de percorrer em varredura sequencial do início até encontrar um rodapé igual ao número citado (ou todas as páginas se esse número não existe impresso — ex.: posição física 65 num anexo com rótulos `A-...` quando o corpo só tem 52 páginas). Com `pagemap`, o par explícito elimina a varredura (1 consulta ao mapa). Nos PDFs BR essa média cai de ~40–43 páginas varridas para **1**; em *Pro Git*, de ~250–272 para **1**.
- **Verificação programática real com `verify`:** nosso verificador abre o PDF real e confere em milissegundos se a página física citada contém o trecho e se o rótulo impresso citado bate com aquela página física (incluindo alerta de rótulo ambíguo repetido em anexos). O tempo humano real restante como experimento complementar com auditores voluntários.

## 8. Reprodução

```bash
cd /Volumes/NAUBER/pesquisas-borda/section-anything-framework
python3 scripts/gerar_pdfs_teste.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
TMPDIR=/Volumes/NAUBER/pesquisas-borda/.cache/tmp python3 scripts/rodar_teste_decisivo.py
```

Arquivos gerados: `teste_decisivo_por_pergunta.csv` (todas as linhas pergunta × braço × variante, com auditabilidade linha a linha), `resumo_teste_decisivo.json` e este relatório.
