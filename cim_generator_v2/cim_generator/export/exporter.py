"""
export/exporter.py — Etapa 7: Exportação do relatório final.

Suporta saída em: Markdown (.md), Word (.docx), PDF (.pdf via weasyprint ou pandoc).
"""

import subprocess
from pathlib import Path

from config import LOGS_DIR, OUTPUT_DIR
from utils.logger import get_logger
from utils.models import GeneratedReport

logger = get_logger("exporter", LOGS_DIR)


def export(
    report: GeneratedReport,
    base_name: str = "cim_report",
    formats: list[str] | None = None,
    output_dir: Path | None = None,
) -> dict[str, Path]:
    """
    Exporta o relatório nos formatos especificados.
    
    formats: lista de ["md", "docx", "pdf"] — padrão: ["md"]
    Retorna dict de {formato: caminho_do_arquivo}.
    """
    if formats is None:
        formats = ["md"]

    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    exported: dict[str, Path] = {}

    for fmt in formats:
        try:
            if fmt == "md":
                path = _export_markdown(report, base_name, out_dir)
            elif fmt == "docx":
                path = _export_docx(report, base_name, out_dir)
            elif fmt == "pdf":
                path = _export_pdf(report, base_name, out_dir)
            else:
                logger.warning(f"Formato não suportado: '{fmt}'. Ignorando.")
                continue

            exported[fmt] = path
            logger.info(f"Exportado [{fmt.upper()}]: {path}")

        except Exception as e:
            logger.error(f"Falha ao exportar '{fmt}': {e}")

    return exported


def _export_markdown(report: GeneratedReport, base_name: str, out_dir: Path) -> Path:
    path = out_dir / f"{base_name}.md"
    path.write_text(report.markdown, encoding="utf-8")
    return path


def _export_docx(report: GeneratedReport, base_name: str, out_dir: Path) -> Path:
    """
    Converte Markdown → DOCX.
    Tenta pandoc primeiro (melhor resultado), depois python-docx como fallback.
    """
    md_path = out_dir / f"{base_name}_temp.md"
    md_path.write_text(report.markdown, encoding="utf-8")
    docx_path = out_dir / f"{base_name}.docx"

    # Tenta pandoc
    if _pandoc_available():
        try:
            subprocess.run(
                [
                    "pandoc",
                    str(md_path),
                    "-o", str(docx_path),
                    "--from", "markdown",
                    "--to", "docx",
                    "--highlight-style", "tango",
                ],
                check=True,
                capture_output=True,
            )
            md_path.unlink(missing_ok=True)
            return docx_path
        except subprocess.CalledProcessError as e:
            logger.warning(f"pandoc falhou: {e.stderr.decode()}. Tentando python-docx.")

    # Fallback: python-docx básico
    docx_path = _markdown_to_docx_pythonic(report.markdown, docx_path)
    md_path.unlink(missing_ok=True)
    return docx_path


def _export_pdf(report: GeneratedReport, base_name: str, out_dir: Path) -> Path:
    """
    Converte Markdown → PDF via pandoc (se disponível) ou weasyprint.
    """
    md_path = out_dir / f"{base_name}_temp.md"
    md_path.write_text(report.markdown, encoding="utf-8")
    pdf_path = out_dir / f"{base_name}.pdf"

    if _pandoc_available():
        try:
            subprocess.run(
                [
                    "pandoc",
                    str(md_path),
                    "-o", str(pdf_path),
                    "--from", "markdown",
                    "--pdf-engine", "xelatex",
                    "-V", "geometry:margin=2cm",
                    "-V", "lang:pt-BR",
                ],
                check=True,
                capture_output=True,
            )
            md_path.unlink(missing_ok=True)
            return pdf_path
        except subprocess.CalledProcessError as e:
            logger.warning(f"pandoc PDF falhou: {e.stderr.decode()}. Tentando weasyprint.")

    # Fallback: weasyprint
    try:
        from weasyprint import HTML
        import markdown as md_lib

        html_content = md_lib.markdown(
            report.markdown, extensions=["tables", "fenced_code"]
        )
        full_html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<style>
  body {{ font-family: Arial, sans-serif; margin: 2cm; font-size: 11pt; line-height: 1.5; }}
  h1 {{ color: #1e3a5f; border-bottom: 2px solid #1d4ed8; padding-bottom: 8px; }}
  h2 {{ color: #1e3a5f; border-bottom: 1px solid #d1d5db; padding-bottom: 4px; }}
  h3 {{ color: #374151; }}
  table {{ border-collapse: collapse; width: 100%; margin: 16px 0; }}
  th {{ background: #1e3a5f; color: white; padding: 8px; text-align: left; }}
  td {{ padding: 6px 8px; border: 1px solid #d1d5db; }}
  tr:nth-child(even) {{ background: #f3f4f6; }}
  blockquote {{ background: #fef3c7; border-left: 4px solid #f59e0b; padding: 8px 16px; }}
  code {{ background: #f3f4f6; padding: 2px 4px; border-radius: 3px; }}
</style>
</head>
<body>{html_content}</body>
</html>"""

        HTML(string=full_html).write_pdf(str(pdf_path))
        md_path.unlink(missing_ok=True)
        return pdf_path

    except ImportError:
        raise ImportError(
            "Nem pandoc nem weasyprint disponíveis para gerar PDF. "
            "Instale: pip install weasyprint markdown"
        )


def _markdown_to_docx_pythonic(markdown_text: str, output_path: Path) -> Path:
    """Fallback minimalista: cria DOCX linha a linha sem pandoc."""
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        doc = Document()

        for line in markdown_text.split("\n"):
            if line.startswith("# "):
                p = doc.add_heading(line[2:], level=1)
            elif line.startswith("## "):
                p = doc.add_heading(line[3:], level=2)
            elif line.startswith("### "):
                p = doc.add_heading(line[4:], level=3)
            elif line.startswith("- ") or line.startswith("* "):
                doc.add_paragraph(line[2:], style="List Bullet")
            elif line.startswith("|"):
                # Tabela Markdown — converte para parágrafo simples
                doc.add_paragraph(line)
            elif line.strip():
                doc.add_paragraph(line)
            else:
                doc.add_paragraph("")

        doc.save(str(output_path))
        return output_path

    except ImportError:
        raise ImportError(
            "python-docx não instalado. Execute: pip install python-docx"
        )


def _pandoc_available() -> bool:
    """Verifica se pandoc está disponível no sistema."""
    try:
        result = subprocess.run(
            ["pandoc", "--version"], capture_output=True, timeout=5
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
