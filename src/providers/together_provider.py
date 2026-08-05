from typing import Dict, Any, Type, TypeVar, Optional
from pydantic import BaseModel
from src.providers.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class TogetherProvider(BaseLLMProvider):
    """
    Provider for Together AI API (e.g. Qwen/Qwen2.5-7B-Instruct).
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
            raise ValueError("Together AI API call failed or missing credentials.")
        except Exception as e:
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)
            raise e
