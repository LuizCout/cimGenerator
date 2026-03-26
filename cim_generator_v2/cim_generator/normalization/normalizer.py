"""
normalization/normalizer.py — Etapa 3: Normalização.

Recebe lista de IngestedDocument e devolve um NormalizedData único,
com texto concatenado limpo e tabelas convertidas para Markdown.
"""

from config import LOGS_DIR, MAX_CHARS_PER_SECTION
from utils.logger import get_logger
from utils.models import IngestedDocument, NormalizedData
from utils.text_utils import clean_text, table_to_markdown, truncate

logger = get_logger("normalizer", LOGS_DIR)


def normalize(documents: list[IngestedDocument]) -> NormalizedData:
    """
    Combina chunks e tabelas de múltiplos documentos em uma estrutura unificada.
    """
    all_text_parts: list[str] = []
    all_tables_md: list[str] = []
    source_files: list[str] = []
    total_pages = 0
    warnings: list[str] = []

    for doc in documents:
        source_files.append(doc.file_path)

        # Erros de extração viram warnings no relatório
        for err in doc.errors:
            warnings.append(f"[{doc.file_path}] {err}")

        # Texto: ordena por página e concatena
        sorted_chunks = sorted(doc.chunks, key=lambda c: c.page)
        if sorted_chunks:
            total_pages += max(c.page for c in sorted_chunks)
            doc_text = "\n\n".join(c.text for c in sorted_chunks)
            doc_text = clean_text(doc_text)
            if doc_text:
                all_text_parts.append(f"## Fonte: {doc.file_path}\n\n{doc_text}")
                logger.debug(f"  {doc.file_path}: {len(doc_text)} chars de texto")

        # Tabelas: converte para Markdown
        for tbl in doc.tables:
            if not tbl.headers:
                continue
            md = table_to_markdown(tbl.headers, tbl.rows)
            if md:
                label = f"**Tabela (p.{tbl.page} | {doc.file_path}):**\n\n{md}"
                all_tables_md.append(label)

    full_text = "\n\n---\n\n".join(all_text_parts)

    # Aviso se não há conteúdo útil
    if not full_text and not all_tables_md:
        warnings.append(
            "Nenhum conteúdo textual extraído. "
            "Verifique se os arquivos estão acessíveis e não corrompidos."
        )
        logger.warning("Normalização resultou em texto vazio.")

    logger.info(
        f"Normalização concluída: {len(full_text):,} chars | "
        f"{len(all_tables_md)} tabelas | {len(warnings)} avisos"
    )

    return NormalizedData(
        full_text=full_text,
        tables_markdown=all_tables_md,
        source_files=source_files,
        page_count=total_pages,
        extraction_warnings=warnings,
    )
