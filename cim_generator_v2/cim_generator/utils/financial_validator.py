"""
utils/financial_validator.py — Validação cruzada de dados financeiros.

Detecta inconsistências entre DRE, Balanço Patrimonial e Fluxo de Caixa
extraídos dos documentos. Não bloqueia a geração — apenas sinaliza alertas
que aparecem na seção de Assunções e Lacunas do relatório final.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

from config import LOGS_DIR
from utils.logger import get_logger

logger = get_logger("financial_validator", LOGS_DIR)

# Tolerância para considerar dois valores "equivalentes" (5%)
TOLERANCE = 0.05


@dataclass
class FinancialFigures:
    """Números financeiros extraídos por regex do texto classificado."""
    # DRE
    revenue: Optional[float] = None
    gross_profit: Optional[float] = None
    gross_margin: Optional[float] = None
    ebitda: Optional[float] = None
    net_income: Optional[float] = None

    # Balanço
    total_assets: Optional[float] = None
    total_liabilities: Optional[float] = None
    equity: Optional[float] = None

    # Fluxo de Caixa
    operating_cash_flow: Optional[float] = None
    capex: Optional[float] = None


@dataclass
class ValidationResult:
    """Resultado da validação cruzada."""
    passed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    figures: FinancialFigures = field(default_factory=FinancialFigures)


def validate_financials(sections: dict[str, str]) -> ValidationResult:
    """
    Ponto de entrada principal.
    Recebe o dict sections do StructuredReport e retorna ValidationResult.
    """
    result = ValidationResult()

    financial_text = sections.get("financial_performance", "")
    balance_text = sections.get("balance_sheet", "")
    cashflow_text = sections.get("cash_flow", "")

    # Extrai números de cada seção
    figures = _extract_figures(financial_text, balance_text, cashflow_text)
    result.figures = figures

    # Executa checks
    _check_balance_equation(figures, result)
    _check_gross_margin(figures, result)
    _check_fcf_consistency(figures, result)
    _check_revenue_positive(figures, result)
    _check_assets_vs_equity(figures, result)

    logger.info(
        f"Validação financeira: {len(result.passed)} checks OK, "
        f"{len(result.warnings)} alertas"
    )
    for w in result.warnings:
        logger.warning(f"   {w}")

    return result


# ── Extração de valores numéricos ──────────────────────────────────────────

def _extract_figures(
    financial_text: str, balance_text: str, cashflow_text: str
) -> FinancialFigures:
    """Extrai valores numéricos relevantes dos textos de cada seção."""
    f = FinancialFigures()

    # Padrões de extração — captura valor após label conhecida
    # Suporta formatos: R$ 100 mi | R$ 100,5 mi | $100.5M | 100.5%
    patterns_financial = [
        ("revenue",     r"receita\s+(?:total|l[íi]quida|bruta)[^\d]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
        ("gross_profit",r"lucro\s+bruto[^\d]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
        ("gross_margin", r"margem\s+bruta[^\d]*?([\d\.,]+)\s*%"),
        ("ebitda",      r"ebitda[^\d]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
        ("net_income",  r"lucro\s+l[íi]quido[^\d\-\(]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
    ]
    patterns_balance = [
        ("total_assets",      r"total\s+(?:do\s+)?ativo[^\d]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
        ("total_liabilities", r"total\s+(?:do\s+)?passivo[^\d]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
        ("equity",            r"patrim[oô]nio\s+l[íi]quido[^\d\-\(]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
    ]
    patterns_cashflow = [
        ("operating_cash_flow", r"(?:caixa\s+gerado|gerado\s+por)\s+(?:por\s+)?(?:atividades\s+)?operacionais?[^\d]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
        ("capex",               r"capex[^\d]*?([\d\.,]+)\s*(?:mi|bi|M|B)?"),
    ]

    for attr, pattern in patterns_financial:
        val = _find_number(pattern, financial_text)
        if val is not None:
            setattr(f, attr, val)

    for attr, pattern in patterns_balance:
        val = _find_number(pattern, balance_text)
        if val is not None:
            setattr(f, attr, val)

    for attr, pattern in patterns_cashflow:
        val = _find_number(pattern, cashflow_text)
        if val is not None:
            setattr(f, attr, val)

    return f


def _find_number(pattern: str, text: str) -> Optional[float]:
    """Aplica regex e retorna o primeiro número como float, ou None."""
    if not text:
        return None
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    raw = match.group(1).replace(".", "").replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


# ── Checks de consistência ─────────────────────────────────────────────────

def _check_balance_equation(f: FinancialFigures, result: ValidationResult) -> None:
    """Ativo Total = Passivo Total + Patrimônio Líquido"""
    if f.total_assets is None or f.total_liabilities is None or f.equity is None:
        return

    expected = f.total_liabilities + f.equity
    diff_pct = abs(f.total_assets - expected) / max(f.total_assets, 1)

    if diff_pct <= TOLERANCE:
        result.passed.append(
            f"Equação contábil verificada: Ativo ({f.total_assets:.1f}) "
            f"≈ Passivo ({f.total_liabilities:.1f}) + PL ({f.equity:.1f})"
        )
    else:
        result.warnings.append(
            f"Inconsistência na equação contábil: Ativo ({f.total_assets:.1f}) "
            f"≠ Passivo ({f.total_liabilities:.1f}) + PL ({f.equity:.1f}). "
            f"Diferença: {diff_pct*100:.1f}%. Verifique os documentos de origem."
        )


def _check_gross_margin(f: FinancialFigures, result: ValidationResult) -> None:
    """Margem Bruta declarada ≈ Lucro Bruto / Receita"""
    if f.revenue is None or f.gross_profit is None or f.gross_margin is None:
        return
    if f.revenue == 0:
        return

    computed_margin = (f.gross_profit / f.revenue) * 100
    diff = abs(computed_margin - f.gross_margin)

    if diff <= 3.0:  # 3 pontos percentuais de tolerância
        result.passed.append(
            f"Margem bruta consistente: declarada {f.gross_margin:.1f}% "
            f"≈ calculada {computed_margin:.1f}%"
        )
    else:
        result.warnings.append(
            f"Margem bruta possivelmente inconsistente: "
            f"declarada {f.gross_margin:.1f}% vs. calculada "
            f"{computed_margin:.1f}% (Lucro Bruto {f.gross_profit:.1f} / "
            f"Receita {f.revenue:.1f}). Pode ser diferença de base (bruta vs. líquida)."
        )


def _check_fcf_consistency(f: FinancialFigures, result: ValidationResult) -> None:
    """FCF implícito = Caixa Operacional - CAPEX (não pode ser maior que Caixa Operacional)"""
    if f.operating_cash_flow is None or f.capex is None:
        return

    fcf = f.operating_cash_flow - f.capex
    if fcf <= f.operating_cash_flow:
        result.passed.append(
            f"FCF implícito consistente: {f.operating_cash_flow:.1f} "
            f"(operacional) - {f.capex:.1f} (CAPEX) = {fcf:.1f}"
        )
    else:
        result.warnings.append(
            f"FCF implícito maior que caixa operacional — verificar dados de CAPEX."
        )


def _check_revenue_positive(f: FinancialFigures, result: ValidationResult) -> None:
    """Receita deve ser positiva."""
    if f.revenue is None:
        return
    if f.revenue > 0:
        result.passed.append(f"Receita positiva detectada: {f.revenue:.1f}")
    else:
        result.warnings.append(
            f"Receita extraída com valor ≤ 0 ({f.revenue:.1f}). "
            "Verificar extração ou formato dos dados."
        )


def _check_assets_vs_equity(f: FinancialFigures, result: ValidationResult) -> None:
    """Ativo Total deve ser maior ou igual ao Patrimônio Líquido."""
    if f.total_assets is None or f.equity is None:
        return
    if f.total_assets >= f.equity:
        result.passed.append(
            f"Ativo Total ({f.total_assets:.1f}) ≥ PL ({f.equity:.1f}) — consistente."
        )
    else:
        result.warnings.append(
            f"Ativo Total ({f.total_assets:.1f}) < PL ({f.equity:.1f}). "
            "Situação incomum — verificar dados."
        )


def format_validation_summary(result: ValidationResult) -> str:
    """Formata o resultado da validação em Markdown para o relatório."""
    lines = ["### Validação Cruzada de Dados Financeiros", ""]

    if result.passed:
        lines.append("**Verificações aprovadas:**")
        for p in result.passed:
            lines.append(f"-  {p}")
        lines.append("")

    if result.warnings:
        lines.append("**Alertas de inconsistência detectados:**")
        for w in result.warnings:
            lines.append(f"-  {w}")
        lines.append("")

    if not result.passed and not result.warnings:
        lines.append(
            "_Dados financeiros insuficientes para validação cruzada automática._"
        )

    return "\n".join(lines)
