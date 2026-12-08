"""OpenAI-compatible LLM provider. Disabled unless LLM_MODEL and a key or base URL are set."""
import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

log = logging.getLogger("regulens.llm")
T = TypeVar("T", bound=BaseModel)


@dataclass
class Usage:
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0


class LLMError(RuntimeError):
    pass


@lru_cache
def _client():
    s = get_settings()
    kwargs = dict(api_key=s.llm_api_key or "not-needed", base_url=s.llm_base_url or None, timeout=90, max_retries=2)
    if s.langfuse_public_key and s.langfuse_secret_key:
        try:
            import os

            os.environ.setdefault("LANGFUSE_PUBLIC_KEY", s.langfuse_public_key)
            os.environ.setdefault("LANGFUSE_SECRET_KEY", s.langfuse_secret_key)
            os.environ.setdefault("LANGFUSE_HOST", s.langfuse_host)
            from langfuse.openai import OpenAI

            return OpenAI(**kwargs)
        except ImportError:
            log.warning("Langfuse keys are set but the langfuse package is not installed")
    from openai import OpenAI

    return OpenAI(**kwargs)


def complete_json(system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
    """JSON completion validated with Pydantic; one repair attempt on invalid output."""
    s = get_settings()
    if not s.llm_enabled:
        raise LLMError("No LLM provider is configured")
    usage = Usage(s.llm_model)
    messages = [
        {"role": "system", "content": f"{system}\n\nReturn one JSON object matching this JSON Schema:\n"
                                      f"{json.dumps(schema.model_json_schema())}"},
        {"role": "user", "content": user},
    ]
    err = ""
    for _ in range(2):
        try:
            r = _client().chat.completions.create(
                model=s.llm_model, messages=messages, response_format={"type": "json_object"}
            )
        except Exception as e:
            raise LLMError(f"LLM request failed: {type(e).__name__}") from e
        if r.usage:
            usage.tokens_in += r.usage.prompt_tokens
            usage.tokens_out += r.usage.completion_tokens
            usage.cost = (usage.tokens_in * s.llm_input_cost_per_mtok
                          + usage.tokens_out * s.llm_output_cost_per_mtok) / 1e6
        content = r.choices[0].message.content or ""
        try:
            return schema.model_validate_json(content), usage
        except ValidationError as e:
            err = str(e)[:800]
            messages += [{"role": "assistant", "content": content},
                         {"role": "user", "content": f"That output was invalid:\n{err}\nReturn corrected JSON only."}]
    raise LLMError(f"LLM output failed validation: {err}")
