"""
extraction/pdf_extractor.py — Extração de texto e tabelas de PDFs com pdfplumber.
"""

from pathlib import Path

from config import LOGS_DIR
from utils.logger import get_logger
from utils.models import DocumentChunk, ExtractedTable
from utils.text_utils import clean_text

logger = get_logger("pdf_extractor", LOGS_DIR)


def extract_pdf_text(path: Path) -> list[DocumentChunk]:
    """Extrai texto página a página usando pdfplumber."""
    chunks: list[DocumentChunk] = []

    try:
        import pdfplumber
    except ImportError:
        logger.error("pdfplumber não instalado. Execute: pip install pdfplumber")
        return chunks

    try:
        with pdfplumber.open(str(path)) as pdf:
            logger.debug(f"PDF aberto: {path.name} ({len(pdf.pages)} páginas)")

            for i, page in enumerate(pdf.pages, start=1):
                raw = page.extract_text(x_tolerance=3, y_tolerance=3) or ""
                cleaned = clean_text(raw)

                if cleaned:
                    chunks.append(
                        DocumentChunk(
                            source_file=str(path),
                            page=i,
                            text=cleaned,
                            extraction_method="pdfplumber",
                        )
                    )
                else:
                    logger.debug(f"  Página {i}: sem texto extraído.")

    except Exception as e:
        logger.error(f"pdfplumber falhou em {path.name}: {e}")

    return chunks


def extract_pdf_tables(path: Path) -> list[ExtractedTable]:
    """Extrai tabelas de PDF usando pdfplumber."""
    tables: list[ExtractedTable] = []

    try:
        import pdfplumber
    except ImportError:
        return tables

    try:
        with pdfplumber.open(str(path)) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                page_tables = page.extract_tables() or []

                for raw_table in page_tables:
                    if not raw_table or len(raw_table) < 2:
                        continue

                    # Limpa células None
                    cleaned_table = [
                        [clean_text(str(cell)) if cell is not None else "" for cell in row]
                        for row in raw_table
                    ]

                    headers = cleaned_table[0]
                    rows = cleaned_table[1:]

                    # Ignora tabelas com cabeçalhos todos vazios
                    if all(h == "" for h in headers):
                        continue

                    tables.append(
                        ExtractedTable(
                            source_file=str(path),
                            page=i,
                            headers=headers,
                            rows=rows,
                        )
                    )

                    logger.debug(
                        f"  Tabela encontrada na p.{i}: "
                        f"{len(headers)} colunas, {len(rows)} linhas."
                    )

    except Exception as e:
        logger.error(f"Extração de tabelas falhou em {path.name}: {e}")

    return tables
