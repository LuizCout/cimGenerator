"""
pipeline.py — Orquestrador principal do CIM Generator v2.

Adiciona: cache por hash, detecção automática do nome da empresa,
validação cruzada financeira, suporte a Excel.
"""

import time
from pathlib import Path
from typing import Any

from config import LOGS_DIR, OUTPUT_DIR
from classification.classifier import classify
from export.exporter import export
from generation.generator import generate_report
from generation.llm_client import LLMClient
from generation.report_builder import build_structured_report, report_to_json
from ingestion.ingestor import ingest_files
from normalization.normalizer import normalize
from utils.cache import cache_stats, get_cached, set_cached
from utils.entity_detector import detect_company_name
from utils.financial_validator import format_validation_summary, validate_financials
from utils.logger import get_logger
from utils.models import IngestedDocument

logger = get_logger("pipeline", LOGS_DIR)


def run_pipeline(
    input_paths: list[str | Path],
    company_name: str = "",
    output_formats: list[str] | None = None,
    output_dir: Path | None = None,
    base_name: str = "cim_report",
    llm_strategy: str = "full",
    llm_client: LLMClient | None = None,
    save_structured_json: bool = True,
    use_cache: bool = True,
    skip_financial_validation: bool = False,
) -> dict[str, Any]:
    """
    Pipeline completo de geração de CIM.

    Parâmetros:
        input_paths              : Arquivos de entrada (PDF, TXT, DOCX, CSV, XLSX, imagens)
        company_name             : Nome da empresa — se vazio, detecta automaticamente
        output_formats           : ["md", "docx", "pdf"] — padrão: ["md"]
        output_dir               : Diretório de saída
        base_name                : Nome base dos arquivos gerados
        llm_strategy             : "full" ou "section_by_section"
        llm_client               : LLMClient customizado (opcional)
        save_structured_json     : Salva JSON intermediário para debug
        use_cache                : Cache de extração por hash (padrão: True)
        skip_financial_validation: Pula validação cruzada financeira
    """
    if output_formats is None:
        output_formats = ["md"]

    out_dir = output_dir or OUTPUT_DIR
    start_time = time.perf_counter()

    logger.info("=" * 60)
    logger.info("CIM Generator v2 — pipeline iniciado")
    logger.info(f"Empresa     : {company_name or '(auto-detectar)'}")
    logger.info(f"Arquivos    : {[str(p) for p in input_paths]}")
    logger.info(f"Cache       : {'ON' if use_cache else 'OFF'}")
    logger.info(f"Formatos    : {output_formats}")
    logger.info("=" * 60)

    input_paths = [Path(p) for p in input_paths]

    # ── 1. Ingestão com cache ────────────────────────────────────────────────
    logger.info("[1/7] Ingestão de arquivos...")
    documents = _ingest_with_cache(input_paths, use_cache)

    if not documents:
        logger.error("Nenhum documento processado. Abortando.")
        return {"error": "Nenhum documento processado."}

    # ── 2+3. Normalização ────────────────────────────────────────────────────
    logger.info("[2/7] Normalização dos dados extraídos...")
    normalized = normalize(documents)

    # ── 3.5. Detecção automática do nome da empresa ──────────────────────────
    if not company_name or company_name.strip() in ("", "Não informado"):
        logger.info("[3/7] Detectando nome da empresa...")
        company_name = detect_company_name(normalized.full_text)
    else:
        logger.info(f"[3/7] Nome fornecido: '{company_name}'")

    # ── 4. Classificação ─────────────────────────────────────────────────────
    logger.info("[4/7] Classificação das seções...")
    classified = classify(normalized)

    # ── 5. JSON estruturado ──────────────────────────────────────────────────
    logger.info("[5/7] Montagem do relatório estruturado...")
    structured = build_structured_report(classified, normalized, company_name)

    # ── 5.5. Validação financeira cruzada ────────────────────────────────────
    validation_md = ""
    if not skip_financial_validation:
        logger.info("  Validação financeira cruzada...")
        val_result = validate_financials(structured.sections)
        validation_md = format_validation_summary(val_result)
        for w in val_result.warnings:
            structured.gaps.append(f"[validação financeira] {w}")
        if val_result.warnings:
            logger.warning(
                f"  {len(val_result.warnings)} inconsistência(s) detectada(s)."
            )

    if save_structured_json:
        json_path = out_dir / f"{base_name}_structured.json"
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(report_to_json(structured), encoding="utf-8")
        logger.info(f"  JSON salvo: {json_path}")

    # ── 6. Geração com LLM ───────────────────────────────────────────────────
    logger.info("[6/7] Gerando relatório com LLM...")
    report = generate_report(structured, client=llm_client, strategy=llm_strategy)

    if validation_md:
        report.markdown = _inject_validation(report.markdown, validation_md)

    logger.info(
        f"  Tokens: in={report.token_usage.get('input_tokens','?')} "
        f"out={report.token_usage.get('output_tokens','?')}"
    )

    # ── 7. Exportação ────────────────────────────────────────────────────────
    logger.info("[7/7] Exportando...")
    exported_files = export(
        report, base_name=base_name, formats=output_formats, output_dir=out_dir
    )

    duration = time.perf_counter() - start_time
    stats = cache_stats()

    logger.info("=" * 60)
    logger.info(f"Concluído em {duration:.1f}s | Cache: {stats['entries']} entradas")
    for fmt, path in exported_files.items():
        logger.info(f"  [{fmt.upper()}] → {path}")
    logger.info("=" * 60)

    return {
        "report": report,
        "exported_files": exported_files,
        "structured_report": structured,
        "company_name": company_name,
        "duration_seconds": round(duration, 2),
        "cache_stats": stats,
    }


# ── Helpers ──────────────────────────────────────────────────────────────────

def _ingest_with_cache(paths: list[Path], use_cache: bool) -> list[IngestedDocument]:
    """Ingestão com cache por hash SHA-256. Evita re-processar arquivos inalterados."""
    if not use_cache:
        return ingest_files(paths)

    cached_docs: list[IngestedDocument] = []
    to_process: list[Path] = []

    for path in paths:
        if not path.exists():
            logger.warning(f"Arquivo não encontrado: {path}")
            continue

        payload = get_cached(path)
        if payload is not None:
            try:
                cached_docs.append(_doc_from_cache(payload, str(path)))
                continue
            except Exception as e:
                logger.warning(f"Cache inválido para {path.name}: {e}. Re-processando.")

        to_process.append(path)

    if to_process:
        fresh = ingest_files(to_process)
        for doc in fresh:
            if not doc.errors:
                try:
                    set_cached(Path(doc.file_path), _doc_to_cache(doc))
                except Exception:
                    pass
        cached_docs.extend(fresh)

    return cached_docs


def _doc_to_cache(doc: IngestedDocument) -> dict:
    return {
        "file_path": doc.file_path,
        "file_type": doc.file_type,
        "chunks": [
            {"source_file": c.source_file, "page": c.page,
             "text": c.text, "extraction_method": c.extraction_method}
            for c in doc.chunks
        ],
        "tables": [
            {"source_file": t.source_file, "page": t.page,
             "headers": t.headers, "rows": t.rows, "raw_text": t.raw_text}
            for t in doc.tables
        ],
        "metadata": doc.metadata,
    }


def _doc_from_cache(data: dict, file_path: str) -> IngestedDocument:
    from utils.models import DocumentChunk, ExtractedTable
    return IngestedDocument(
        file_path=file_path,
        file_type=data.get("file_type", "unknown"),
        chunks=[
            DocumentChunk(c["source_file"], c["page"], c["text"], c["extraction_method"])
            for c in data.get("chunks", [])
        ],
        tables=[
            ExtractedTable(t["source_file"], t["page"], t["headers"],
                           t["rows"], t.get("raw_text", ""))
            for t in data.get("tables", [])
        ],
        metadata=data.get("metadata", {}),
    )


def _inject_validation(markdown: str, validation_md: str) -> str:
    """Insere validação financeira dentro da seção de Assunções e Lacunas."""
    marker = "## Assunções e Lacunas"
    if marker in markdown:
        return markdown.replace(marker, f"{marker}\n\n{validation_md}\n", 1)
    return markdown + f"\n\n{validation_md}"
