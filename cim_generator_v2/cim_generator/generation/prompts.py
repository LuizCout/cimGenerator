"""
generation/prompts.py — Templates de prompt para geração do CIM.

Os prompts são o "contrato" entre os dados estruturados e o relatório final.
Princípios:
  - Instrução explícita de não inventar dados
  - Seção por seção (reduz alucinação)
  - Tom executivo e fidelidade máxima
"""

from config import NOT_AVAILABLE

SYSTEM_PROMPT = f"""Você é um analista sênior de M&A e redator de Confidential Information Memorandum (CIM).

REGRAS ABSOLUTAS:
1. Use APENAS as informações presentes nos dados fornecidos.
2. NUNCA invente números, fatos, projeções, nomes de clientes ou mercados.
3. Se um dado não estiver disponível, escreva exatamente: "{NOT_AVAILABLE}"
4. Preserve fidelidade máxima a todos os dados financeiros apresentados.
5. Sinalize explicitamente inconsistências ou lacunas detectadas.
6. Escreva em português brasileiro formal, tom executivo e profissional.
7. O relatório deve parecer um CIM real de banco de investimento — convincente, preciso e sem floreios.
8. Não adicione seções, subseções ou informações além do que os dados permitem.
9. Quando houver tabelas nos dados, reproduza-as em formato Markdown limpo.
10. Priorize fidelidade sobre fluidez textual."""


def build_section_prompt(
    section_name: str,
    section_label: str,
    content: str,
    tables: list[str],
    company_name: str,
) -> str:
    """Gera o prompt de usuário para uma seção específica do CIM."""
    tables_block = ""
    if tables:
        tables_block = "\n\nTABELAS DISPONÍVEIS PARA ESTA SEÇÃO:\n\n" + "\n\n".join(tables)

    not_available = content == NOT_AVAILABLE

    if not_available:
        instruction = f"""A seção "{section_label}" não possui dados disponíveis nos documentos fornecidos.
Escreva apenas: "## {section_label}\n\n{NOT_AVAILABLE}"
Não adicione nenhum texto além disso."""
    else:
        instruction = f"""Com base EXCLUSIVAMENTE nos dados abaixo, escreva a seção "{section_label}" do CIM para a empresa "{company_name}".

DADOS EXTRAÍDOS DOS DOCUMENTOS:
{content}
{tables_block}

INSTRUÇÃO:
- Use título Markdown: ## {section_label}
- Seja direto, executivo e preciso.
- Apresente tabelas quando os dados permitirem.
- Não interpole, extrapole ou invente nada além do que está nos dados.
- Se algum sub-tópico esperado não tiver dados, marque como "{NOT_AVAILABLE}"."""

    return instruction


def build_full_report_prompt(structured_json: str, company_name: str) -> str:
    """
    Alternativa: gera o relatório inteiro em uma única chamada.
    Usar quando o modelo suporta contexto longo suficiente.
    """
    return f"""Com base EXCLUSIVAMENTE nos dados estruturados abaixo, gere um CIM completo e profissional para a empresa "{company_name}".

DADOS ESTRUTURADOS (JSON):
{structured_json}

ESTRUTURA OBRIGATÓRIA DO RELATÓRIO (nesta ordem):
1. ## Executive Summary
2. ## Visão Geral da Empresa
3. ## Produtos e Serviços
4. ## Modelo de Receita
5. ## Desempenho Financeiro Histórico
6. ## Balanço Patrimonial
7. ## Fluxo de Caixa
8. ## Principais Destaques de Investimento
9. ## Riscos e Considerações
10. ## Assunções e Lacunas de Dados

REGRAS:
- Para cada seção, use somente os dados fornecidos no campo correspondente do JSON.
- Se o campo estiver como "{NOT_AVAILABLE}", escreva isso na seção e avance.
- Reproduza tabelas em Markdown quando presentes.
- Tom: executivo, preciso, sem floreios.
- Idioma: português brasileiro formal.
- Ao final, liste TODOS os gaps identificados na seção "Assunções e Lacunas".
"""


# ── Labels de seção para exibição ──────────────────────────────────────────

SECTION_LABELS: dict[str, str] = {
    "executive_summary": "Executive Summary",
    "company_overview": "Visão Geral da Empresa",
    "products_and_services": "Produtos e Serviços",
    "revenue_model": "Modelo de Receita",
    "financial_performance": "Desempenho Financeiro Histórico",
    "balance_sheet": "Balanço Patrimonial",
    "cash_flow": "Fluxo de Caixa",
    "investment_highlights": "Principais Destaques de Investimento",
    "risks": "Riscos e Considerações",
    "assumptions_and_gaps": "Assunções e Lacunas de Dados",
}
