"""Chat helpers used by planner, translator and fixer.

Public surface stays the same for callers: NANO / SUPER / ULTRA model ids,
chat(), chat_sql(), usage, usage_report(). The active provider is chosen with
LLM_PROVIDER (default: nebius). Clients are created lazily so imports work
without API keys (needed for unit tests and config inspection).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

from lakeshift.llm_config import (
    NEBIUS_BASE_URL,
    ProviderConfig,
    load_config,
    require_api_key,
    short_model_name,
)

load_dotenv()

# Resolved at import from env only (no network, no key required).
_boot = load_config()
SERVERLESS_BASE_URL = _boot.base_url or NEBIUS_BASE_URL
DEFAULT_NANO = _boot.nano
NANO = _boot.nano
SUPER = _boot.super
ULTRA = _boot.ultra
TIMEOUT = _boot.timeout
STRUCTURED = _boot.structured
EFFORT = dict(_boot.effort)

usage: dict[str, int] = {}
details: dict[str, dict[str, int]] = {}

SQL_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "sql_answer",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}, "notes": {"type": "string"}},
            "required": ["sql", "notes"],
            "additionalProperties": False,
        },
    },
}
JSON_HINT = (
    '\nReply as JSON with two keys: "sql" (the complete SQL statement, '
    'nothing else) and "notes" (one short sentence).'
)

_unsupported: set[tuple[str, str]] = set()
_runtime: dict[str, Any] = {}


@dataclass
class _Usage:
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    reasoning_tokens: int = 0


def reload_config(environ: dict[str, str] | None = None) -> ProviderConfig:
    """Re-read provider settings (tests and rare runtime switches)."""
    global NANO, SUPER, ULTRA, TIMEOUT, STRUCTURED, EFFORT, SERVERLESS_BASE_URL, DEFAULT_NANO
    cfg = load_config(environ)
    NANO = cfg.nano
    SUPER = cfg.super
    ULTRA = cfg.ultra
    DEFAULT_NANO = cfg.nano
    SERVERLESS_BASE_URL = cfg.base_url or NEBIUS_BASE_URL
    TIMEOUT = cfg.timeout
    STRUCTURED = cfg.structured
    EFFORT = dict(cfg.effort)
    _runtime.clear()
    _unsupported.clear()
    _runtime["config"] = cfg
    return cfg


def get_config() -> ProviderConfig:
    if "config" not in _runtime:
        _runtime["config"] = load_config()
    return _runtime["config"]


def active_provider_label() -> str:
    cfg = get_config()
    return f"{cfg.provider} ({short_model_name(cfg.nano)} / {short_model_name(cfg.super)} / {short_model_name(cfg.ultra)})"


def _record(model: str, u: _Usage) -> None:
    usage[model] = usage.get(model, 0) + (u.total_tokens or 0)
    d = details.setdefault(
        model, {"calls": 0, "prompt": 0, "cached": 0, "completion": 0, "reasoning": 0}
    )
    d["calls"] += 1
    d["prompt"] += u.prompt_tokens or 0
    d["completion"] += u.completion_tokens or 0
    d["cached"] += u.cached_tokens or 0
    d["reasoning"] += u.reasoning_tokens or 0


def _usage_from_openai(u) -> _Usage:
    if u is None:
        return _Usage()
    p = getattr(u, "prompt_tokens_details", None)
    c = getattr(u, "completion_tokens_details", None)
    return _Usage(
        total_tokens=getattr(u, "total_tokens", 0) or 0,
        prompt_tokens=getattr(u, "prompt_tokens", 0) or 0,
        completion_tokens=getattr(u, "completion_tokens", 0) or 0,
        cached_tokens=(getattr(p, "cached_tokens", 0) or 0) if p else 0,
        reasoning_tokens=(getattr(c, "reasoning_tokens", 0) or 0) if c else 0,
    )


def _usage_from_anthropic(u) -> _Usage:
    if u is None:
        return _Usage()
    prompt = getattr(u, "input_tokens", 0) or 0
    completion = getattr(u, "output_tokens", 0) or 0
    cached = getattr(u, "cache_read_input_tokens", 0) or 0
    return _Usage(
        total_tokens=prompt + completion,
        prompt_tokens=prompt,
        completion_tokens=completion,
        cached_tokens=cached,
        reasoning_tokens=0,
    )


class _OpenAIBackend:
    """Nebius, Azure OpenAI, Gemini (OpenAI-compatible), and generic OpenAI-compatible."""

    def __init__(self, cfg: ProviderConfig):
        from openai import OpenAI, AzureOpenAI

        self.cfg = cfg
        self._OpenAI = OpenAI
        self._AzureOpenAI = AzureOpenAI
        self._APIStatusError = __import__("openai", fromlist=["APIStatusError"]).APIStatusError
        self._APITimeoutError = __import__("openai", fromlist=["APITimeoutError"]).APITimeoutError
        self._APIConnectionError = __import__(
            "openai", fromlist=["APIConnectionError"]
        ).APIConnectionError
        require_api_key(cfg)

        if cfg.provider == "azure_openai":
            if not cfg.base_url:
                raise RuntimeError("Set AZURE_OPENAI_ENDPOINT for LLM_PROVIDER=azure_openai.")
            self.client = AzureOpenAI(
                azure_endpoint=cfg.base_url.rstrip("/"),
                api_key=cfg.api_key,
                api_version=cfg.api_version or "2024-10-21",
                timeout=cfg.timeout,
                max_retries=1,
            )
            self.nano_client = self.client
        else:
            base = cfg.base_url or NEBIUS_BASE_URL
            self.client = OpenAI(
                base_url=base, api_key=cfg.api_key, timeout=cfg.timeout, max_retries=1
            )
            if cfg.provider == "nebius" and cfg.dedicated_nano_base_url:
                self.nano_client = OpenAI(
                    base_url=cfg.dedicated_nano_base_url,
                    api_key=cfg.api_key,
                    timeout=cfg.timeout,
                    max_retries=1,
                )
            else:
                self.nano_client = self.client

    def complete(
        self,
        model: str,
        system: str,
        user: str,
        *,
        effort: str | None,
        structured: bool,
    ) -> tuple[str, _Usage]:
        api = self.nano_client if model == self.cfg.nano else self.client
        use_effort, use_structured = effort, structured
        while True:
            kw: dict[str, Any] = {}
            if use_effort and (model, "effort") not in _unsupported:
                kw["reasoning_effort"] = use_effort
            if use_structured and (model, "json") not in _unsupported:
                kw["response_format"] = SQL_SCHEMA
            try:
                r = api.chat.completions.create(
                    model=model,
                    temperature=0,
                    max_tokens=12000,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    **kw,
                )
            except self._APIStatusError as e:
                if e.status_code in (400, 422) and kw:
                    bad = (
                        "effort"
                        if "reasoning_effort" in kw and "reasoning_effort" in str(e)
                        else "json"
                        if "response_format" in kw
                        else "effort"
                    )
                    _unsupported.add((model, bad))
                    print(
                        f"    {short_model_name(model)} rejected {bad} option, "
                        "continuing without it"
                    )
                    if bad == "effort":
                        use_effort = None
                    else:
                        use_structured = False
                    continue
                raise
            text = (r.choices[0].message.content or "") if r.choices else ""
            return text, _usage_from_openai(r.usage)


class _AnthropicBackend:
    def __init__(self, cfg: ProviderConfig):
        try:
            import anthropic
        except ImportError as e:
            raise RuntimeError(
                "Install the anthropic package to use LLM_PROVIDER=anthropic "
                "(pip install anthropic)."
            ) from e
        require_api_key(cfg)
        self.cfg = cfg
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=cfg.api_key, timeout=cfg.timeout)

    def complete(
        self,
        model: str,
        system: str,
        user: str,
        *,
        effort: str | None,
        structured: bool,
    ) -> tuple[str, _Usage]:
        # Anthropic has no OpenAI-style response_format / reasoning_effort here;
        # structured mode relies on the JSON hint in the system prompt instead.
        msg = self.client.messages.create(
            model=model,
            max_tokens=12000,
            temperature=0,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        parts = []
        for block in msg.content or []:
            if getattr(block, "type", None) == "text":
                parts.append(block.text)
        return "\n".join(parts), _usage_from_anthropic(msg.usage)


def _backend():
    if "backend" not in _runtime:
        cfg = get_config()
        if cfg.provider == "anthropic":
            _runtime["backend"] = _AnthropicBackend(cfg)
        else:
            _runtime["backend"] = _OpenAIBackend(cfg)
    return _runtime["backend"]


def chat(model, system, user, retries=2, structured=False):
    """One chat call. Static system prompt first so repeated calls can share a cache."""
    from openai import APITimeoutError, APIConnectionError

    backend = _backend()
    anthropic_timeouts = ()
    try:
        import anthropic as _anthropic_mod

        anthropic_timeouts = (
            _anthropic_mod.APITimeoutError,
            _anthropic_mod.APIConnectionError,
        )
    except ImportError:
        pass

    for attempt in range(retries + 1):
        effort = EFFORT.get(model) if (model, "effort") not in _unsupported else None
        use_structured = structured and (model, "json") not in _unsupported
        try:
            text, u = backend.complete(
                model, system, user, effort=effort, structured=use_structured
            )
        except (*anthropic_timeouts, APITimeoutError, APIConnectionError):
            print(
                f"    {short_model_name(model)} timed out (attempt {attempt + 1}), "
                + ("retrying..." if attempt < retries else "moving on")
            )
            continue
        _record(model, u)
        if text and text.strip():
            return text
        print(
            f"    empty reply from {short_model_name(model)}, "
            + ("retrying..." if attempt < retries else "moving on")
        )
    return ""


def chat_sql(model, system, user):
    """Ask for SQL. Structured JSON when enabled and supported; else raw text."""
    if not STRUCTURED or (model, "json") in _unsupported:
        return chat(model, system, user)
    text = chat(model, system + JSON_HINT, user, structured=True)
    try:
        sql = json.loads(text).get("sql", "")
        if isinstance(sql, str) and sql.strip():
            return sql.strip()
    except (ValueError, AttributeError):
        pass
    return text


def usage_report():
    """Per-model usage for migrated/usage.json, keyed by short model name."""
    return {short_model_name(k): dict(v) for k, v in details.items()}
