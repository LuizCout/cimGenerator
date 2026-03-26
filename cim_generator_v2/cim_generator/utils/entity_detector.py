"""
utils/entity_detector.py — Detecção automática do nome da empresa nos documentos.

Usa heurísticas simples (sem LLM) para identificar o nome da empresa
a partir do texto extraído. Prioriza padrões explícitos (razão social,
CNPJ, cabeçalhos de demonstrações financeiras) antes de tentar NLP básico.
"""

import re
from config import LOGS_DIR, NOT_AVAILABLE
from utils.logger import get_logger

logger = get_logger("entity_detector", LOGS_DIR)

# Padrões que precedem o nome da empresa
_LABEL_PATTERNS = [
    r"(?:raz[aã]o\s+social|empresa|company|companhia|emitente|issuer)[:\s]+([A-ZÁÉÍÓÚÂÊÎÔÛÃẼĨÕŨÇÑ][^\n,;\.]{3,80})",
    r"([A-ZÁÉÍÓÚÂÊÎÔÛÃẼĨÕŨÇÑ][A-Za-záéíóúâêîôûãẽĩõũçñ\s&\.,]+(?:S\.?A\.?|Ltda\.?|LLC|Inc\.?|Corp\.?|S\.?L\.?|GmbH|BV|NV|PLC|AG|SA de CV))",
    r"^([A-ZÁÉÍÓÚÂÊÎÔÛÃẼĨÕŨÇÑ][A-Za-záéíóúâêîôûãẽĩõũçñ\s]{4,50})\s*(?:Inc|Corp|Ltda|S\.A\.)",
    # Cabeçalhos de demonstrações financeiras
    r"^([A-ZÁÉÍÓÚÂÊÎÔÛÃẼĨÕŨÇÑ][^\n]{4,60})\s*\n(?:demonstra|consolidated|balance|income|condensed)",
]

# Sufixos jurídicos — presença aumenta a confiança
_LEGAL_SUFFIXES = re.compile(
    r"\b(S\.?A\.?|Ltda\.?|LLC|Inc\.?|Corp\.?|S\.?L\.?|GmbH|BV|NV|PLC|AG|SA de CV|"
    r"Eireli|ME|EPP|LTDA|S\.A|S/A)\b",
    re.IGNORECASE,
)


def detect_company_name(full_text: str, fallback: str = NOT_AVAILABLE) -> str:
    """
    Tenta detectar o nome da empresa no texto extraído.
    Retorna o melhor candidato encontrado ou fallback.
    """
    if not full_text.strip():
        return fallback

    candidates: list[tuple[str, int]] = []  # (nome, score)

    # 1. Padrões com label explícita (maior confiança)
    for pattern in _LABEL_PATTERNS:
        for match in re.finditer(pattern, full_text[:3000], re.IGNORECASE | re.MULTILINE):
            name = _clean_candidate(match.group(1))
            if name:
                score = _score_candidate(name)
                candidates.append((name, score + 10))  # bonus por ter label

    # 2. Qualquer menção a nome com sufixo jurídico no início do texto
    for match in _LEGAL_SUFFIXES.finditer(full_text[:2000]):
        # Pega o contexto antes do sufixo
        start = max(0, match.start() - 60)
        context = full_text[start : match.end()]
        name_match = re.search(
            r"([A-ZÁÉÍÓÚÂÊÎÔÛÃẼĨÕŨÇÑ][A-Za-záéíóúâêîôûãẽĩõũçñ\s&\.,]{3,}?)\s*$",
            context,
        )
        if name_match:
            name = _clean_candidate(name_match.group(1) + " " + match.group(0))
            if name:
                candidates.append((name, _score_candidate(name) + 5))

    if not candidates:
        logger.debug("Nenhum candidato de nome de empresa encontrado.")
        return fallback

    # Escolhe o candidato de maior score
    candidates.sort(key=lambda x: x[1], reverse=True)
    best_name, best_score = candidates[0]

    logger.info(f"Empresa detectada: '{best_name}' (score={best_score})")
    return best_name


def _clean_candidate(raw: str) -> str:
    """Limpa e normaliza um candidato de nome."""
    name = raw.strip()
    # Remove prefixos indesejados
    name = re.sub(r"^(?:a\s+|the\s+|empresa\s+)", "", name, flags=re.IGNORECASE)
    # Remove pontuação final
    name = name.rstrip(".,;:")
    # Colapsa espaços
    name = re.sub(r"\s+", " ", name)
    # Rejeita se muito curto, muito longo, ou parece frase comum
    if len(name) < 4 or len(name) > 100:
        return ""
    if name.lower().startswith(("este ", "esta ", "para ", "com ", "das ", "dos ")):
        return ""
    return name


def _score_candidate(name: str) -> int:
    """Atribui score de confiança a um candidato."""
    score = 0

    # Tem sufixo jurídico
    if _LEGAL_SUFFIXES.search(name):
        score += 20

    # Começa com maiúscula
    if name[0].isupper():
        score += 5

    # Tamanho razoável (4-60 chars)
    if 4 <= len(name) <= 60:
        score += 5

    # Não tem números isolados (evita pegar valores financeiros)
    if not re.search(r"\b\d{4,}\b", name):
        score += 3

    # Tem pelo menos 2 palavras
    if len(name.split()) >= 2:
        score += 3

    return score
