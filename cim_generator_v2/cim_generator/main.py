#!/usr/bin/env python3
"""
main.py — Interface de linha de comando do CIM Generator.

Uso:
    python main.py --input relatorio.pdf balanco.txt --company "Acme Corp" --formats md docx

Para ver todas as opções:
    python main.py --help
"""

import argparse
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="cim-generator",
        description="Gerador automático de CIM para M&A a partir de documentos de empresa.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  # Gerar CIM em Markdown a partir de um PDF
  python main.py --input docs/relatorio.pdf --company "Acme Corp"

  # Múltiplos arquivos, saída em DOCX e MD
  python main.py --input docs/balanco.pdf docs/texto.txt --company "TechCo" --formats md docx

  # Usar estratégia seção por seção (para modelos com contexto menor)
  python main.py --input docs/relatorio.pdf --company "Empresa X" --strategy section_by_section

  # Especificar diretório de saída e nome base
  python main.py --input docs/relatorio.pdf --output ./resultados --name empresa_x_cim
        """,
    )

    parser.add_argument(
        "--input", "-i",
        nargs="+",
        required=True,
        metavar="ARQUIVO",
        help="Arquivos de entrada (PDF, TXT, DOCX, CSV, PNG, JPG).",
    )
    parser.add_argument(
        "--company", "-c",
        default="Não informado",
        metavar="NOME",
        help="Nome da empresa (padrão: detectado automaticamente dos documentos).",
    )
    parser.add_argument(
        "--formats", "-f",
        nargs="+",
        choices=["md", "docx", "pdf"],
        default=["md"],
        metavar="FORMATO",
        help="Formatos de saída: md, docx, pdf (padrão: md).",
    )
    parser.add_argument(
        "--output", "-o",
        default="./output",
        metavar="DIRETÓRIO",
        help="Diretório de saída (padrão: ./output).",
    )
    parser.add_argument(
        "--name", "-n",
        default="cim_report",
        metavar="NOME_BASE",
        help="Nome base dos arquivos gerados (padrão: cim_report).",
    )
    parser.add_argument(
        "--strategy", "-s",
        choices=["full", "section_by_section"],
        default="full",
        help="Estratégia de geração: 'full' (1 chamada) ou 'section_by_section' (padrão: full).",
    )
    parser.add_argument(
        "--model", "-m",
        default=None,
        metavar="MODELO",
        help="Modelo LLM a usar (sobrescreve config.py).",
    )
    parser.add_argument(
        "--provider", "-p",
        choices=["anthropic", "openai", "ollama"],
        default=None,
        help="Provider LLM (sobrescreve config.py).",
    )
    parser.add_argument(
        "--no-json",
        action="store_true",
        help="Não salvar o JSON intermediário (debug).",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Exibe logs detalhados.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Importa depois do argparse para que erros de importação sejam claros
    from pipeline import run_pipeline
    from generation.llm_client import LLMClient
    import config

    # Verbose logging
    if args.verbose:
        import logging
        logging.getLogger().setLevel(logging.DEBUG)

    # Valida arquivos de entrada
    input_paths = []
    for path_str in args.input:
        path = Path(path_str)
        if not path.exists():
            print(f" Arquivo não encontrado: {path}", file=sys.stderr)
            sys.exit(1)
        input_paths.append(path)

    # LLM client customizado (se provider/model foram passados via CLI)
    llm_client = None
    if args.provider or args.model:
        provider = args.provider or config.LLM_PROVIDER
        model = args.model or config.LLM_MODEL
        llm_client = LLMClient(provider=provider, model=model)

    print(f"\n CIM Generator")
    print(f"   Empresa   : {args.company}")
    print(f"   Arquivos  : {[str(p) for p in input_paths]}")
    print(f"   Formatos  : {args.formats}")
    print(f"   Estratégia: {args.strategy}")
    print()

    try:
        result = run_pipeline(
            input_paths=input_paths,
            company_name=args.company,
            output_formats=args.formats,
            output_dir=Path(args.output),
            base_name=args.name,
            llm_strategy=args.strategy,
            llm_client=llm_client,
            save_structured_json=not args.no_json,
        )

        if "error" in result:
            print(f"\n Erro: {result['error']}", file=sys.stderr)
            sys.exit(1)

        print(f"\n Relatório gerado em {result['duration_seconds']}s")
        print("\n Arquivos exportados:")
        for fmt, path in result["exported_files"].items():
            print(f"   [{fmt.upper()}] {path}")

        token_usage = result["report"].token_usage
        if token_usage:
            total = token_usage.get("input_tokens", 0) + token_usage.get("output_tokens", 0)
            print(f"\n Tokens utilizados: {total:,}")
            print(f"   Input : {token_usage.get('input_tokens', 0):,}")
            print(f"   Output: {token_usage.get('output_tokens', 0):,}")

        if result["report"].warnings:
            print(f"\n  Avisos ({len(result['report'].warnings)}):")
            for w in result["report"].warnings:
                print(f"   • {w}")

    except KeyboardInterrupt:
        print("\n\n  Interrompido pelo usuário.", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f"\n Erro inesperado: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
