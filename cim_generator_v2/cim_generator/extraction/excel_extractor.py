"""
extraction/excel_extractor.py — Extração de dados de planilhas Excel (.xlsx, .xls, .csv).

Estratégia:
  - Lê todas as abas da planilha
  - Detecta automaticamente abas financeiras por nome ou conteúdo
  - Converte cada aba em ExtractedTable
  - Gera também um resumo textual para o classificador
"""

from pathlib import Path
from typing import Optional

from config import LOGS_DIR
from utils.logger import get_logger
from utils.models import DocumentChunk, ExtractedTable
from utils.text_utils import clean_text

logger = get_logger("excel_extractor", LOGS_DIR)

# Nomes de aba que indicam conteúdo financeiro relevante
_FINANCIAL_SHEET_HINTS = [
    "dre", "p&l", "income", "resultado", "receita", "revenue",
    "balance", "balanço", "balanco", "bp", "bs",
    "cash", "caixa", "fluxo", "cashflow",
    "ebitda", "kpi", "financeiro", "financial",
    "sumário", "summary", "consolidado",
]


def extract_excel(path: Path) -> tuple[list[DocumentChunk], list[ExtractedTable]]:
    """
    Extrai chunks de texto e tabelas de um arquivo Excel.
    Retorna (chunks, tables).
    """
    chunks: list[DocumentChunk] = []
    tables: list[ExtractedTable] = []

    try:
        import openpyxl
    except ImportError:
        logger.error(
            "openpyxl não instalado. Execute: pip install openpyxl"
        )
        return chunks, tables

    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        logger.info(f"Excel aberto: {path.name} | {len(wb.sheetnames)} abas")

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            priority = _sheet_priority(sheet_name)

            rows_data = _read_sheet(ws)
            if not rows_data:
                continue

            # Separa headers (primeira linha não vazia) das demais
            headers, data_rows = _split_headers(rows_data)

            if headers:
                table = ExtractedTable(
                    source_file=str(path),
                    page=wb.sheetnames.index(sheet_name) + 1,
                    headers=headers,
                    rows=data_rows,
                    raw_text=f"Aba: {sheet_name}",
                )
                tables.append(table)
                logger.debug(
                    f"  Aba '{sheet_name}': {len(headers)} colunas, "
                    f"{len(data_rows)} linhas (prioridade={priority})"
                )

            # Gera texto narrativo da aba para o classificador
            text_repr = _sheet_to_text(sheet_name, headers, data_rows)
            if text_repr:
                chunks.append(
                    DocumentChunk(
                        source_file=str(path),
                        page=wb.sheetnames.index(sheet_name) + 1,
                        text=text_repr,
                        extraction_method="excel",
                    )
                )

        wb.close()

    except Exception as e:
        logger.error(f"Erro ao extrair Excel {path.name}: {e}")

    return chunks, tables


def _read_sheet(ws) -> list[list[str]]:
    """Lê todas as células de uma aba e retorna como lista de listas de strings."""
    rows = []
    for row in ws.iter_rows(values_only=True):
        str_row = [
            clean_text(str(cell)) if cell is not None else ""
            for cell in row
        ]
        # Ignora linhas completamente vazias
        if any(c.strip() for c in str_row):
            rows.append(str_row)
    return rows


def _split_headers(rows: list[list[str]]) -> tuple[list[str], list[list[str]]]:
    """
    Detecta a linha de cabeçalho (primeira linha com maioria de texto não-numérico).
    """
    if not rows:
        return [], []

    for i, row in enumerate(rows[:5]):  # verifica apenas as primeiras 5 linhas
        non_empty = [c for c in row if c.strip()]
        if not non_empty:
            continue

        # Heurística: cabeçalho tem < 50% de células puramente numéricas
        numeric_count = sum(1 for c in non_empty if _is_numeric(c))
        if numeric_count / len(non_empty) < 0.5:
            return row, rows[i + 1 :]

    # Fallback: primeira linha como header
    return rows[0], rows[1:]


def _is_numeric(value: str) -> bool:
    """Verifica se uma string representa um valor numérico ou monetário."""
    cleaned = value.replace(",", "").replace(".", "").replace("-", "").replace("(", "").replace(")", "").replace("R$", "").replace("$", "").strip()
    return cleaned.replace(" ", "").isdigit()


def _sheet_priority(name: str) -> int:
    """Retorna prioridade de uma aba (maior = mais relevante financeiramente)."""
    name_lower = name.lower()
    for i, hint in enumerate(_FINANCIAL_SHEET_HINTS):
        if hint in name_lower:
            return len(_FINANCIAL_SHEET_HINTS) - i
    return 0


def _sheet_to_text(name: str, headers: list[str], rows: list[list[str]]) -> str:
    """Gera representação textual de uma aba para o classificador."""
    if not headers:
        return ""

    lines = [f"Planilha: {name}"]
    lines.append(" | ".join(str(h) for h in headers if h))

    # Inclui apenas as primeiras 20 linhas para não sobrecarregar o contexto
    for row in rows[:20]:
        line = " | ".join(str(c) for c in row if c)
        if line.strip():
            lines.append(line)

    if len(rows) > 20:
        lines.append(f"... ({len(rows) - 20} linhas adicionais omitidas)")

    return "\n".join(lines)
