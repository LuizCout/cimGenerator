# CIM Generator — Makefile
# Uso: make <target>
# Exemplo: make install && make test && make example

.PHONY: install install-full test test-cov lint format clean example api help

# ── Setup ─────────────────────────────────────────────────────────────────────

install:
	@echo "→ Instalando dependências core..."
	pip install anthropic pdfplumber python-docx openpyxl
	@echo "✅ Dependências core instaladas."

install-full:
	@echo "→ Instalando todas as dependências (incluindo opcionais)..."
	pip install anthropic pdfplumber python-docx openpyxl \
	            fastapi "uvicorn[standard]" python-multipart \
	            pytesseract pdf2image Pillow \
	            weasyprint markdown \
	            pytest pytest-cov
	@echo "✅ Instalação completa."

# ── Qualidade ─────────────────────────────────────────────────────────────────

test:
	@echo "→ Rodando testes (sem LLM)..."
	python -m pytest tests/ -v --tb=short -x

test-cov:
	@echo "→ Rodando testes com cobertura..."
	python -m pytest tests/ --cov=. --cov-report=term-missing \
	       --cov-omit="tests/*,api/*,examples/*" -v

lint:
	@echo "→ Verificando código com flake8..."
	python -m flake8 . --max-line-length=100 \
	       --exclude=.venv,__pycache__,.cim_cache,output,logs \
	       --ignore=E501,W503

format:
	@echo "→ Formatando código com black..."
	python -m black . --line-length=100 \
	       --exclude="/.venv|/__pycache__|/.cim_cache"

type-check:
	@echo "→ Checagem de tipos com mypy..."
	python -m mypy . --ignore-missing-imports \
	       --exclude "tests|api|examples"

# ── Execução ──────────────────────────────────────────────────────────────────

example:
	@echo "→ Rodando exemplo com empresa fictícia..."
	python main.py \
	  --input examples/input/vertice_tecnologia.txt \
	  --company "Vertice Tecnologia S.A." \
	  --formats md \
	  --name vertice_cim_test \
	  --no-json
	@echo "✅ Verifique output/vertice_cim_test.md"

example-full:
	@echo "→ Rodando exemplo completo (MD + DOCX)..."
	python main.py \
	  --input examples/input/vertice_tecnologia.txt \
	  --company "Vertice Tecnologia S.A." \
	  --formats md docx \
	  --name vertice_cim_full \
	  --verbose

api:
	@echo "→ Iniciando API REST na porta 8000..."
	@echo "   Docs: http://localhost:8000/docs"
	uvicorn api.server:app --reload --port 8000

# ── Cache ─────────────────────────────────────────────────────────────────────

cache-stats:
	python3 -c "from utils.cache import cache_stats; s=cache_stats(); print(f'Entradas: {s[\"entries\"]} | Tamanho: {s[\"size_kb\"]} KB | Dir: {s[\"cache_dir\"]}')"

cache-clear:
	@echo "→ Limpando cache antigo (>30 dias)..."
	python3 -c "from utils.cache import clear_cache; n=clear_cache(30); print(f'Removidas: {n} entradas')"

cache-clear-all:
	@echo "→ Limpando TODO o cache..."
	python3 -c "from utils.cache import clear_cache; n=clear_cache(0); print(f'Removidas: {n} entradas')"
	rm -rf .cim_cache/

# ── Limpeza ───────────────────────────────────────────────────────────────────

clean:
	@echo "→ Limpando artefatos de build e runtime..."
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .mypy_cache/ .pytest_cache/ .coverage htmlcov/
	@echo "✅ Limpeza concluída."

clean-output:
	@echo "→ Limpando diretório de output..."
	rm -rf output/*.md output/*.docx output/*.pdf output/*.json
	@echo "✅ Output limpo."

clean-all: clean clean-output cache-clear-all
	@echo "✅ Limpeza total concluída."

# ── Empacotamento ─────────────────────────────────────────────────────────────

build-zip:
	@echo "→ Empacotando projeto..."
	cd .. && zip -r cim_generator_v2.zip cim_generator/ \
	  -x "cim_generator/__pycache__/*" \
	  -x "cim_generator/*/__pycache__/*" \
	  -x "cim_generator/.venv/*" \
	  -x "cim_generator/.cim_cache/*" \
	  -x "cim_generator/output/*" \
	  -x "cim_generator/logs/*.log" \
	  -x "cim_generator/.env"
	@echo "✅ cim_generator_v2.zip criado."

# ── Help ──────────────────────────────────────────────────────────────────────

help:
	@echo ""
	@echo "CIM Generator — Comandos disponíveis"
	@echo "======================================"
	@echo "  make install        Instala dependências core"
	@echo "  make install-full   Instala todas as dependências (incluindo opcionais)"
	@echo "  make test           Roda testes unitários (sem LLM)"
	@echo "  make test-cov       Testes com cobertura de código"
	@echo "  make lint           Verifica estilo com flake8"
	@echo "  make format         Formata código com black"
	@echo "  make example        Roda exemplo com empresa fictícia"
	@echo "  make api            Inicia servidor FastAPI na porta 8000"
	@echo "  make cache-stats    Exibe estatísticas do cache"
	@echo "  make cache-clear    Remove cache com mais de 30 dias"
	@echo "  make clean          Remove artefatos de build"
	@echo "  make clean-all      Remove build + output + cache"
	@echo "  make build-zip      Empacota o projeto em .zip"
	@echo ""
