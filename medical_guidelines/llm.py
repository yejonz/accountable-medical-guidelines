"""Optional LLM provider layer.

Nothing in the core pipeline requires an LLM. ``LLMClient`` is a tiny protocol;
``AnthropicClient`` implements it with the official ``anthropic`` SDK (install
with ``pip install -e ".[llm]"``; credentials come from the environment, e.g.
``ANTHROPIC_API_KEY`` or an ``ant auth login`` profile - never commit keys).
Tests use ``FakeLLMClient``.
"""

from __future__ import annotations

import json
from typing import Callable, Protocol

DEFAULT_MODEL = "claude-opus-5-5"


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    model: str

    def complete_json(self, *, system: str, user: str, schema: dict) -> dict: ...

    def complete_text(self, *, system: str, user: str) -> str: ...


class AnthropicClient:
    """Claude via the Messages API, with structured JSON output when a schema is given.

    Uses server-side refusal fallbacks (``fallbacks="default"``, beta
    ``server-side-fallback-2026-07-01``) so a policy decline is retried on a
    fallback model; ``stop_reason == "refusal"`` after that raises ``LLMError``.
    """

    def __init__(self, model: str = DEFAULT_MODEL, effort: str = "medium", max_tokens: int = 16000,
                 use_fallbacks: bool = True):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise LLMError('anthropic SDK not installed; run pip install -e ".[llm]"') from e
        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model, self.effort, self.max_tokens, self.use_fallbacks = model, effort, max_tokens, use_fallbacks

    def _create(self, system: str, user: str, output_config: dict):
        kwargs = dict(model=self.model, max_tokens=self.max_tokens, system=system,
                      messages=[{"role": "user", "content": user}], output_config=output_config)
        try:
            if self.use_fallbacks:
                resp = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
            else:
                resp = self.client.messages.create(**kwargs)
        except self._anthropic.APIStatusError as e:
            raise LLMError(f"API error {e.status_code}: {e.message}") from e
        except self._anthropic.APIConnectionError as e:
            raise LLMError(f"connection error: {e}") from e
        if resp.stop_reason == "refusal":
            raise LLMError(f"model refused: {getattr(resp.stop_details, 'category', None)}")
        if resp.stop_reason == "max_tokens":
            raise LLMError("response truncated at max_tokens")
        return "".join(b.text for b in resp.content if b.type == "text")

    def complete_json(self, *, system: str, user: str, schema: dict) -> dict:
        text = self._create(system, user, {"effort": self.effort,
                                           "format": {"type": "json_schema", "schema": schema}})
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMError(f"invalid JSON from model: {e}") from e

    def complete_text(self, *, system: str, user: str) -> str:
        return self._create(system, user, {"effort": self.effort})


class FakeLLMClient:
    """Deterministic stand-in for tests: responses come from callables or fixed values."""

    model = "fake"

    def __init__(self, json_response: dict | Callable[[str, str], dict] | None = None,
                 text_response: str | Callable[[str, str], str] | None = None):
        self.json_response, self.text_response = json_response, text_response
        self.calls: list[tuple[str, str, str]] = []

    def complete_json(self, *, system: str, user: str, schema: dict) -> dict:
        self.calls.append(("json", system, user))
        r = self.json_response
        return r(system, user) if callable(r) else r

    def complete_text(self, *, system: str, user: str) -> str:
        self.calls.append(("text", system, user))
        r = self.text_response
        return r(system, user) if callable(r) else r
