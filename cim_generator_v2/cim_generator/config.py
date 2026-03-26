"""
config.py — Configurações globais do CIM Generator.
Trocar o provider de LLM: altere LLM_PROVIDER e o client em generation/llm_client.py
"""

from pathlib import Path
import os

# ── Diretórios ─────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
TEMPLATES_DIR = BASE_DIR / "templates"
LOGS_DIR = BASE_DIR / "logs"

for _dir in [OUTPUT_DIR, LOGS_DIR]:
    _dir.mkdir(exist_ok=True)

# ── LLM ────────────────────────────────────────────────────────────────────
LLM_PROVIDER = "anthropic"          # "anthropic" | "openai" | "ollama"
LLM_MODEL = "claude-sonnet-4-20250514"
LLM_MAX_TOKENS = 8000
LLM_TEMPERATURE = 0.1               # baixo → mais fidelidade, menos criatividade

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# ── Extração ────────────────────────────────────────────────────────────────
OCR_FALLBACK_THRESHOLD = 50         # chars/página abaixo disso → ativa OCR
OCR_LANGUAGE = "por+eng"            # idiomas do tesseract
MAX_CHARS_PER_SECTION = 12_000      # trunca seções muito longas antes de enviar ao LLM

# ── Relatório ───────────────────────────────────────────────────────────────
REPORT_LANGUAGE = "pt-BR"
NOT_AVAILABLE = "não informado"
REPORT_SECTIONS = [
    "executive_summary",
    "company_overview",
    "products_and_services",
    "revenue_model",
    "financial_performance",
    "balance_sheet",
    "cash_flow",
    "investment_highlights",
    "risks",
    "assumptions_and_gaps",
]
