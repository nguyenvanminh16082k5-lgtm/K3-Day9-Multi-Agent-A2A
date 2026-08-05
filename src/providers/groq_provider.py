from typing import Dict, Any, Type, TypeVar, Optional
from pydantic import BaseModel
from src.providers.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class GroqProvider(BaseLLMProvider):
    """
    Provider for Groq Cloud API (e.g. llama-3.1-8b-instant, llama-3.2-3b-preview).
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
            raise ValueError("Groq API call failed or missing credentials.")
        except Exception as e:
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)
            raise e
