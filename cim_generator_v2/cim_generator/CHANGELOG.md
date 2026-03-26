# Changelog — CIM Generator

Todas as mudanças notáveis neste projeto são documentadas neste arquivo.
Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/).

---

## [2.1.0] — 2026-03-22

### Adicionado
- **`utils/cache.py`** — cache de extração por hash SHA-256. Evita re-processar arquivos inalterados entre execuções. Invalidação automática por conteúdo (não por data).
- **`utils/entity_detector.py`** — detecção automática do nome da empresa sem LLM. Usa heurísticas de padrões jurídicos (S.A., Ltda., Inc.) e labels explícitas ("Razão Social:", "Company:"). Score de confiança por candidato.
- **`utils/financial_validator.py`** — validação cruzada de dados financeiros. Verifica equação contábil (Ativo = Passivo + PL), margem bruta declarada vs. calculada, consistência de FCF implícito. Alertas aparecem na seção de Assunções do relatório.
- **`extraction/excel_extractor.py`** — extração de planilhas Excel (.xlsx, .xls) via `openpyxl`. Suporte a múltiplas abas, detecção automática de cabeçalhos, representação textual para o classificador.
- **`api/server.py`** — API REST via FastAPI com geração assíncrona em background. Endpoints: `POST /generate`, `GET /jobs/{id}`, `GET /jobs/{id}/download/{format}`, `DELETE /jobs/{id}`, `GET /cache`, `DELETE /cache`.
- **`Makefile`** — comandos padronizados para install, test, lint, format, example, api, cache management, build-zip.
- **`.env.example`** — template de variáveis de ambiente com documentação.
- **`.gitignore`** — ignora .env, .cim_cache/, output/, logs/, __pycache__, venv.
- **`tests/test_extensions.py`** — 18 novos testes para cache, entity detector, financial validator, excel extractor e integração v2.
- **`pipeline.py`** — atualizado com `use_cache`, `skip_financial_validation`, `_ingest_with_cache`, `_inject_validation`.

### Modificado
- **`ingestion/ingestor.py`** — adicionado suporte a `.xlsx` e `.xls` no dispatch map.
- **`requirements.txt`** — adicionado `openpyxl`; dependências opcionais organizadas por categoria.

---

## [2.0.0] — 2026-03-22

### Adicionado
- Pipeline completo de 7 etapas: Ingestão → Extração → Normalização → Classificação → JSON Estruturado → Geração LLM → Exportação.
- **`ingestion/ingestor.py`** — suporte a PDF, TXT, DOCX, CSV, PNG, JPG, TIFF.
- **`extraction/pdf_extractor.py`** — extração de texto e tabelas de PDF via `pdfplumber`.
- **`extraction/ocr_extractor.py`** — OCR de fallback via `pytesseract` + `pdf2image`. Ativa automaticamente quando `chars/página < threshold`.
- **`normalization/normalizer.py`** — limpeza de texto, ordenação por página, conversão de tabelas para Markdown.
- **`classification/classifier.py`** — classificação heurística por palavras-chave para 9 seções do CIM. Sem LLM, determinístico e rápido.
- **`generation/report_builder.py`** — monta `StructuredReport` (JSON intermediário), detecta gaps, trunca para o contexto do LLM.
- **`generation/llm_client.py`** — cliente agnóstico de provider. Suporte a Anthropic, OpenAI, Ollama (local). Trocar provider = 1 linha em `config.py`.
- **`generation/prompts.py`** — templates com instrução explícita de não inventar dados. Estratégia `full` (1 chamada) e `section_by_section` (fallback).
- **`generation/generator.py`** — orquestra geração do relatório. Fallback automático de `full` para `section_by_section` em caso de erro.
- **`export/exporter.py`** — exportação em `.md`, `.docx` (via pandoc ou python-docx), `.pdf` (via pandoc ou weasyprint).
- **`utils/models.py`** — 7 dataclasses tipadas como contratos entre módulos.
- **`utils/text_utils.py`** — `clean_text`, `truncate`, `table_to_markdown`, `extract_numbers`, `normalize_number`.
- **`utils/logger.py`** — logger centralizado com output para console e arquivo.
- **`config.py`** — configurações globais com comentários. Trocar LLM = 2 linhas.
- **`main.py`** — CLI com argparse. Flags: `--input`, `--company`, `--formats`, `--output`, `--name`, `--strategy`, `--model`, `--provider`, `--no-json`, `--verbose`.
- **`tests/test_pipeline.py`** — 20 testes unitários e de integração (etapas 1-5 sem LLM, mock para LLM).
- **`examples/input/vertice_tecnologia.txt`** — empresa fictícia com dados completos.
- **`examples/output/vertice_cim_example.md`** — CIM gerado de exemplo com todas as seções.

---

## Roadmap

### [2.2.0] — Planejado
- [ ] Suporte a `.pptx` via `python-pptx` (extração de slides)
- [ ] Validação financeira: cross-check Lucro Líquido vs. variação de PL no Balanço
- [ ] Embedding-based classification como alternativa à heurística keyword
- [ ] Endpoint `GET /jobs/{id}/structured` para devolver o JSON intermediário via API

### [3.0.0] — Futuro
- [ ] Interface web com upload drag-and-drop e preview do relatório
- [ ] Agente de Q&A sobre o CIM gerado (memória do JSON estruturado)
- [ ] Suporte multi-documento com consolidação e detecção de inconsistências entre fontes
- [ ] Templates por setor: SaaS, Indústria, Varejo, Saúde, Real Estate
- [ ] Benchmark automático de qualidade (completude, fidelidade, score de CIM)
