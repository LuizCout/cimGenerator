"""
extraction/ocr_extractor.py — OCR de fallback usando pytesseract + pdf2image.
Só é chamado quando a extração textual normal falha ou retorna poucos caracteres.
"""

from pathlib import Path

from config import LOGS_DIR, OCR_LANGUAGE
from utils.logger import get_logger
from utils.models import DocumentChunk
from utils.text_utils import clean_text

logger = get_logger("ocr_extractor", LOGS_DIR)


def extract_with_ocr(pdf_path: Path) -> list[DocumentChunk]:
    """Converte páginas PDF em imagens e aplica OCR."""
    chunks: list[DocumentChunk] = []

    try:
        from pdf2image import convert_from_path
        import pytesseract
    except ImportError as e:
        logger.warning(
            f"OCR não disponível (dependências ausentes: {e}). "
            "Instale: pip install pdf2image pytesseract"
        )
        return chunks

    try:
        images = convert_from_path(str(pdf_path), dpi=300)
        logger.info(f"OCR: processando {len(images)} páginas de {pdf_path.name}")

        for i, img in enumerate(images, start=1):
            text = pytesseract.image_to_string(img, lang=OCR_LANGUAGE)
            cleaned = clean_text(text)

            if cleaned:
                chunks.append(
                    DocumentChunk(
                        source_file=str(pdf_path),
                        page=i,
                        text=cleaned,
                        extraction_method="ocr",
                    )
                )

    except Exception as e:
        logger.error(f"OCR falhou em {pdf_path.name}: {e}")

    return chunks


def extract_image_with_ocr(image_path: Path) -> str:
    """Aplica OCR diretamente em um arquivo de imagem."""
    try:
        from PIL import Image
        import pytesseract

        img = Image.open(str(image_path))
        text = pytesseract.image_to_string(img, lang=OCR_LANGUAGE)
        return clean_text(text)

    except ImportError as e:
        logger.warning(f"OCR de imagem não disponível: {e}")
        return ""
    except Exception as e:
        logger.error(f"OCR falhou em {image_path.name}: {e}")
        return ""
