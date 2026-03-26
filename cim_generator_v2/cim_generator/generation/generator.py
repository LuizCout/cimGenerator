"""
generation/generator.py — Etapa 6 (parte 2): Geração do relatório com LLM.

Estratégia: gera o relatório inteiro em uma única chamada ao LLM,
enviando o JSON estruturado como contexto. Isso é mais eficiente e
garante coerência entre seções.

Fallback: geração seção por seção (útil para modelos com contexto menor).
"""

import json
from datetime import datetime

from config import LOGS_DIR, NOT_AVAILABLE, REPORT_SECTIONS
from generation.llm_client import LLMClient
from generation.prompts import (
    SECTION_LABELS,
    SYSTEM_PROMPT,
    build_full_report_prompt,
    build_section_prompt,
)
from generation.report_builder import report_to_json
from utils.logger import get_logger
from utils.models import GeneratedReport, StructuredReport

logger = get_logger("generator", LOGS_DIR)


def generate_report(
    structured: StructuredReport,
    client: LLMClient | None = None,
    strategy: str = "full",  # "full" | "section_by_section"
) -> GeneratedReport:
    """
    Gera o CIM final usando o LLM.
    
    strategy="full"            → Uma chamada, relatório completo (recomendado)
    strategy="section_by_section" → Chamada por seção (fallback para contextos menores)
    """
    if client is None:
        client = LLMClient()

    if strategy == "full":
        return _generate_full(structured, client)
    elif strategy == "section_by_section":
        return _generate_section_by_section(structured, client)
    else:
        raise ValueError(f"Estratégia inválida: {strategy}. Use 'full' ou 'section_by_section'")


def _generate_full(structured: StructuredReport, client: LLMClient) -> GeneratedReport:
    """Gera o relatório inteiro em uma única chamada ao LLM."""
    logger.info("Gerando relatório completo (estratégia: full)...")

    structured_json = report_to_json(structured)
    user_prompt = build_full_report_prompt(structured_json, structured.company_name)

    try:
        markdown, usage = client.call(SYSTEM_PROMPT, user_prompt)
    except Exception as e:
        logger.error(f"LLM falhou na estratégia 'full': {e}. Tentando 'section_by_section'...")
        return _generate_section_by_section(structured, client)

    # Adiciona cabeçalho padrão
    header = _build_header(structured)
    full_markdown = header + "\n\n" + markdown

    return GeneratedReport(
        markdown=full_markdown,
        section_titles=list(SECTION_LABELS.values()),
        model_used=client.model,
        token_usage=usage,
        warnings=_extract_warnings(structured),
    )


def _generate_section_by_section(
    structured: StructuredReport, client: LLMClient
) -> GeneratedReport:
    """Gera o relatório seção por seção — fallback para modelos com contexto menor."""
    logger.info("Gerando relatório seção por seção...")

    section_parts: list[str] = []
    total_usage = {"input_tokens": 0, "output_tokens": 0}
    warnings = _extract_warnings(structured)

    sections_to_generate = [s for s in REPORT_SECTIONS if s != "assumptions_and_gaps"]

    for section_name in sections_to_generate:
        label = SECTION_LABELS.get(section_name, section_name)
        content = structured.sections.get(section_name, NOT_AVAILABLE)
        tables = structured.tables.get(section_name, [])

        logger.info(f"  Gerando seção: {label}")

        try:
            user_prompt = build_section_prompt(
                section_name=section_name,
                section_label=label,
                content=content,
                tables=tables,
                company_name=structured.company_name,
            )
            section_md, usage = client.call(SYSTEM_PROMPT, user_prompt)

            total_usage["input_tokens"] += usage.get("input_tokens", 0)
            total_usage["output_tokens"] += usage.get("output_tokens", 0)
            section_parts.append(section_md.strip())

        except Exception as e:
            logger.error(f"  Falha na seção '{label}': {e}")
            section_parts.append(f"## {label}\n\n> ⚠️ Erro ao gerar esta seção: {e}")
            warnings.append(f"Seção '{label}' não pôde ser gerada: {e}")

    # Gera seção de lacunas automaticamente
    gaps_section = _build_gaps_section(structured)
    section_parts.append(gaps_section)

    header = _build_header(structured)
    full_markdown = header + "\n\n" + "\n\n---\n\n".join(section_parts)

    return GeneratedReport(
        markdown=full_markdown,
        section_titles=list(SECTION_LABELS.values()),
        model_used=client.model,
        token_usage=total_usage,
        warnings=warnings,
    )


def _build_header(structured: StructuredReport) -> str:
    """Gera o cabeçalho padrão do CIM em Markdown."""
    sources = ", ".join(structured.metadata.get("source_files", ["não informado"]))
    return f"""# Confidential Information Memorandum

**Empresa:** {structured.company_name}
**Data do Relatório:** {structured.report_date}
**Fontes:** {sources}

> ⚠️ **ESTRITAMENTE CONFIDENCIAL** — Este documento contém informações sensíveis destinadas exclusivamente ao destinatário indicado. Reprodução ou distribuição não autorizada é proibida.

---"""


def _build_gaps_section(structured: StructuredReport) -> str:
    """Gera automaticamente a seção de lacunas e premissas."""
    label = SECTION_LABELS["assumptions_and_gaps"]
    lines = [f"## {label}", ""]

    # Seções sem dados
    missing_sections = [
        s for s in REPORT_SECTIONS
        if s != "assumptions_and_gaps"
        and structured.sections.get(s) == NOT_AVAILABLE
    ]

    if missing_sections:
        lines.append("### Seções sem dados disponíveis nos documentos de entrada")
        lines.append("")
        for s in missing_sections:
            lines.append(f"- **{SECTION_LABELS.get(s, s)}**: {NOT_AVAILABLE}")
        lines.append("")

    # Avisos de extração
    extraction_warnings = [
        g for g in structured.gaps if g.startswith("[aviso de extração]")
    ]
    if extraction_warnings:
        lines.append("### Avisos de extração")
        lines.append("")
        for w in extraction_warnings:
            lines.append(f"- {w.replace('[aviso de extração] ', '')}")
        lines.append("")

    # Premissas gerais
    lines += [
        "### Premissas gerais",
        "",
        "- Todas as informações foram extraídas exclusivamente dos documentos fornecidos.",
        "- Nenhum dado foi inventado, interpolado ou extrapolado pelo sistema.",
        "- Campos marcados como 'não informado' indicam ausência nos documentos originais.",
        f"- Relatório gerado automaticamente em {structured.report_date}.",
        f"- Total de páginas processadas: {structured.metadata.get('page_count', 'não informado')}.",
        f"- Total de caracteres extraídos: {structured.metadata.get('total_chars', 0):,}.",
    ]

    return "\n".join(lines)


def _extract_warnings(structured: StructuredReport) -> list[str]:
    """Extrai avisos do StructuredReport para o GeneratedReport."""
    return [g for g in structured.gaps if not g.startswith("[aviso de extração]")]
