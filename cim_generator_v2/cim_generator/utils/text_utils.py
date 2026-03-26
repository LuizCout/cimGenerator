"""
utils/text_utils.py — Funções utilitárias para limpeza e manipulação de texto.
"""

import re
import unicodedata


def clean_text(text: str) -> str:
    """Remove artefatos de extração PDF: espaços extras, hífens de quebra de linha, etc."""
    if not text:
        return ""

    # Normaliza unicode
    text = unicodedata.normalize("NFKC", text)

    # Junta hifenização de fim de linha
    text = re.sub(r"-\n(\w)", r"\1", text)

    # Colapsa espaços e tabs, mas preserva quebras de parágrafo
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Remove caracteres de controle
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    return text.strip()


def truncate(text: str, max_chars: int, suffix: str = "…") -> str:
    """Trunca texto preservando palavras inteiras."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - len(suffix)].rsplit(" ", 1)[0] + suffix


def normalize_number(value: str) -> str:
    """Normaliza representações numéricas para comparação."""
    value = value.strip().replace(",", ".")
    value = re.sub(r"\s", "", value)
    return value


def extract_numbers(text: str) -> list[str]:
    """Extrai todos os valores numéricos (incluindo moeda) de um texto."""
    pattern = r"[\$R\€£¥]?\s?\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?(?:\s?(?:bi|mi|k|M|B|trilhões?|bilhões?|milhões?))?"
    return re.findall(pattern, text, re.IGNORECASE)


def table_to_markdown(headers: list[str], rows: list[list[str]]) -> str:
    """Converte lista de headers + rows para tabela Markdown."""
    if not headers:
        return ""

    col_widths = [
        max(len(str(h)), max((len(str(r[i])) for r in rows if i < len(r)), default=0))
        for i, h in enumerate(headers)
    ]

    def _row(cells: list[str]) -> str:
        padded = [str(c).ljust(col_widths[i]) for i, c in enumerate(cells)]
        return "| " + " | ".join(padded) + " |"

    separator = "| " + " | ".join("-" * w for w in col_widths) + " |"

    lines = [_row(headers), separator]
    for row in rows:
        # Garante que a row tem o mesmo número de colunas
        padded_row = list(row) + [""] * (len(headers) - len(row))
        lines.append(_row(padded_row[: len(headers)]))

    return "\n".join(lines)
