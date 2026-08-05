import json
import urllib.request
import urllib.error
from typing import Dict, Any, Type, TypeVar, Optional
from pydantic import BaseModel
from src.providers.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class OpenAIProvider(BaseLLMProvider):
    """
    Provider for OpenAI API (e.g. gpt-4o-mini).
    Uses native urllib HTTP request for zero-dependency live API calls.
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

        url = "https://api.openai.com/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key.strip()}",
            "Content-Type": "application/json"
        }

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model_name,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "temperature": 0.0
        }

        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                content = result["choices"][0]["message"]["content"]
                parsed_json = json.loads(content)
                return response_schema.model_validate(parsed_json)
        except Exception as e:
            # Fallback gracefully if network/quota error occurs
            if fallback_data is not None:
                return response_schema.model_validate(fallback_data)
            raise e
