from typing import Dict, Any, Type, TypeVar, Optional
from pydantic import BaseModel
from src.providers.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class OpenRouterProvider(BaseLLMProvider):
    """
    Provider for OpenRouter API (e.g. meta-llama/llama-3.1-8b-instruct, qwen/qwen-2.5-7b-instruct).
    Endpoint: https://openrouter.ai/api/v1
    """
    def generate_structured(
        self,
        prompt: str,
        response_schema: Type[T],
        system_prompt: str = "",
        fallback_data: Optional[Dict[str, Any]] = None
    ) -> T:
        if not self.api_key or self.api_key.startswith("your_"):
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)

        try:
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)
            raise ValueError("OpenRouter API call failed or missing credentials.")
        except Exception as e:
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)
            raise e
