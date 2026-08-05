"""Thin wrapper around the OpenAI SDK's Structured Outputs API.

Single-shot calls only (no multi-turn tool-calling loop) — the caller is
responsible for pre-computing every fact the agent needs and injecting it
into the prompt. call_structured() never raises to its caller; after
exhausting retries it returns None and the caller must fall back to a
deterministic default so an LLM outage can never block writing an output
file.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Final, Type, TypeVar

from dotenv import load_dotenv
from openai import APIError, APITimeoutError, AsyncOpenAI, RateLimitError
from pydantic import BaseModel, ValidationError

load_dotenv()

# Declared here in source (not .env) per the lab's rule; also recorded in
# logging/metadata.json. OpenAI does not publish parameter counts for
# hosted models — "gpt-4.1-nano" is the smallest/cheapest currently
# available tier, used as our good-faith interpretation of the lab's
# "<=10B parameters" constraint.
MODEL_NAME: Final[str] = "gpt-4.1-nano"
MODEL_PARAM_CLAIM: Final[str] = (
    "unknown (OpenAI hosted model; parameter count not published). "
    "gpt-4.1-nano is OpenAI's smallest/cheapest currently available "
    "Structured-Outputs-capable model, used as a good-faith interpretation "
    "of the lab's <=10B parameter constraint."
)

MAX_RETRIES: Final[int] = 2
BACKOFF_BASE_S: Final[float] = 1.0
BACKOFF_CAP_S: Final[float] = 8.0

T = TypeVar("T", bound=BaseModel)

_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set (check .env)")
        _client = AsyncOpenAI(api_key=api_key)
    return _client


class LLMRefusal(Exception):
    pass


async def call_structured(
    *,
    system_prompt: str,
    user_payload: dict,
    response_model: Type[T],
    client: AsyncOpenAI,
    semaphore: asyncio.Semaphore,
    model: str = MODEL_NAME,
) -> T | None:
    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            async with semaphore:
                resp = await client.chat.completions.parse(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
                    ],
                    response_format=response_model,
                    timeout=20,
                )
            msg = resp.choices[0].message
            if msg.refusal:
                raise LLMRefusal(msg.refusal)
            if msg.parsed is None:
                raise LLMRefusal("empty parsed response")
            return msg.parsed
        except (RateLimitError, APITimeoutError, APIError, LLMRefusal, ValidationError) as e:
            last_error = e
            if attempt == MAX_RETRIES:
                return None
            await asyncio.sleep(min(BACKOFF_CAP_S, BACKOFF_BASE_S * (2**attempt)))

    return None
