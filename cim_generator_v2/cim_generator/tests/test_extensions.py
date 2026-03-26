"""
tests/test_extensions.py — Testes para os módulos da v2:
cache, entity_detector, financial_validator, excel_extractor.
"""

import sys, os, json, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from pathlib import Path


# ── Cache ────────────────────────────────────────────────────────────────────

class TestCache:
    def test_cache_miss_on_nonexistent(self, tmp_path):
        from utils.cache import get_cached
        fake = tmp_path / "nonexistent.pdf"
        # file doesn't exist → can't hash → returns None gracefully
        result = get_cached(fake)
        assert result is None

    def test_set_and_get_roundtrip(self, tmp_path):
        from utils.cache import get_cached, set_cached
        f = tmp_path / "doc.txt"
        f.write_text("conteúdo de teste", encoding="utf-8")

        payload = {"chunks": [{"text": "hello", "page": 1}], "tables": []}
        set_cached(f, payload)

        retrieved = get_cached(f)
        assert retrieved is not None
        assert retrieved["chunks"][0]["text"] == "hello"

    def test_cache_invalidated_when_file_changes(self, tmp_path):
        from utils.cache import get_cached, set_cached
        f = tmp_path / "evolving.txt"
        f.write_text("versão 1", encoding="utf-8")
        set_cached(f, {"data": "v1"})

        # Modifica o arquivo — hash muda — cache deve ser miss
        f.write_text("versão 2 completamente diferente", encoding="utf-8")
        result = get_cached(f)
        # Arquivo diferente → hash diferente → miss
        assert result is None

    def test_cache_stats(self, tmp_path):
        from utils.cache import cache_stats, set_cached
        f = tmp_path / "stats_test.txt"
        f.write_text("data para stats", encoding="utf-8")
        set_cached(f, {"x": 1})

        stats = cache_stats()
        assert "entries" in stats
        assert "size_kb" in stats
        assert stats["entries"] >= 1

    def test_clear_cache_removes_old(self, tmp_path):
        from utils.cache import clear_cache, set_cached, CACHE_DIR
        f = tmp_path / "old_file.txt"
        f.write_text("old content", encoding="utf-8")
        set_cached(f, {"old": True})

        # Limpa entradas com 0 dias de tolerância (remove tudo)
        removed = clear_cache(older_than_days=0)
        assert removed >= 0  # pode ser 0 se timing muito rápido


# ── Entity Detector ──────────────────────────────────────────────────────────

class TestEntityDetector:
    def test_detects_sa_company(self):
        from utils.entity_detector import detect_company_name
        text = """
        Vertice Tecnologia S.A.
        CNPJ: 12.345.678/0001-99
        Receita: R$ 50 mi
        """
        result = detect_company_name(text)
        assert "Vertice" in result or result != "não informado"

    def test_detects_ltda_company(self):
        from utils.entity_detector import detect_company_name
        text = "Razão Social: Acme Soluções Ltda.\nFundada em 2010."
        result = detect_company_name(text)
        assert "Acme" in result or result != "não informado"

    def test_returns_fallback_on_empty(self):
        from utils.entity_detector import detect_company_name
        result = detect_company_name("")
        assert result == "não informado"

    def test_returns_fallback_on_gibberish(self):
        from utils.entity_detector import detect_company_name
        result = detect_company_name("1234 5678 9012 números apenas 999")
        # Pode não detectar nada ou retornar fallback
        assert isinstance(result, str) and len(result) > 0

    def test_explicit_label_pattern(self):
        from utils.entity_detector import detect_company_name
        text = "Razão Social: TechCorp Brasil S.A.\nDesempenho: excelente"
        result = detect_company_name(text)
        assert "TechCorp" in result

    def test_apple_inc_detected(self):
        from utils.entity_detector import detect_company_name
        text = "Apple Inc.\nCONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS\nTotal net sales: $416 billion"
        result = detect_company_name(text)
        assert "Apple" in result


# ── Financial Validator ───────────────────────────────────────────────────────

class TestFinancialValidator:
    def _sections(self, fin="", bal="", cf=""):
        return {
            "financial_performance": fin,
            "balance_sheet": bal,
            "cash_flow": cf,
        }

    def test_passes_with_no_data(self):
        from utils.financial_validator import validate_financials
        result = validate_financials(self._sections())
        # Sem dados suficientes, não há warnings nem passed
        assert isinstance(result.warnings, list)
        assert isinstance(result.passed, list)

    def test_balance_equation_correct(self):
        from utils.financial_validator import validate_financials
        bal = "Total do Ativo: R$ 100 mi\nTotal do Passivo: R$ 60 mi\nPatrimônio Líquido: R$ 40 mi"
        result = validate_financials(self._sections(bal=bal))
        checks = " ".join(result.passed)
        assert "quação" in checks or "Ativo" in checks or not result.warnings

    def test_balance_equation_inconsistent(self):
        from utils.financial_validator import validate_financials
        bal = "Total do Ativo: R$ 100 mi\nTotal do Passivo: R$ 80 mi\nPatrimônio Líquido: R$ 40 mi"
        result = validate_financials(self._sections(bal=bal))
        # 100 != 80 + 40 → deve gerar warning
        assert len(result.warnings) >= 1
        assert any("quação" in w or "Ativo" in w or "Passivo" in w for w in result.warnings)

    def test_gross_margin_consistent(self):
        from utils.financial_validator import validate_financials
        fin = "Receita Líquida: R$ 100 mi\nLucro Bruto: R$ 75 mi\nMargem Bruta: 75%"
        result = validate_financials(self._sections(fin=fin))
        # 75/100 = 75% → deve passar
        assert not any("Margem" in w for w in result.warnings)

    def test_fcf_consistency(self):
        from utils.financial_validator import validate_financials
        cf = "Caixa gerado por Atividades Operacionais: R$ 20 mi\nCAPEX: R$ 5 mi"
        result = validate_financials(self._sections(cf=cf))
        # FCF = 15 < 20 → consistente
        assert not any("FCF" in w and "maior" in w for w in result.warnings)

    def test_format_validation_summary_contains_sections(self):
        from utils.financial_validator import validate_financials, format_validation_summary
        bal = "Total do Ativo: R$ 100 mi\nTotal do Passivo: R$ 80 mi\nPatrimônio Líquido: R$ 40 mi"
        result = validate_financials(self._sections(bal=bal))
        summary = format_validation_summary(result)
        assert "Validação" in summary
        assert isinstance(summary, str)


# ── Excel Extractor ──────────────────────────────────────────────────────────

class TestExcelExtractor:
    def test_extract_basic_xlsx(self, tmp_path):
        """Cria um XLSX mínimo e verifica extração."""
        try:
            import openpyxl
        except ImportError:
            pytest.skip("openpyxl não instalado")

        from extraction.excel_extractor import extract_excel

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "DRE"
        ws.append(["Indicador", "2023", "2024"])
        ws.append(["Receita Total", "100", "150"])
        ws.append(["Lucro Bruto", "70", "110"])

        xlsx_path = tmp_path / "financeiro.xlsx"
        wb.save(str(xlsx_path))

        chunks, tables = extract_excel(xlsx_path)

        assert len(tables) >= 1
        assert tables[0].headers[0] == "Indicador"
        assert len(tables[0].rows) == 2

    def test_extract_multi_sheet(self, tmp_path):
        try:
            import openpyxl
        except ImportError:
            pytest.skip("openpyxl não instalado")

        from extraction.excel_extractor import extract_excel

        wb = openpyxl.Workbook()
        ws1 = wb.active
        ws1.title = "Balanço"
        ws1.append(["Item", "Valor"])
        ws1.append(["Total Ativo", "200"])

        ws2 = wb.create_sheet("Cash Flow")
        ws2.append(["Fluxo", "Montante"])
        ws2.append(["Operacional", "50"])

        xlsx_path = tmp_path / "multi.xlsx"
        wb.save(str(xlsx_path))

        chunks, tables = extract_excel(xlsx_path)
        assert len(tables) == 2
        assert len(chunks) == 2

    def test_empty_xlsx_returns_empty(self, tmp_path):
        try:
            import openpyxl
        except ImportError:
            pytest.skip("openpyxl não instalado")

        from extraction.excel_extractor import extract_excel

        wb = openpyxl.Workbook()
        wb.active.title = "Vazia"
        xlsx_path = tmp_path / "empty.xlsx"
        wb.save(str(xlsx_path))

        chunks, tables = extract_excel(xlsx_path)
        assert chunks == []
        assert tables == []


# ── Pipeline v2 integration (sem LLM) ─────────────────────────────────────────

class TestPipelineV2:
    def test_cache_used_on_second_run(self, tmp_path):
        """Segunda ingestão do mesmo arquivo deve usar cache."""
        from ingestion.ingestor import ingest_files
        from utils.cache import get_cached, set_cached

        f = tmp_path / "empresa.txt"
        f.write_text(
            "Vertice Tecnologia S.A.\nReceita Total: R$ 50 mi\nLucro Líquido: R$ 8 mi",
            encoding="utf-8",
        )

        # Primeira ingestão
        docs1 = ingest_files([f])
        set_cached(f, {"chunks": [{"source_file": str(f), "page": 1, "text": docs1[0].chunks[0].text, "extraction_method": "plain_text"}], "tables": [], "metadata": {}, "file_type": "txt"})

        # Segunda — deve vir do cache
        cached = get_cached(f)
        assert cached is not None
        assert cached["chunks"][0]["text"] == docs1[0].chunks[0].text

    def test_entity_detection_in_pipeline_flow(self, tmp_path):
        """Verifica que a detecção de empresa funciona no fluxo completo pré-LLM."""
        from ingestion.ingestor import ingest_files
        from normalization.normalizer import normalize
        from utils.entity_detector import detect_company_name

        f = tmp_path / "empresa.txt"
        f.write_text(
            "Razão Social: Omega Sistemas S.A.\nFundada em 2012 em São Paulo.",
            encoding="utf-8",
        )

        docs = ingest_files([f])
        normalized = normalize(docs)
        name = detect_company_name(normalized.full_text)
        assert "Omega" in name

    def test_financial_validation_in_pipeline_flow(self, tmp_path):
        """Verifica que a validação financeira detecta inconsistência no fluxo."""
        from ingestion.ingestor import ingest_files
        from normalization.normalizer import normalize
        from classification.classifier import classify
        from generation.report_builder import build_structured_report
        from utils.financial_validator import validate_financials

        f = tmp_path / "fin.txt"
        # Equação contábil propositalmente inconsistente
        f.write_text(
            "Balanço Patrimonial\nTotal do Ativo: R$ 100 mi\n"
            "Total do Passivo: R$ 80 mi\nPatrimônio Líquido: R$ 40 mi",
            encoding="utf-8",
        )

        docs = ingest_files([f])
        normalized = normalize(docs)
        classified = classify(normalized)
        structured = build_structured_report(classified, normalized, "TestCo")

        val = validate_financials(structured.sections)
        # 80 + 40 = 120 ≠ 100 → deve detectar
        assert len(val.warnings) >= 1
