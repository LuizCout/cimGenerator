"""
gerar_relatorio.py — Gera um relatorio executivo a partir do CIM da Apple.

Uso:
  python gerar_relatorio.py                        # gera relatorio completo
  python gerar_relatorio.py --tipo resumo           # resumo executivo de 1 pagina
  python gerar_relatorio.py --tipo investimento     # tese de investimento
  python gerar_relatorio.py --tipo riscos           # analise de riscos
  python gerar_relatorio.py --tipo apresentacao     # slides em texto
  python gerar_relatorio.py --provider gemini       # usa Gemini
  python gerar_relatorio.py --provider anthropic    # usa Claude
"""

import argparse
import os
import sys
from pathlib import Path
from datetime import datetime


ARQUIVO_CIM = "Apple_CIM_FY25.md"


# ── Tipos de relatorio disponíveis ───────────────────────────────────────────

TIPOS = {
    "completo": {
        "label": "Relatorio Executivo Completo",
        "prompt": """
Com base no CIM abaixo, gere um RELATORIO EXECUTIVO COMPLETO em portugues brasileiro.

O relatorio deve conter:
1. Sumario Executivo (max 200 palavras)
2. Analise Financeira Detalhada (com os principais numeros e variacoes)
3. Pontos Fortes do Negocio
4. Riscos e Alertas
5. Conclusao e Recomendacao

Regras:
- Use apenas os dados presentes no CIM
- Seja objetivo e direto
- Use tabelas quando fizer sentido
- Tom profissional de banco de investimento
- Nao invente informacoes

CIM:
{cim}
""",
    },
    "resumo": {
        "label": "Resumo Executivo — 1 Pagina",
        "prompt": """
Com base no CIM abaixo, gere um RESUMO EXECUTIVO DE UMA PAGINA em portugues brasileiro.

Estrutura:
- 3 linhas de contexto sobre a empresa
- Tabela com os 6 KPIs mais importantes
- 3 pontos fortes
- 3 riscos principais
- 1 paragrafo de conclusao

Use apenas os dados do CIM. Seja extremamente conciso.

CIM:
{cim}
""",
    },
    "investimento": {
        "label": "Tese de Investimento",
        "prompt": """
Com base no CIM abaixo, escreva uma TESE DE INVESTIMENTO profissional em portugues brasileiro.

Estrutura:
1. Recomendacao (compra / neutro / venda — baseado apenas nos dados disponíveis)
2. Justificativa principal (2 paragrafos)
3. Drivers de valor (lista com numeros)
4. Riscos que podem invalidar a tese
5. Metricas de acompanhamento

Use apenas os dados do CIM. Tom de research de banco de investimento.

CIM:
{cim}
""",
    },
    "riscos": {
        "label": "Analise de Riscos",
        "prompt": """
Com base no CIM abaixo, gere uma ANALISE DE RISCOS DETALHADA em portugues brasileiro.

Para cada risco identificado:
- Nome do risco
- Descricao (1-2 linhas)
- Impacto potencial (Alto / Medio / Baixo)
- Evidencia no documento (cite o numero ou dado que suporta)
- Mitigacao possivel (se houver dados para isso)

Organize em tabela. Use apenas os dados do CIM.

CIM:
{cim}
""",
    },
    "apresentacao": {
        "label": "Roteiro de Apresentacao",
        "prompt": """
Com base no CIM abaixo, crie um ROTEIRO DE APRESENTACAO para investidores em portugues brasileiro.

Formato: 8 slides, cada um com:
- Titulo do slide
- 3-4 bullet points com os dados principais
- 1 dado de destaque (o numero mais importante do slide)

Slides sugeridos:
1. Capa / Empresa
2. Destaques Financeiros
3. Receita por Segmento
4. Margens e Rentabilidade
5. Balanco e Liquidez
6. Fluxo de Caixa
7. Riscos
8. Conclusao

Use apenas os dados do CIM.

CIM:
{cim}
""",
    },
}


# ── Funcoes de chamada LLM ────────────────────────────────────────────────────

def chamar_openai(prompt: str, modelo: str) -> str:
    try:
        from openai import OpenAI
    except ImportError:
        print("OpenAI nao instalado. Execute:")
        print("  python -m pip install openai --break-system-packages")
        sys.exit(1)

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        print("Chave OpenAI nao encontrada.")
        print("Execute: $env:OPENAI_API_KEY='sua-chave'")
        sys.exit(1)

    client = OpenAI(api_key=api_key)
    print(f"  Chamando OpenAI ({modelo})...")

    response = client.chat.completions.create(
        model=modelo,
        temperature=0.1,
        max_tokens=4000,
        messages=[
            {
                "role": "system",
                "content": (
                    "Voce e um analista senior de M&A. "
                    "Use apenas os dados fornecidos. "
                    "Nunca invente informacoes. "
                    "Se um dado nao estiver disponivel, escreva 'nao informado'."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    )

    tokens = response.usage
    print(f"  Tokens: input={tokens.prompt_tokens:,} | output={tokens.completion_tokens:,}")
    return response.choices[0].message.content


def chamar_gemini(prompt: str, modelo: str) -> str:
    try:
        import google.generativeai as genai
    except ImportError:
        print("Google Generative AI nao instalado. Execute:")
        print("  python -m pip install google-generativeai --break-system-packages")
        sys.exit(1)

    api_key = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
    if not api_key:
        print("Chave Gemini nao encontrada.")
        print("Execute: $env:GEMINI_API_KEY='sua-chave'")
        sys.exit(1)

    genai.configure(api_key=api_key)
    print(f"  Chamando Gemini ({modelo})...")

    model = genai.GenerativeModel(
        model_name=modelo,
        generation_config=genai.types.GenerationConfig(
            max_output_tokens=4000,
            temperature=0.1,
        ),
    )

    system = (
        "Voce e um analista senior de M&A. "
        "Use apenas os dados fornecidos. "
        "Nunca invente informacoes."
    )

    response = model.generate_content(f"{system}\n\n{prompt}")
    tokens_in  = getattr(response.usage_metadata, "prompt_token_count", 0)
    tokens_out = getattr(response.usage_metadata, "candidates_token_count", 0)
    print(f"  Tokens: input={tokens_in:,} | output={tokens_out:,}")
    return response.text


def chamar_anthropic(prompt: str, modelo: str) -> str:
    try:
        import anthropic
    except ImportError:
        print("Anthropic nao instalado. Execute:")
        print("  python -m pip install anthropic --break-system-packages")
        sys.exit(1)

    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        print("Chave Anthropic nao encontrada.")
        print("Execute: $env:ANTHROPIC_API_KEY='sua-chave'")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    print(f"  Chamando Anthropic ({modelo})...")

    response = client.messages.create(
        model=modelo,
        max_tokens=4000,
        temperature=0.1,
        system=(
            "Voce e um analista senior de M&A. "
            "Use apenas os dados fornecidos. "
            "Nunca invente informacoes."
        ),
        messages=[{"role": "user", "content": prompt}],
    )

    print(f"  Tokens: input={response.usage.input_tokens:,} | output={response.usage.output_tokens:,}")
    return response.content[0].text


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Gera relatorio executivo a partir do CIM da Apple."
    )
    parser.add_argument(
        "--tipo", "-t",
        choices=list(TIPOS.keys()),
        default="completo",
        help="Tipo de relatorio: completo, resumo, investimento, riscos, apresentacao",
    )
    parser.add_argument(
        "--provider", "-p",
        choices=["openai", "gemini", "anthropic"],
        default="openai",
        help="Provider LLM (padrao: openai)",
    )
    parser.add_argument(
        "--modelo", "-m",
        default=None,
        help="Modelo LLM (ex: gpt-4o, gemini-2.0-flash, claude-sonnet-4-20250514)",
    )
    parser.add_argument(
        "--cim", "-c",
        default=ARQUIVO_CIM,
        help=f"Arquivo CIM de entrada (padrao: {ARQUIVO_CIM})",
    )
    args = parser.parse_args()

    # Modelos padrao por provider
    modelos_padrao = {
        "openai":    "gpt-4o",
        "gemini":    "gemini-2.0-flash",
        "anthropic": "claude-sonnet-4-20250514",
    }
    modelo = args.modelo or modelos_padrao[args.provider]

    # Carrega o CIM
    cim_path = Path(args.cim)
    if not cim_path.exists():
        print(f"Arquivo CIM nao encontrado: {args.cim}")
        print("Certifique-se de que o Apple_CIM_FY25.md esta na mesma pasta.")
        sys.exit(1)

    cim_texto = cim_path.read_text(encoding="utf-8")
    tipo = TIPOS[args.tipo]

    print(f"\nGerando: {tipo['label']}")
    print(f"Provider: {args.provider} | Modelo: {modelo}")
    print(f"CIM: {args.cim} ({len(cim_texto):,} chars)\n")

    # Monta o prompt
    prompt = tipo["prompt"].format(cim=cim_texto)

    # Chama o LLM
    provedores = {
        "openai":    chamar_openai,
        "gemini":    chamar_gemini,
        "anthropic": chamar_anthropic,
    }
    resultado = provedores[args.provider](prompt, modelo)

    # Salva o resultado
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    nome_saida = f"relatorio_{args.tipo}_{timestamp}.md"
    Path(nome_saida).write_text(resultado, encoding="utf-8")

    print(f"\nRelatorio salvo: {nome_saida}")
    print("\n" + "=" * 60)
    print(resultado)


if __name__ == "__main__":
    main()
