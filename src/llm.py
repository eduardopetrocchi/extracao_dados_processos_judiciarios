"""Configuração e inicialização dos modelos de linguagem (Gemini, Mistral e Groq)."""

import json
import os
from typing import Any, Literal

from dotenv import find_dotenv, load_dotenv
from google import genai
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_groq import ChatGroq
from langchain_mistralai import ChatMistralAI
from pydantic import BaseModel

AVAILABLE_MODELS: dict[str, list[dict[str, str]]] = {
    "gemini": [
        {"id": "gemini-4-hydrogen", "label": "Gemini 4 Hydrogen (padrão — equilibrado, 1M)"},
        {"id": "gemini-4-neon", "label": "Gemini 4 Neon (fronteira, alta precisão, 1M)"},
        {"id": "gemini-4-carbon", "label": "Gemini 4 Carbon (raciocínio máximo, 1M)"},
        {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite (ultra rápido, 1M)"},
    ],
    "mistral": [
        {"id": "ministral-14b-latest", "label": "Ministral 14B Latest (padrão)"},
        {"id": "mistral-small-latest", "label": "Mistral Small Latest"},
        {"id": "mistral-medium-latest", "label": "Mistral Medium Latest"},
        {"id": "mistral-large-latest", "label": "Mistral Large Latest"},
    ],
    "groq": [
        {"id": "openai/gpt-oss-120b", "label": "GPT-OSS 120B (padrão)"},
        {"id": "openai/gpt-oss-20b", "label": "GPT-OSS 20B (mais rápido)"},
        {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B Versatile"},
        {"id": "meta-llama/llama-4-scout-17b-16e-instruct", "label": "Llama 4 Scout 17B"},
    ],
}

DEFAULT_MODELS = {
    provider: models[0]["id"] for provider, models in AVAILABLE_MODELS.items()
}


class GeminiInteractionsLLM(Runnable):
    """Adaptador LangChain Runnable para a Interactions API do SDK oficial google-genai."""

    # Modelos Gemini atuais possuem janela de 1M de tokens; 300k chars (~75k tokens) evita chunking desnecessário
    recommended_max_chars = 300_000

    def __init__(
        self,
        model: str = DEFAULT_MODELS["gemini"],
        api_key: str | None = None,
        temperature: float = 0,
        max_tokens: int = 8192,
        thinking_level: str = "low",
        timeout_ms: int = 120_000,
        response_schema: type[BaseModel] | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.thinking_level = thinking_level
        self.timeout_ms = timeout_ms
        self.response_schema = response_schema
        self._client = genai.Client(
            api_key=api_key,
            http_options={
                "timeout": timeout_ms,
                "headers": {"Api-Revision": "2026-05-20"},
            },
        )

    def with_structured_output(self, schema: type[BaseModel]) -> "GeminiInteractionsLLM":
        return GeminiInteractionsLLM(
            model=self.model,
            api_key=self.api_key,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            thinking_level=self.thinking_level,
            timeout_ms=self.timeout_ms,
            response_schema=schema,
        )

    @staticmethod
    def _prompt_to_text(prompt_value: Any) -> str:
        if hasattr(prompt_value, "to_string"):
            return prompt_value.to_string()
        if hasattr(prompt_value, "content"):
            return str(prompt_value.content)
        return str(prompt_value)

    @staticmethod
    def _extract_output_text(interaction: Any) -> str:
        text = getattr(interaction, "output_text", None)
        if text:
            return str(text)
        parts: list[str] = []
        for step in getattr(interaction, "steps", None) or []:
            if getattr(step, "type", None) != "model_output":
                continue
            for item in getattr(step, "content", None) or []:
                item_text = getattr(item, "text", None)
                if item_text:
                    parts.append(str(item_text))
        return "".join(parts)

    def invoke(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        sdk_version = getattr(genai, "__version__", "0.0.0")
        try:
            major = int(str(sdk_version).split(".")[0])
        except ValueError:
            major = 0
        if major < 2:
            raise RuntimeError(
                f"Versão incompatível do SDK google-genai ({sdk_version}). "
                "É necessário google-genai>=3.9.0 com Python>=3.11. "
                "Na Vercel, verifique se o runtime Python 3.12+ está configurado e refaça o deploy."
            )

        prompt_text = self._prompt_to_text(input)
        generation_config: dict[str, Any] = {
            "max_output_tokens": self.max_tokens,
        }
        if self.model.startswith("gemini-4-"):
            generation_config["thinking_level"] = self.thinking_level

        params: dict[str, Any] = {
            "model": self.model,
            "input": prompt_text,
            "generation_config": generation_config,
            "store": False,
        }
        if self.response_schema is not None:
            params["response_format"] = self.response_schema.model_json_schema()

        interaction = self._client.interactions.create(**params)
        output_text = self._extract_output_text(interaction)

        if self.response_schema is not None:
            return self.response_schema.model_validate(json.loads(output_text))
        return AIMessage(content=output_text)


def create_gemini_llm(
    model: str = DEFAULT_MODELS["gemini"],
    temperature: float = 0,
    max_tokens: int = 8192,
    thinking_level: str = "low",
    api_key: str | None = None,
    allow_env_fallback: bool = True,
) -> GeminiInteractionsLLM:
    """Instancia o cliente Gemini usando a API Key informada (ou .env se permitido)."""
    resolved_key = (api_key or "").strip()
    if not resolved_key and allow_env_fallback:
        load_dotenv(find_dotenv(usecwd=True))
        resolved_key = (os.getenv("GEMINI_API_KEY") or "").strip()

    if not resolved_key:
        raise EnvironmentError(
            "API Key do Gemini obrigatória. Informe sua chave para continuar."
        )

    return GeminiInteractionsLLM(
        model=model,
        api_key=resolved_key,
        temperature=temperature,
        max_tokens=max_tokens,
        thinking_level=thinking_level,
    )


def create_mistral_llm(
    model: str = DEFAULT_MODELS["mistral"],
    temperature: float = 0,
    max_tokens: int = 4096,
    max_retries: int = 2,
    api_key: str | None = None,
    allow_env_fallback: bool = True,
) -> ChatMistralAI:
    """Instancia ChatMistralAI usando a API Key informada (ou .env se permitido)."""
    resolved_key = (api_key or "").strip()
    if not resolved_key and allow_env_fallback:
        load_dotenv(find_dotenv(usecwd=True))
        resolved_key = (os.getenv("MISTRAL_API_KEY") or "").strip()

    if not resolved_key:
        raise EnvironmentError(
            "API Key da Mistral obrigatória. Informe sua chave para continuar."
        )

    return ChatMistralAI(
        model_name=model,
        api_key=resolved_key,
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=max_retries,
    )


def create_llm(
    model: str | None = None,
    temperature: float = 0,
    max_tokens: int = 4096,
    reasoning_effort: str = "low",
    max_retries: int = 2,
    provider: Literal["gemini", "groq", "mistral"] = "gemini",
    api_key: str | None = None,
    allow_env_fallback: bool = True,
) -> GeminiInteractionsLLM | ChatGroq | ChatMistralAI:
    """Instancia o cliente LLM (Gemini, Mistral ou Groq) usando a API Key informada."""
    provider_key = provider.lower().strip()
    if provider_key not in DEFAULT_MODELS:
        raise ValueError(
            f"Provedor '{provider}' não suportado. Use 'gemini', 'mistral' ou 'groq'."
        )

    resolved_model = (model or "").strip() or DEFAULT_MODELS[provider_key]

    if provider_key == "gemini":
        return create_gemini_llm(
            model=resolved_model,
            temperature=temperature,
            max_tokens=max(max_tokens, 8192),
            thinking_level=reasoning_effort,
            api_key=api_key,
            allow_env_fallback=allow_env_fallback,
        )

    if provider_key == "mistral":
        return create_mistral_llm(
            model=resolved_model,
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=max_retries,
            api_key=api_key,
            allow_env_fallback=allow_env_fallback,
        )

    resolved_key = (api_key or "").strip()
    if not resolved_key and allow_env_fallback:
        load_dotenv(find_dotenv(usecwd=True))
        resolved_key = (os.getenv("GROQ_API_KEY") or "").strip()

    if not resolved_key:
        raise EnvironmentError(
            "API Key da Groq obrigatória. Informe sua chave para continuar."
        )

    groq_kwargs: dict[str, Any] = {
        "model": resolved_model,
        "api_key": resolved_key,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "timeout": None,
        "max_retries": max_retries,
    }
    # reasoning_effort só é suportado pelos modelos gpt-oss na Groq
    if "gpt-oss" in resolved_model:
        groq_kwargs["reasoning_effort"] = reasoning_effort

    return ChatGroq(**groq_kwargs)
