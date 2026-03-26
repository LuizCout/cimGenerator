"""
ingestion/ingestor.py — Etapa 1: Ingestão de arquivos.

Suporta: PDF, TXT, DOCX, CSV, imagens (PNG/JPG via OCR).
Retorna uma lista de IngestedDocument, um por arquivo.
"""

import csv
import mimetypes
from pathlib import Path

from config import LOGS_DIR
from utils.logger import get_logger
from utils.models import DocumentChunk, ExtractedTable, IngestedDocument

logger = get_logger("ingestion", LOGS_DIR)


def ingest_files(paths: list[str | Path]) -> list[IngestedDocument]:
    """Ponto de entrada principal. Recebe lista de caminhos, retorna documentos ingeridos."""
    documents: list[IngestedDocument] = []

    for path in paths:
        path = Path(path)
        if not path.exists():
            logger.warning(f"Arquivo não encontrado: {path}")
            continue

        logger.info(f"Ingerindo: {path.name}")
        try:
            doc = _ingest_single(path)
            documents.append(doc)
            logger.info(
                f"  → {len(doc.chunks)} chunks, {len(doc.tables)} tabelas extraídas"
            )
        except Exception as e:
            logger.error(f"Falha ao ingerir {path.name}: {e}")
            documents.append(
                IngestedDocument(
                    file_path=str(path),
                    file_type="unknown",
                    errors=[str(e)],
                )
            )

    return documents


def _ingest_single(path: Path) -> IngestedDocument:
    """Despacha para o extrator correto baseado na extensão."""
    ext = path.suffix.lower()

    dispatch = {
        ".pdf": _ingest_pdf,
        ".txt": _ingest_text,
        ".md": _ingest_text,
        ".docx": _ingest_docx,
        ".csv": _ingest_csv,
        ".xlsx": _ingest_excel,
        ".xls": _ingest_excel,
        ".png": _ingest_image,
        ".jpg": _ingest_image,
        ".jpeg": _ingest_image,
        ".tiff": _ingest_image,
        ".tif": _ingest_image,
    }

    handler = dispatch.get(ext)
    if handler is None:
        # Tenta como texto puro como fallback
        logger.warning(f"Extensão desconhecida '{ext}', tentando como texto puro.")
        handler = _ingest_text

    return handler(path)


# ── Extratores por tipo ─────────────────────────────────────────────────────

def _ingest_pdf(path: Path) -> IngestedDocument:
    """Extrai texto e tabelas de PDF usando pdfplumber. Fallback para OCR se necessário."""
    from config import OCR_FALLBACK_THRESHOLD
    from extraction.pdf_extractor import extract_pdf_text, extract_pdf_tables
    from extraction.ocr_extractor import extract_with_ocr

    chunks: list[DocumentChunk] = []
    tables: list[ExtractedTable] = []
    errors: list[str] = []

    try:
        raw_chunks, raw_tables = extract_pdf_text(path), extract_pdf_tables(path)
        chunks.extend(raw_chunks)
        tables.extend(raw_tables)

        # Verifica se a extração textual foi suficiente
        total_chars = sum(len(c.text) for c in chunks)
        pages = max((c.page for c in chunks), default=1)
        chars_per_page = total_chars / max(pages, 1)

        if chars_per_page < OCR_FALLBACK_THRESHOLD:
            logger.warning(
                f"Poucos chars/página ({chars_per_page:.0f}) em {path.name}. "
                "Ativando OCR como fallback."
            )
            ocr_chunks = extract_with_ocr(path)
            if ocr_chunks:
                chunks = ocr_chunks  # substitui pelo OCR
    except ImportError as e:
        errors.append(f"Dependência não instalada: {e}")
        logger.error(f"Dependência ausente para PDF: {e}")
    except Exception as e:
        errors.append(str(e))
        logger.error(f"Erro ao extrair PDF {path.name}: {e}")

    return IngestedDocument(
        file_path=str(path),
        file_type="pdf",
        chunks=chunks,
        tables=tables,
        errors=errors,
    )


def _ingest_text(path: Path) -> IngestedDocument:
    """Lê arquivos de texto puro (.txt, .md)."""
    chunks: list[DocumentChunk] = []
    errors: list[str] = []

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        chunks.append(
            DocumentChunk(
                source_file=str(path),
                page=1,
                text=text,
                extraction_method="plain_text",
            )
        )
    except Exception as e:
        errors.append(str(e))
        logger.error(f"Erro ao ler texto {path.name}: {e}")

    return IngestedDocument(
        file_path=str(path),
        file_type="txt",
        chunks=chunks,
        errors=errors,
    )


def _ingest_docx(path: Path) -> IngestedDocument:
    """Extrai texto de documentos Word (.docx)."""
    chunks: list[DocumentChunk] = []
    tables: list[ExtractedTable] = []
    errors: list[str] = []

    try:
        import docx  # python-docx

        doc = docx.Document(str(path))

        # Parágrafos
        full_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        chunks.append(
            DocumentChunk(
                source_file=str(path),
                page=1,
                text=full_text,
                extraction_method="docx",
            )
        )

        # Tabelas
        for i, tbl in enumerate(doc.tables):
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            if rows:
                headers = rows[0]
                data_rows = rows[1:]
                tables.append(
                    ExtractedTable(
                        source_file=str(path),
                        page=1,
                        headers=headers,
                        rows=data_rows,
                    )
                )
    except ImportError:
        errors.append("python-docx não instalado. Execute: pip install python-docx")
    except Exception as e:
        errors.append(str(e))
        logger.error(f"Erro ao ler DOCX {path.name}: {e}")

    return IngestedDocument(
        file_path=str(path),
        file_type="docx",
        chunks=chunks,
        tables=tables,
        errors=errors,
    )


def _ingest_csv(path: Path) -> IngestedDocument:
    """Lê CSV e converte para tabela estruturada."""
    tables: list[ExtractedTable] = []
    errors: list[str] = []

    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            all_rows = list(reader)

        if all_rows:
            headers = all_rows[0]
            data_rows = all_rows[1:]
            tables.append(
                ExtractedTable(
                    source_file=str(path),
                    page=1,
                    headers=headers,
                    rows=data_rows,
                )
            )
    except Exception as e:
        errors.append(str(e))
        logger.error(f"Erro ao ler CSV {path.name}: {e}")

    return IngestedDocument(
        file_path=str(path),
        file_type="csv",
        tables=tables,
        errors=errors,
    )


def _ingest_image(path: Path) -> IngestedDocument:
    """Aplica OCR diretamente em imagens."""
    from extraction.ocr_extractor import extract_image_with_ocr

    chunks: list[DocumentChunk] = []
    errors: list[str] = []

    try:
        text = extract_image_with_ocr(path)
        if text:
            chunks.append(
                DocumentChunk(
                    source_file=str(path),
                    page=1,
                    text=text,
                    extraction_method="ocr",
                )
            )
    except Exception as e:
        errors.append(str(e))
        logger.error(f"Erro ao aplicar OCR na imagem {path.name}: {e}")

    return IngestedDocument(
        file_path=str(path),
        file_type="image",
        chunks=chunks,
        errors=errors,
    )


def _ingest_excel(path: Path) -> IngestedDocument:
    """Extrai dados de planilhas Excel (.xlsx, .xls)."""
    from extraction.excel_extractor import extract_excel

    chunks: list[DocumentChunk] = []
    tables: list[ExtractedTable] = []
    errors: list[str] = []

    try:
        chunks, tables = extract_excel(path)
    except Exception as e:
        errors.append(str(e))
        logger.error(f"Erro ao extrair Excel {path.name}: {e}")

    return IngestedDocument(
        file_path=str(path),
        file_type="xlsx",
        chunks=chunks,
        tables=tables,
        errors=errors,
    )
