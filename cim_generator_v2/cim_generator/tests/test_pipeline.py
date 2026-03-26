"""
tests/test_pipeline.py — Testes unitários do CIM Generator.

Execução: python -m pytest tests/ -v
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path


# ── utils/text_utils ────────────────────────────────────────────────────────

class TestTextUtils:
    def test_clean_text_removes_extra_spaces(self):
        from utils.text_utils import clean_text
        assert clean_text("hello   world") == "hello world"

    def test_clean_text_joins_hyphenated_lines(self):
        from utils.text_utils import clean_text
        assert clean_text("rela-\ntório") == "relatório"

    def test_clean_text_collapses_blank_lines(self):
        from utils.text_utils import clean_text
        result = clean_text("a\n\n\n\nb")
        assert "\n\n\n" not in result

    def test_truncate_short_text(self):
        from utils.text_utils import truncate
        assert truncate("hello", 100) == "hello"

    def test_truncate_long_text(self):
        from utils.text_utils import truncate
        text = "palavra " * 100
        result = truncate(text, 50)
        assert len(result) <= 50

    def test_truncate_preserves_word_boundary(self):
        from utils.text_utils import truncate
        result = truncate("um dois tres quatro", 10)
        assert not result.endswith(" ")

    def test_table_to_markdown_basic(self):
        from utils.text_utils import table_to_markdown
        headers = ["A", "B"]
        rows = [["1", "2"], ["3", "4"]]
        md = table_to_markdown(headers, rows)
        assert "| A" in md
        assert "| 1" in md
        assert "| -" in md  # separator row

    def test_table_to_markdown_empty_headers(self):
        from utils.text_utils import table_to_markdown
        assert table_to_markdown([], []) == ""

    def test_table_to_markdown_uneven_rows(self):
        from utils.text_utils import table_to_markdown
        # Rows com menos colunas que o header não devem quebrar
        headers = ["A", "B", "C"]
        rows = [["1"]]
        md = table_to_markdown(headers, rows)
        assert md  # deve retornar algo sem exceção


# ── utils/models ────────────────────────────────────────────────────────────

class TestModels:
    def test_ingested_document_defaults(self):
        from utils.models import IngestedDocument
        doc = IngestedDocument(file_path="/tmp/test.pdf", file_type="pdf")
        assert doc.chunks == []
        assert doc.tables == []
        assert doc.errors == []

    def test_structured_report_fields(self):
        from utils.models import StructuredReport
        report = StructuredReport(
            company_name="Acme",
            report_date="01/01/2025",
            sections={"executive_summary": "texto"},
            tables={},
            gaps=[],
        )
        assert report.company_name == "Acme"
        assert "executive_summary" in report.sections


# ── normalization/normalizer ─────────────────────────────────────────────────

class TestNormalizer:
    def test_empty_documents(self):
        from normalization.normalizer import normalize
        from utils.models import IngestedDocument
        docs = [IngestedDocument(file_path="/tmp/x.txt", file_type="txt")]
        result = normalize(docs)
        assert result.full_text == ""
        assert result.tables_markdown == []

    def test_single_chunk_normalized(self):
        from normalization.normalizer import normalize
        from utils.models import IngestedDocument, DocumentChunk
        chunk = DocumentChunk(
            source_file="/tmp/test.txt",
            page=1,
            text="Receita Total: R$ 100 mi",
            extraction_method="plain_text",
        )
        doc = IngestedDocument(
            file_path="/tmp/test.txt",
            file_type="txt",
            chunks=[chunk],
        )
        result = normalize([doc])
        assert "Receita Total" in result.full_text
        assert result.page_count == 1

    def test_multiple_chunks_ordered_by_page(self):
        from normalization.normalizer import normalize
        from utils.models import IngestedDocument, DocumentChunk

        chunks = [
            DocumentChunk("/tmp/t.pdf", page=2, text="Segunda página", extraction_method="pdfplumber"),
            DocumentChunk("/tmp/t.pdf", page=1, text="Primeira página", extraction_method="pdfplumber"),
        ]
        doc = IngestedDocument(file_path="/tmp/t.pdf", file_type="pdf", chunks=chunks)
        result = normalize([doc])
        # Página 1 deve vir antes da página 2
        assert result.full_text.index("Primeira") < result.full_text.index("Segunda")

    def test_errors_become_warnings(self):
        from normalization.normalizer import normalize
        from utils.models import IngestedDocument
        doc = IngestedDocument(
            file_path="/tmp/broken.pdf",
            file_type="pdf",
            errors=["Falha de leitura"],
        )
        result = normalize([doc])
        assert any("Falha de leitura" in w for w in result.extraction_warnings)


# ── classification/classifier ───────────────────────────────────────────────

class TestClassifier:
    def _make_normalized(self, text: str):
        from utils.models import NormalizedData
        return NormalizedData(
            full_text=text,
            tables_markdown=[],
            source_files=[],
            page_count=1,
        )

    def test_classifies_financial_text(self):
        from classification.classifier import classify
        nd = self._make_normalized(
            "Receita total: R$ 100 mi\nLucro Líquido: R$ 20 mi\nMargem bruta: 75%"
        )
        result = classify(nd)
        assert result.financial_performance != ""

    def test_classifies_balance_sheet(self):
        from classification.classifier import classify
        nd = self._make_normalized(
            "Balanço Patrimonial\nAtivo Circulante: R$ 50 mi\nPassivo Total: R$ 30 mi\nPatrimônio Líquido: R$ 20 mi"
        )
        result = classify(nd)
        assert result.balance_sheet != ""

    def test_classifies_cash_flow(self):
        from classification.classifier import classify
        nd = self._make_normalized(
            "Fluxo de Caixa das Atividades Operacionais\nCaixa gerado: R$ 15 mi\nCAPEX: R$ 3 mi"
        )
        result = classify(nd)
        assert result.cash_flow != ""

    def test_empty_text_returns_empty_sections(self):
        from classification.classifier import classify
        nd = self._make_normalized("")
        result = classify(nd)
        assert result.financial_performance == ""
        assert result.balance_sheet == ""

    def test_unclassified_captures_remainder(self):
        from classification.classifier import classify
        nd = self._make_normalized(
            "Texto totalmente aleatório sem palavras-chave de nenhuma seção específica do CIM."
        )
        result = classify(nd)
        # Pode ir para unclassified ou para alguma seção — não deve explodir
        assert isinstance(result.unclassified, str)


# ── generation/report_builder ───────────────────────────────────────────────

class TestReportBuilder:
    def _make_classified(self, **kwargs):
        from utils.models import ClassifiedSections
        sections = ClassifiedSections()
        for k, v in kwargs.items():
            setattr(sections, k, v)
        return sections

    def _make_normalized(self):
        from utils.models import NormalizedData
        return NormalizedData(
            full_text="texto",
            tables_markdown=[],
            source_files=["/tmp/test.txt"],
            page_count=5,
        )

    def test_missing_sections_become_gaps(self):
        from generation.report_builder import build_structured_report
        classified = self._make_classified(financial_performance="Receita R$100mi")
        normalized = self._make_normalized()
        report = build_structured_report(classified, normalized, "Acme")
        # Seções sem conteúdo devem estar nos gaps
        assert any("company_overview" in g or "balance_sheet" in g for g in report.gaps)

    def test_company_name_preserved(self):
        from generation.report_builder import build_structured_report
        classified = self._make_classified()
        normalized = self._make_normalized()
        report = build_structured_report(classified, normalized, "Vertice Tech")
        assert report.company_name == "Vertice Tech"

    def test_report_to_json_is_valid(self):
        import json
        from generation.report_builder import build_structured_report, report_to_json
        classified = self._make_classified(financial_performance="Dados financeiros aqui")
        normalized = self._make_normalized()
        report = build_structured_report(classified, normalized, "TestCo")
        json_str = report_to_json(report)
        parsed = json.loads(json_str)
        assert parsed["company_name"] == "TestCo"
        assert "sections" in parsed
        assert "gaps" in parsed

    def test_content_truncated_at_max_chars(self):
        from generation.report_builder import build_structured_report
        from config import MAX_CHARS_PER_SECTION
        classified = self._make_classified(
            financial_performance="x" * (MAX_CHARS_PER_SECTION + 5000)
        )
        normalized = self._make_normalized()
        report = build_structured_report(classified, normalized, "Acme")
        assert len(report.sections.get("financial_performance", "")) <= MAX_CHARS_PER_SECTION + 10


# ── generation/llm_client (mock) ────────────────────────────────────────────

class TestLLMClientMock:
    """Testa o roteamento do LLMClient sem fazer chamadas reais."""

    def test_unknown_provider_raises(self):
        from generation.llm_client import LLMClient
        client = LLMClient(provider="unknown_provider")
        with pytest.raises(ValueError, match="não suportado"):
            client.call("system", "user")

    def test_anthropic_called_correctly(self):
        from generation.llm_client import LLMClient

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Relatório gerado")]
        mock_response.usage.input_tokens = 100
        mock_response.usage.output_tokens = 500

        with patch("anthropic.Anthropic") as MockAnthropic:
            mock_instance = MockAnthropic.return_value
            mock_instance.messages.create.return_value = mock_response

            client = LLMClient(provider="anthropic", model="claude-test")
            text, usage = client.call("system prompt", "user prompt")

            assert text == "Relatório gerado"
            assert usage["input_tokens"] == 100
            assert usage["output_tokens"] == 500


# ── Teste de integração (sem LLM) ───────────────────────────────────────────

class TestIntegrationNoLLM:
    """Testa as etapas 1-5 do pipeline sem chamar o LLM."""

    def test_full_pipeline_to_structured_report(self, tmp_path):
        """Executa ingestão → normalização → classificação → JSON estruturado."""
        from ingestion.ingestor import ingest_files
        from normalization.normalizer import normalize
        from classification.classifier import classify
        from generation.report_builder import build_structured_report, report_to_json
        import json

        # Cria arquivo de entrada temporário
        input_file = tmp_path / "empresa.txt"
        input_file.write_text("""
Visão Geral da Empresa
A TestCo é uma empresa de software fundada em 2018.

Desempenho Financeiro
Receita Total: R$ 50 milhões em 2024.
Lucro Líquido: R$ 8 milhões.
Margem Bruta: 72%.

Balanço Patrimonial
Ativo Total: R$ 35 milhões.
Patrimônio Líquido: R$ 12 milhões.
Total Passivo: R$ 23 milhões.

Fluxo de Caixa
Caixa gerado por atividades operacionais: R$ 10 mi.
CAPEX: R$ 2 mi.
        """, encoding="utf-8")

        docs = ingest_files([input_file])
        assert len(docs) == 1
        assert len(docs[0].chunks) == 1

        normalized = normalize(docs)
        assert "Receita Total" in normalized.full_text

        classified = classify(normalized)
        assert classified.financial_performance != ""
        assert classified.balance_sheet != ""

        report = build_structured_report(classified, normalized, "TestCo")
        assert report.company_name == "TestCo"

        json_str = report_to_json(report)
        parsed = json.loads(json_str)
        assert parsed["sections"]["financial_performance"] != "não informado"
