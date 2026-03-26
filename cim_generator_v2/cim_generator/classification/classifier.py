"""
classification/classifier.py — Etapa 4: Classificação de seções.

Usa heurísticas de palavras-chave para mapear trechos de texto
para as seções do CIM. Não depende de LLM — é rápido e determinístico.
O LLM recebe dados já pré-classificados para contexto mais preciso.
"""

import re
from config import LOGS_DIR, NOT_AVAILABLE
from utils.logger import get_logger
from utils.models import ClassifiedSections, NormalizedData

logger = get_logger("classifier", LOGS_DIR)

# ── Mapa de palavras-chave por seção ────────────────────────────────────────
# Quanto mais específico o padrão, menos falsos positivos.
SECTION_KEYWORDS: dict[str, list[str]] = {
    "executive_summary": [
        r"sumário executivo", r"executive summary", r"resumo executivo",
        r"visão geral executiva", r"highlights?",
    ],
    "company_overview": [
        r"visão geral da empresa", r"sobre a empresa", r"about the company",
        r"histórico", r"fundada em", r"founded in", r"missão", r"mission",
        r"negócio", r"business overview", r"apresentação",
    ],
    "products_and_services": [
        r"produtos e serviços", r"products? and services?", r"portfólio",
        r"portfolio", r"solução", r"plataforma", r"serviços prestados",
        r"oferta", r"offering",
    ],
    "revenue_model": [
        r"modelo de receita", r"revenue model", r"monetização",
        r"monetization", r"precificação", r"pricing", r"assinatura",
        r"subscription", r"comissão", r"saas", r"licença",
    ],
    "financial_performance": [
        r"desempenho financeiro", r"financial performance", r"resultado",
        r"income statement", r"demonstração de resultado", r"dre",
        r"receita total", r"net sales", r"total net sales", r"revenue",
        r"lucro líquido", r"net income", r"ebitda", r"margem",
        r"gross margin", r"operating income",
    ],
    "balance_sheet": [
        r"balanço patrimonial", r"balance sheet", r"ativo", r"passivo",
        r"patrimônio líquido", r"shareholders'? equity", r"total assets",
        r"total liabilities", r"contas a pagar", r"contas a receber",
        r"accounts payable", r"accounts receivable", r"inventories",
    ],
    "cash_flow": [
        r"fluxo de caixa", r"cash flow", r"cash flows?", r"atividades operacionais",
        r"operating activities", r"investing activities", r"financing activities",
        r"capex", r"free cash flow", r"recompra", r"repurchases?", r"dividendos",
    ],
    "investment_highlights": [
        r"destaques de investimento", r"investment highlights?",
        r"pontos fortes", r"vantagem competitiva", r"competitive advantage",
        r"tese de investimento", r"investment thesis", r"oportunidade",
    ],
    "risks": [
        r"riscos", r"risk factors?", r"considerações", r"fatores de risco",
        r"ameaças", r"threats?", r"exposição", r"contingênci",
    ],
}


def classify(data: NormalizedData) -> ClassifiedSections:
    """
    Divide o texto completo em blocos e classifica cada bloco
    pela melhor seção correspondente.
    """
    sections = ClassifiedSections()
    section_buckets: dict[str, list[str]] = {k: [] for k in SECTION_KEYWORDS}
    unclassified_blocks: list[str] = []

    # Divide o texto em blocos por parágrafo duplo
    blocks = re.split(r"\n{2,}", data.full_text)
    logger.debug(f"Classificando {len(blocks)} blocos de texto.")

    for block in blocks:
        block = block.strip()
        if len(block) < 20:  # ignora fragmentos muito curtos
            continue

        best_section = _classify_block(block)
        if best_section:
            section_buckets[best_section].append(block)
        else:
            unclassified_blocks.append(block)

    # Junta blocos de cada seção
    for section, blocks in section_buckets.items():
        content = "\n\n".join(blocks).strip()
        if content:
            setattr(sections, section, content)

    sections.unclassified = "\n\n".join(unclassified_blocks).strip()

    # Classifica tabelas Markdown nas seções
    for md_table in data.tables_markdown:
        best = _classify_block(md_table) or "financial_performance"
        sections.tables_by_section.setdefault(best, []).append(md_table)

    _log_classification_summary(sections)
    return sections


def _classify_block(text: str) -> str | None:
    """Retorna a seção com mais matches de palavras-chave, ou None."""
    text_lower = text.lower()
    scores: dict[str, int] = {}

    for section, patterns in SECTION_KEYWORDS.items():
        score = sum(
            len(re.findall(p, text_lower, re.IGNORECASE)) for p in patterns
        )
        if score > 0:
            scores[section] = score

    if not scores:
        return None

    return max(scores, key=lambda k: scores[k])


def _log_classification_summary(sections: ClassifiedSections) -> None:
    """Loga um resumo do que foi classificado vs. não classificado."""
    classified = [
        s for s in SECTION_KEYWORDS
        if getattr(sections, s, "")
    ]
    missing = [
        s for s in SECTION_KEYWORDS
        if not getattr(sections, s, "")
    ]

    logger.info(
        f"Classificação: {len(classified)} seções com conteúdo, "
        f"{len(missing)} sem conteúdo detectado."
    )
    if missing:
        logger.info(f"  Seções vazias: {', '.join(missing)}")
    if sections.unclassified:
        logger.debug(
            f"  Texto não classificado: {len(sections.unclassified)} chars"
        )
