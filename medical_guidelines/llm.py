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


class ClaudeCodeClient:
    """Calls Claude through a fresh, isolated headless Claude Code session (``claude -p``).

    Uses the local Claude Code login instead of an API key. Each request runs in an
    empty temporary directory with no tools, no settings sources, no MCP servers, no
    session persistence and a replacement system prompt, so the model sees only the
    prompt (plus Claude Code's small harness preamble - a methodological difference
    from a raw Messages API call that results must disclose).
    """

    def __init__(self, model: str = DEFAULT_MODEL, effort: str = "medium", timeout_s: int = 600,
                 executable: str = "claude"):
        import shutil
        import tempfile

        if shutil.which(executable) is None:
            raise LLMError(f"{executable!r} CLI not found on PATH")
        self.model, self.effort, self.timeout_s, self.executable = model, effort, timeout_s, executable
        self.workdir = tempfile.mkdtemp(prefix="cc_isolated_")
        self.total_cost_usd = 0.0

    def _run(self, system: str, user: str, schema: dict | None) -> dict:
        import subprocess

        cmd = [self.executable, "-p", "--model", self.model, "--effort", self.effort, "--tools", "",
               "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
               "--output-format", "json", "--system-prompt", system]
        if schema is not None:
            cmd += ["--json-schema", json.dumps(schema)]
        try:
            proc = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=self.workdir,
                                  timeout=self.timeout_s)
        except subprocess.TimeoutExpired as e:
            raise LLMError(f"claude -p timed out after {self.timeout_s}s") from e
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise LLMError(f"claude -p returned non-JSON (exit {proc.returncode}): {proc.stderr[-500:]}") from e
        self.total_cost_usd += float(data.get("total_cost_usd") or 0.0)
        if data.get("is_error") or data.get("subtype") != "success":
            raise LLMError(f"claude -p error: {data.get('subtype')} {data.get('api_error_status')} "
                           f"{str(data.get('result'))[:300]}")
        return data

    def complete_json(self, *, system: str, user: str, schema: dict) -> dict:
        data = self._run(system, user, schema)
        out = data.get("structured_output")
        if out is None:
            try:
                out = json.loads(data.get("result") or "")
            except json.JSONDecodeError as e:
                raise LLMError("no structured output returned") from e
        return out

    def complete_text(self, *, system: str, user: str) -> str:
        return self._run(system, user, None).get("result") or ""


class CachedLLMClient:
    """Disk cache in front of any LLMClient, keyed by (model, kind, system, user, schema).

    Makes live runs reproducible, resumable and auditable: each response is stored
    as one JSON file (synthetic inputs + model output only). Errors are not cached.
    """

    def __init__(self, inner: LLMClient, cache_dir):
        from pathlib import Path

        self.inner = inner
        self.model = inner.model
        self.dir = Path(cache_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.hits = self.misses = 0

    def _key(self, kind: str, system: str, user: str, schema: dict | None) -> str:
        import hashlib

        blob = json.dumps([self.model, kind, system, user, schema], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:24]

    def _get(self, kind, system, user, schema, call):
        path = self.dir / f"{self._key(kind, system, user, schema)}.json"
        if path.exists():
            self.hits += 1
            return json.loads(path.read_text())["response"]
        self.misses += 1
        resp = call()
        path.write_text(json.dumps({"model": self.model, "kind": kind, "system": system, "user": user,
                                    "schema": schema, "response": resp}, indent=1) + "\n")
        return resp

    def complete_json(self, *, system: str, user: str, schema: dict) -> dict:
        return self._get("json", system, user, schema,
                         lambda: self.inner.complete_json(system=system, user=user, schema=schema))

    def complete_text(self, *, system: str, user: str) -> str:
        return self._get("text", system, user, None,
                         lambda: self.inner.complete_text(system=system, user=user))
