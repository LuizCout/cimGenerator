"""
utils/models.py — Modelos de dados tipados que circulam entre os módulos.
Usar dataclasses simples mantém zero dependência extra.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExtractedTable:
    """Tabela extraída de um documento."""
    source_file: str
    page: int
    headers: list[str]
    rows: list[list[str]]
    raw_text: str = ""  # representação textual original, se disponível


@dataclass
class DocumentChunk:
    """Trecho de texto extraído de um documento."""
    source_file: str
    page: int
    text: str
    extraction_method: str  # "pdfplumber" | "ocr" | "plain_text" | "docx"


@dataclass
class IngestedDocument:
    """Saída completa da etapa de ingestão para um arquivo."""
    file_path: str
    file_type: str          # "pdf" | "txt" | "docx" | "csv" | "image"
    chunks: list[DocumentChunk] = field(default_factory=list)
    tables: list[ExtractedTable] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


@dataclass
class NormalizedData:
    """Dados normalizados e prontos para classificação."""
    full_text: str                          # texto completo concatenado
    tables_markdown: list[str]              # tabelas convertidas para Markdown
    source_files: list[str]
    page_count: int
    extraction_warnings: list[str] = field(default_factory=list)


@dataclass
class ClassifiedSections:
    """Seções do documento mapeadas por tema."""
    executive_summary: str = ""
    company_overview: str = ""
    products_and_services: str = ""
    revenue_model: str = ""
    financial_performance: str = ""
    balance_sheet: str = ""
    cash_flow: str = ""
    investment_highlights: str = ""
    risks: str = ""
    tables_by_section: dict[str, list[str]] = field(default_factory=dict)
    unclassified: str = ""


@dataclass
class StructuredReport:
    """JSON estruturado que vai para o LLM gerar o relatório final."""
    company_name: str
    report_date: str
    sections: dict[str, str]          # section_name → conteúdo extraído
    tables: dict[str, list[str]]      # section_name → lista de tabelas MD
    gaps: list[str]                    # seções sem dados detectadas
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class GeneratedReport:
    """Relatório final gerado pelo LLM."""
    markdown: str
    section_titles: list[str]
    model_used: str
    token_usage: dict[str, int]
    warnings: list[str] = field(default_factory=list)
