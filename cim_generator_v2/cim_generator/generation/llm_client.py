"""
generation/llm_client.py — Etapa 6 (parte 1): Cliente LLM agnóstico de provider.

Para trocar de Anthropic → OpenAI: altere LLM_PROVIDER em config.py.
Para adicionar Ollama/local: implemente _call_ollama abaixo.
"""

from config import (
    ANTHROPIC_API_KEY,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_PROVIDER,
    LLM_TEMPERATURE,
    LOGS_DIR,
    OPENAI_API_KEY,
)
from utils.logger import get_logger

logger = get_logger("llm_client", LOGS_DIR)


class LLMClient:
    """
    Interface unificada para chamadas a LLMs.
    Adicione novos providers implementando métodos _call_<provider>.
    """

    def __init__(
        self,
        provider: str = LLM_PROVIDER,
        model: str = LLM_MODEL,
        max_tokens: int = LLM_MAX_TOKENS,
        temperature: float = LLM_TEMPERATURE,
    ):
        self.provider = provider
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        logger.info(f"LLMClient inicializado: provider={provider}, model={model}")

    def call(self, system_prompt: str, user_prompt: str) -> tuple[str, dict]:
        """
        Chama o LLM e retorna (texto_da_resposta, info_de_uso).
        info_de_uso = {"input_tokens": int, "output_tokens": int}
        """
        dispatch = {
            "anthropic": self._call_anthropic,
            "openai": self._call_openai,
            "ollama": self._call_ollama,
        }

        handler = dispatch.get(self.provider)
        if handler is None:
            raise ValueError(
                f"Provider '{self.provider}' não suportado. "
                f"Opções: {list(dispatch.keys())}"
            )

        logger.debug(
            f"Chamando LLM | provider={self.provider} | "
            f"system={len(system_prompt)} chars | user={len(user_prompt)} chars"
        )

        text, usage = handler(system_prompt, user_prompt)
        logger.info(
            f"Resposta LLM: {len(text)} chars | "
            f"tokens: input={usage.get('input_tokens','?')}, "
            f"output={usage.get('output_tokens','?')}"
        )
        return text, usage

    # ── Anthropic ────────────────────────────────────────────────────────────

    def _call_anthropic(self, system: str, user: str) -> tuple[str, dict]:
        try:
            import anthropic
        except ImportError:
            raise ImportError("Execute: pip install anthropic")

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        response = client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )

        text = response.content[0].text
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }
        return text, usage

    # ── OpenAI ───────────────────────────────────────────────────────────────

    def _call_openai(self, system: str, user: str) -> tuple[str, dict]:
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError("Execute: pip install openai")

        client = OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )

        text = response.choices[0].message.content
        usage = {
            "input_tokens": response.usage.prompt_tokens,
            "output_tokens": response.usage.completion_tokens,
        }
        return text, usage

    # ── Ollama (local) ───────────────────────────────────────────────────────

    def _call_ollama(self, system: str, user: str) -> tuple[str, dict]:
        """
        Integração com Ollama rodando localmente.
        Configurar: OLLAMA_BASE_URL no ambiente ou alterar a URL abaixo.
        """
        import os
        import requests

        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        payload = {
            "model": self.model,
            "prompt": f"{system}\n\n{user}",
            "stream": False,
        }
        response = requests.post(f"{base_url}/api/generate", json=payload, timeout=120)
        response.raise_for_status()
        data = response.json()

        return data.get("response", ""), {
            "input_tokens": data.get("prompt_eval_count", 0),
            "output_tokens": data.get("eval_count", 0),
        }
