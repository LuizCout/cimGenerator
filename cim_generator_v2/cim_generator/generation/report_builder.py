"""
generation/report_builder.py — Etapa 5: Montagem do JSON estruturado.

Transforma ClassifiedSections → StructuredReport.
Esse JSON é o único input que o LLM recebe — nunca os documentos brutos.
"""

import json
from datetime import datetime

from config import LOGS_DIR, NOT_AVAILABLE, REPORT_SECTIONS, MAX_CHARS_PER_SECTION
from utils.logger import get_logger
from utils.models import ClassifiedSections, NormalizedData, StructuredReport
from utils.text_utils import truncate

logger = get_logger("report_builder", LOGS_DIR)


def build_structured_report(
    sections: ClassifiedSections,
    normalized: NormalizedData,
    company_name: str = "Não informado",
) -> StructuredReport:
    """
    Monta o StructuredReport a partir dos dados classificados.
    Detecta gaps (seções sem conteúdo) e documenta explicitamente.
    """
    sections_dict: dict[str, str] = {}
    tables_dict: dict[str, list[str]] = {}
    gaps: list[str] = []

    section_field_map = {
        "executive_summary": sections.executive_summary,
        "company_overview": sections.company_overview,
        "products_and_services": sections.products_and_services,
        "revenue_model": sections.revenue_model,
        "financial_performance": sections.financial_performance,
        "balance_sheet": sections.balance_sheet,
        "cash_flow": sections.cash_flow,
        "investment_highlights": sections.investment_highlights,
        "risks": sections.risks,
    }

    for section_name in REPORT_SECTIONS:
        if section_name == "assumptions_and_gaps":
            continue  # será gerado automaticamente

        content = section_field_map.get(section_name, "")

        if content:
            # Trunca seções muito grandes para não estourar o contexto do LLM
            sections_dict[section_name] = truncate(content, MAX_CHARS_PER_SECTION)
        else:
            sections_dict[section_name] = NOT_AVAILABLE
            gaps.append(section_name)

        # Tabelas associadas à seção
        section_tables = sections.tables_by_section.get(section_name, [])
        if section_tables:
            tables_dict[section_name] = section_tables

    # Adiciona texto não classificado a seção relevante como enriquecimento
    if sections.unclassified:
        sections_dict["unclassified_content"] = truncate(
            sections.unclassified, MAX_CHARS_PER_SECTION
        )

    # Adiciona avisos de extração como gaps
    for warning in normalized.extraction_warnings:
        gaps.append(f"[aviso de extração] {warning}")

    logger.info(
        f"Relatório estruturado montado: {len(sections_dict)} seções | "
        f"{len(gaps)} gaps | {sum(len(t) for t in tables_dict.values())} tabelas"
    )

    return StructuredReport(
        company_name=company_name,
        report_date=datetime.now().strftime("%d/%m/%Y"),
        sections=sections_dict,
        tables=tables_dict,
        gaps=gaps,
        metadata={
            "source_files": normalized.source_files,
            "page_count": normalized.page_count,
            "total_chars": len(normalized.full_text),
        },
    )


def report_to_json(report: StructuredReport, indent: int = 2) -> str:
    """Serializa o StructuredReport para JSON (útil para debug e auditoria)."""
    return json.dumps(
        {
            "company_name": report.company_name,
            "report_date": report.report_date,
            "sections": report.sections,
            "tables": report.tables,
            "gaps": report.gaps,
            "metadata": report.metadata,
        },
        ensure_ascii=False,
        indent=indent,
    )
