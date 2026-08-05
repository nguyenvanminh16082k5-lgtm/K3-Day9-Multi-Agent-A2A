from typing import Dict, Any, Type, TypeVar, Optional
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class BaseLLMProvider:
    """
    Abstract Base Class for LLM Providers (<= 10B Parameters).
    Provides structured output decoding and deterministic fallbacks.
    """
    def __init__(self, model_name: str, api_key: str = ""):
        self.model_name = model_name
        self.api_key = api_key

    def generate_structured(
        self,
        prompt: str,
        response_schema: Type[T],
        system_prompt: str = "",
        fallback_data: Optional[Dict[str, Any]] = None
    ) -> T:
        """
        Subclasses override this method to call provider APIs.
        If API key is missing or call fails, returns response_schema populated from fallback_data.
        """
        if fallback_data is not None:
            return response_schema.model_validate(fallback_data)
        raise NotImplementedError("Subclasses must implement generate_structured()")
