from src.config import (
    AGENT_CONFIG,
    OPENAI_API_KEY,
    GROQ_API_KEY,
    TOGETHER_API_KEY,
    OPENROUTER_API_KEY
)
from src.providers.base import BaseLLMProvider
from src.providers.openai_provider import OpenAIProvider
from src.providers.groq_provider import GroqProvider
from src.providers.together_provider import TogetherProvider
from src.providers.openrouter_provider import OpenRouterProvider


class ProviderFactory:
    """
    Factory creating LLM Provider instances for each agent based on .env and config mapping.
    """
    @staticmethod
    def get_provider_for_agent(agent_name: str) -> BaseLLMProvider:
        cfg = AGENT_CONFIG.get(agent_name, {"provider": "openai", "model": "gpt-4o-mini"})
        provider_type = cfg["provider"].lower()
        model_name = cfg["model"]

        if provider_type == "openai":
            return OpenAIProvider(model_name=model_name, api_key=OPENAI_API_KEY)
        elif provider_type == "groq":
            return GroqProvider(model_name=model_name, api_key=GROQ_API_KEY)
        elif provider_type == "together":
            return TogetherProvider(model_name=model_name, api_key=TOGETHER_API_KEY)
        elif provider_type == "openrouter":
            return OpenRouterProvider(model_name=model_name, api_key=OPENROUTER_API_KEY)
        else:
            # Default fallback to OpenAIProvider
            return OpenAIProvider(model_name=model_name, api_key=OPENAI_API_KEY)
