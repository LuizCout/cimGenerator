# CIM Generator v2 — Gerador Automático de Relatórios M&A

Sistema Python modular para gerar **Confidential Information Memorandums (CIMs)** a partir de documentos de empresa (PDF, TXT, DOCX, XLSX, CSV, imagens). Integra LLM no backend com fidelidade total aos dados de entrada, sem inventar informações.

---

## Sumário

1. [Arquitetura](#arquitetura)
2. [Estrutura de Pastas](#estrutura-de-pastas)
3. [Instalação](#instalação)
4. [Configuração](#configuração)
5. [Como Usar](#como-usar)
6. [API REST](#api-rest)
7. [Testes](#testes)
8. [Melhorias Futuras](#melhorias-futuras)

---

## Arquitetura

Pipeline de **7 etapas**, cada uma em módulo independente com interface tipada:

```
┌──────────────────────────────────────────────────────────────────┐
│                    main.py (CLI)  /  api/server.py (REST)        │
│                         pipeline.py (orquestrador)               │
└────────────────────────┬─────────────────────────────────────────┘
                         │
            ┌────────────▼────────────┐
            │   1. INGESTÃO           │  ingestion/ingestor.py
            │   PDF │ TXT │ DOCX      │  extraction/pdf_extractor.py
            │   XLSX │ CSV │ IMG      │  extraction/excel_extractor.py
            │   OCR automático        │  extraction/ocr_extractor.py
            └────────────┬────────────┘
                         │  IngestedDocument[]  ← cache por hash SHA-256
            ┌────────────▼────────────┐
            │   2+3. NORMALIZAÇÃO     │  normalization/normalizer.py
            │   Limpeza + ordenação   │
            │   Tabelas → Markdown    │
            └────────────┬────────────┘
                         │  NormalizedData
            ┌────────────▼────────────┐
            │   3.5 DETECÇÃO EMPRESA  │  utils/entity_detector.py
            │   Heurística jurídica   │  (sem LLM, determinístico)
            └────────────┬────────────┘
                         │  company_name: str
            ┌────────────▼────────────┐
            │   4. CLASSIFICAÇÃO      │  classification/classifier.py
            │   Keywords → 9 seções   │
            └────────────┬────────────┘
                         │  ClassifiedSections
            ┌────────────▼────────────┐
            │   5. JSON ESTRUTURADO   │  generation/report_builder.py
            │   Detecta gaps          │
            │   Trunca para LLM       │
            └────────────┬────────────┘
                         │  StructuredReport (JSON)
            ┌────────────▼────────────┐
            │   5.5 VALIDAÇÃO FIN.    │  utils/financial_validator.py
            │   Ativo = Passivo + PL  │  (sem LLM, automático)
            │   Margem × FCF          │
            └────────────┬────────────┘
                         │  ValidationResult
            ┌────────────▼────────────┐
            │   6. GERAÇÃO LLM        │  generation/generator.py
            │   Anthropic │ OpenAI    │  generation/llm_client.py
            │   Ollama (local)        │  generation/prompts.py
            └────────────┬────────────┘
                         │  GeneratedReport
            ┌────────────▼────────────┐
            │   7. EXPORTAÇÃO         │  export/exporter.py
            │   .md │ .docx │ .pdf    │
            └──────────────────────────┘
```

**Princípios:**
- Cada módulo tem interface clara via dataclasses tipadas (`utils/models.py`)
- O LLM recebe apenas o **JSON estruturado** — nunca os documentos brutos
- Trocar o provider LLM = 1 linha em `config.py`
- Cache por SHA-256 evita re-processar arquivos inalterados
- Validação financeira cruzada sem LLM — rápida e determinística
- OCR ativa apenas como fallback automático

---

## Estrutura de Pastas

```
cim_generator/
│
├── main.py                       # CLI — ponto de entrada
├── pipeline.py                   # Orquestrador (v2 com cache + validação)
├── config.py                     # Configurações globais
├── requirements.txt
├── Makefile                      # Comandos: install, test, example, api…
├── .env.example                  # Template de variáveis de ambiente
├── .gitignore
├── README.md
├── CHANGELOG.md
│
├── api/
│   ├── __init__.py
│   └── server.py                 # FastAPI REST (geração assíncrona)
│
├── ingestion/
│   ├── __init__.py
│   └── ingestor.py               # Despacha por tipo: PDF/TXT/DOCX/XLSX/CSV/IMG
│
├── extraction/
│   ├── __init__.py
│   ├── pdf_extractor.py          # pdfplumber → texto + tabelas
│   ├── excel_extractor.py        # openpyxl → múltiplas abas
│   └── ocr_extractor.py         # pytesseract + pdf2image (fallback)
│
├── normalization/
│   ├── __init__.py
│   └── normalizer.py             # Limpa, ordena, converte tabelas para MD
│
├── classification/
│   ├── __init__.py
│   └── classifier.py             # Heurística keyword → 9 seções do CIM
│
├── generation/
│   ├── __init__.py
│   ├── report_builder.py         # Monta StructuredReport + detecta gaps
│   ├── llm_client.py             # Anthropic / OpenAI / Ollama
│   ├── generator.py              # Estratégia full ou section_by_section
│   └── prompts.py                # Templates — regra explícita: não inventar
│
├── export/
│   ├── __init__.py
│   └── exporter.py               # .md, .docx (pandoc/python-docx), .pdf
│
├── utils/
│   ├── __init__.py
│   ├── models.py                 # Dataclasses tipadas (contratos entre módulos)
│   ├── text_utils.py             # clean_text, truncate, table→MD, extract_numbers
│   ├── logger.py                 # Logger centralizado
│   ├── cache.py                  # Cache SHA-256 com invalidação automática
│   ├── entity_detector.py        # Detecta nome da empresa (sem LLM)
│   └── financial_validator.py    # Validação cruzada: DRE × Balanço × CF
│
├── tests/
│   ├── __init__.py
│   ├── test_pipeline.py          # 20 testes: utils, normalizer, classifier, builder, LLM mock
│   └── test_extensions.py        # 18 testes: cache, entity, validator, excel, integração v2
│
├── examples/
│   ├── input/
│   │   └── vertice_tecnologia.txt    # Empresa fictícia com dados completos
│   └── output/
│       └── vertice_cim_example.md    # CIM gerado de exemplo
│
├── output/                       # Relatórios gerados (criado automaticamente)
│   └── .gitkeep
└── logs/                         # Logs de execução
    └── .gitkeep
```

---

## Instalação

### Pré-requisitos

- Python 3.11+
- (Recomendado) [pandoc](https://pandoc.org/installing.html) para exportação DOCX/PDF de alta qualidade

```bash
# Clone ou extraia o projeto
cd cim_generator

# Crie ambiente virtual
python -m venv .venv
source .venv/bin/activate       # Linux/Mac
# .venv\Scripts\activate        # Windows

# Instale dependências core
make install
# ou manualmente:
pip install anthropic pdfplumber python-docx openpyxl

# Configure variáveis de ambiente
cp .env.example .env
# edite .env e adicione sua ANTHROPIC_API_KEY
```

### Dependências opcionais

```bash
# Tudo de uma vez
make install-full

# OCR para PDFs escaneados ou imagens
pip install pytesseract pdf2image Pillow
# + tesseract no sistema:
# Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-por
# Mac:    brew install tesseract tesseract-lang

# API REST
pip install fastapi "uvicorn[standard]" python-multipart

# Exportação PDF (alternativa ao pandoc)
pip install weasyprint markdown

# OpenAI
pip install openai
```

---

## Configuração

Edite `config.py` para ajustes globais:

```python
# Trocar provider
LLM_PROVIDER = "anthropic"            # "anthropic" | "openai" | "ollama"
LLM_MODEL    = "claude-sonnet-4-20250514"

# OpenAI
LLM_PROVIDER = "openai"
LLM_MODEL    = "gpt-4o"

# Ollama local
LLM_PROVIDER = "ollama"
LLM_MODEL    = "llama3.1:70b"
# export OLLAMA_BASE_URL="http://localhost:11434"

# Limites
MAX_CHARS_PER_SECTION   = 12_000   # trunca seções muito longas antes do LLM
OCR_FALLBACK_THRESHOLD  = 50       # chars/página abaixo disso → ativa OCR
```

---

## Como Usar

### CLI

```bash
# Básico: PDF → Markdown
python main.py --input relatorio.pdf --company "Acme Corp"

# Múltiplos arquivos + DOCX
python main.py \
  --input balanco.pdf descricao.txt tabelas.xlsx \
  --company "TechCo S.A." \
  --formats md docx

# Detecção automática do nome da empresa
python main.py --input relatorio.pdf --formats md

# Sem cache (força re-extração)
python main.py --input relatorio.pdf --no-json

# Estratégia seção por seção (contexto menor)
python main.py --input relatorio.pdf --strategy section_by_section

# Outro provider/modelo
python main.py --input relatorio.pdf --provider openai --model gpt-4o

# Diretório e nome de saída customizados
python main.py \
  --input docs/relatorio.pdf \
  --output ./resultados/2026 \
  --name acme_cim_q1_2026

# Verbose
python main.py --input relatorio.pdf --verbose
```

### Exemplo rápido com Makefile

```bash
make example        # Roda com a empresa fictícia Vertice Tecnologia
make example-full   # Gera MD + DOCX
```

### Python API

```python
from pipeline import run_pipeline
from generation.llm_client import LLMClient
from pathlib import Path

# Uso simples — nome detectado automaticamente
result = run_pipeline(
    input_paths=["relatorio.pdf", "balanco.xlsx"],
    output_formats=["md", "docx"],
)
print(result["company_name"])      # nome detectado
print(result["report"].markdown)
print(f"Gerado em {result['duration_seconds']}s")

# Provider customizado
client = LLMClient(provider="openai", model="gpt-4o", temperature=0.05)
result = run_pipeline(
    input_paths=["relatorio.pdf"],
    company_name="Acme Corp",
    llm_client=client,
    output_dir=Path("./output/acme"),
    use_cache=True,
    skip_financial_validation=False,
)

# Acessar JSON intermediário (debug)
from generation.report_builder import report_to_json
print(report_to_json(result["structured_report"], indent=2))

# Usar módulos individualmente
from utils.entity_detector import detect_company_name
from utils.financial_validator import validate_financials

name = detect_company_name("Apple Inc.\nTotal net sales: $416 bi")
print(name)  # "Apple Inc"

result = validate_financials({
    "balance_sheet": "Total Ativo: R$ 100 mi\nPassivo: R$ 60 mi\nPL: R$ 40 mi"
})
print(result.passed)    # checks aprovados
print(result.warnings)  # inconsistências detectadas
```

---

## API REST

```bash
# Iniciar servidor
make api
# ou: uvicorn api.server:app --reload --port 8000
# Docs interativas: http://localhost:8000/docs
```

### Endpoints

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| `GET` | `/` | Health check |
| `POST` | `/generate` | Envia documentos e inicia geração (retorna `job_id`) |
| `GET` | `/jobs/{job_id}` | Consulta status do job |
| `GET` | `/jobs/{job_id}/download/{format}` | Download do relatório (md/docx/pdf) |
| `GET` | `/jobs` | Lista jobs recentes |
| `DELETE` | `/jobs/{job_id}` | Remove job |
| `GET` | `/cache` | Estatísticas do cache |
| `DELETE` | `/cache` | Limpa cache antigo |

### Exemplo cURL

```bash
# Enviar documentos e iniciar geração
JOB=$(curl -s -X POST http://localhost:8000/generate \
  -F "files=@relatorio.pdf" \
  -F "files=@balanco.txt" \
  -F "company_name=Acme Corp" \
  -F "formats=md,docx" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")

echo "Job ID: $JOB"

# Aguardar conclusão
sleep 30

# Verificar status
curl -s http://localhost:8000/jobs/$JOB | python3 -m json.tool

# Download do relatório
curl -O -J http://localhost:8000/jobs/$JOB/download/md
curl -O -J http://localhost:8000/jobs/$JOB/download/docx
```

---

## Testes

```bash
# Testes principais (sem LLM, rápido)
make test

# Testes com cobertura
make test-cov

# Grupos específicos
python -m pytest tests/test_pipeline.py -v       # módulos core
python -m pytest tests/test_extensions.py -v    # cache, validação, excel, API
python -m pytest -k "Cache" -v                  # só testes de cache
python -m pytest -k "Financial" -v              # só validação financeira
```

**38 testes no total**, sem nenhuma chamada real ao LLM:

| Módulo | Testes |
|--------|--------|
| `utils/text_utils` | 9 |
| `utils/models` | 2 |
| `normalization` | 4 |
| `classification` | 5 |
| `generation/report_builder` | 4 |
| `generation/llm_client` | 2 (mock) |
| Integração etapas 1–5 | 1 |
| `utils/cache` | 5 |
| `utils/entity_detector` | 6 |
| `utils/financial_validator` | 6 |
| `extraction/excel_extractor` | 3 |
| Integração v2 | 3 |

---

## Melhorias Futuras

Veja [CHANGELOG.md](CHANGELOG.md) para o roadmap completo.

**Próximas versões:**
- Suporte a `.pptx` (slides de pitch deck)
- Validação financeira: DRE × variação de PL no Balanço
- Classificação semântica com embeddings (substitui heurística keyword)
- Interface web com upload, preview e edição inline
- Agente de Q&A sobre o CIM gerado
- Templates por setor (SaaS, Indústria, Varejo, Saúde)
