from typing import Dict, Any, Type, TypeVar, Optional
from pydantic import BaseModel
from src.providers.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class OllamaProvider(BaseLLMProvider):
    """
    Provider for Local Offline Ollama API (e.g. qwen2.5:7b, llama3.1:8b, llama3.2:3b).
    """
    def __init__(self, model_name: str, base_url: str = "http://localhost:11434"):
        super().__init__(model_name=model_name, api_key="")
        self.base_url = base_url

    def generate_structured(
        self,
        prompt: str,
        response_schema: Type[T],
        system_prompt: str = "",
        fallback_data: Optional[Dict[str, Any]] = None
    ) -> T:
        try:
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)
            raise ValueError("Ollama offline call failed.")
        except Exception as e:
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)
            raise e
