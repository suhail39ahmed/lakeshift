"""Provider selection and role-model defaults for LakeShift chat calls.

Nebius Token Factory (NVIDIA Nemotron) remains the default. Other providers are
selected with LLM_PROVIDER and the matching env / Streamlit secret keys.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping

PROVIDERS = (
    "nebius",
    "azure_openai",
    "anthropic",
    "gemini",
    "openai_compatible",
)

ROLES = ("nano", "super", "ultra")

DEFAULT_MODELS = {
    "nebius": {
        "nano": "nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B",
        "super": "nvidia/nemotron-3-super-120b-a12b",
        "ultra": "nvidia/Nemotron-3-Ultra-550b-a55b",
    },
    "azure_openai": {
        # Deployment names are Azure-specific; set AZURE_OPENAI_DEPLOYMENT_* or LLM_MODEL_*.
        "nano": "lakeshift-nano",
        "super": "lakeshift-super",
        "ultra": "lakeshift-ultra",
    },
    "anthropic": {
        "nano": "claude-haiku-4-5",
        "super": "claude-sonnet-4-5",
        "ultra": "claude-opus-4-5",
    },
    "gemini": {
        "nano": "gemini-2.5-flash",
        "super": "gemini-2.5-pro",
        "ultra": "gemini-2.5-pro",
    },
    "openai_compatible": {
        "nano": "gpt-4o-mini",
        "super": "gpt-4o",
        "ultra": "gpt-4o",
    },
}

# USD per 1M tokens (input, output). Only known prices; others omit cost rows.
PRICE_PER_1M = {
    "NVIDIA-Nemotron-3-Nano-30B-A3B": (0.06, 0.24),
    "nemotron-3-super-120b-a12b": (0.30, 0.90),
    "Nemotron-3-Ultra-550b-a55b": (1.00, 3.00),
}

CACHED_IN_PER_1M = {
    "NVIDIA-Nemotron-3-Nano-30B-A3B": 0.06,
    "nemotron-3-super-120b-a12b": 0.06,
    "Nemotron-3-Ultra-550b-a55b": 0.12,
}

ROLE_LABELS = {"nano": "Nano", "super": "Super", "ultra": "Ultra"}

NEBIUS_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def _get(src: Mapping[str, str], *names: str, default: str = "") -> str:
    for name in names:
        val = src.get(name)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return default


def normalize_provider(raw: str | None) -> str:
    name = (raw or "nebius").strip().lower().replace("-", "_")
    aliases = {
        "azure": "azure_openai",
        "aoai": "azure_openai",
        "claude": "anthropic",
        "google": "gemini",
        "google_gemini": "gemini",
        "openai": "openai_compatible",
        "open_ai": "openai_compatible",
        "vllm": "openai_compatible",
        "ollama": "openai_compatible",
        "openrouter": "openai_compatible",
    }
    name = aliases.get(name, name)
    if name not in PROVIDERS:
        raise ValueError(
            f"Unknown LLM_PROVIDER={raw!r}. Choose one of: {', '.join(PROVIDERS)}"
        )
    return name


def short_model_name(model: str) -> str:
    return model.split("/")[-1]


def price_for(model: str) -> tuple[float, float] | None:
    """Return (input, output) USD per 1M tokens when known."""
    key = short_model_name(model)
    return PRICE_PER_1M.get(key) or PRICE_PER_1M.get(model)


def cached_price_for(model: str) -> float | None:
    key = short_model_name(model)
    return CACHED_IN_PER_1M.get(key) or CACHED_IN_PER_1M.get(model)


def role_label(model: str, role_models: dict[str, str] | None = None) -> str:
    short = short_model_name(model)
    if role_models:
        for role, mid in role_models.items():
            if mid == model or short_model_name(mid) == short:
                return ROLE_LABELS.get(role, short)
    for mid, label in (
        ("NVIDIA-Nemotron-3-Nano-30B-A3B", "Nano"),
        ("nemotron-3-super-120b-a12b", "Super"),
        ("Nemotron-3-Ultra-550b-a55b", "Ultra"),
    ):
        if short == mid:
            return label
    return short


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    models: dict[str, str]                  # role -> model / deployment id
    api_key: str = ""
    base_url: str = ""
    api_version: str = ""                   # Azure
    dedicated_nano_base_url: str = ""       # Nebius dedicated endpoint for Nano only
    timeout: float = 150.0
    structured: bool = False
    effort: dict[str, str] = field(default_factory=dict)  # model id -> effort

    @property
    def nano(self) -> str:
        return self.models["nano"]

    @property
    def super(self) -> str:
        return self.models["super"]

    @property
    def ultra(self) -> str:
        return self.models["ultra"]

    def summary(self) -> str:
        return (
            f"{self.provider} · nano={self.nano} · super={self.super} · ultra={self.ultra}"
        )


def _role_model(src: Mapping[str, str], provider: str, role: str) -> str:
    generic = _get(src, f"LLM_MODEL_{role.upper()}")
    if generic:
        return generic

    if provider == "nebius":
        if role == "nano":
            return _get(src, "NEBIUS_NANO_MODEL", default=DEFAULT_MODELS["nebius"]["nano"])
        if role == "super":
            return _get(src, "NEBIUS_SUPER_MODEL", default=DEFAULT_MODELS["nebius"]["super"])
        return _get(src, "NEBIUS_ULTRA_MODEL", default=DEFAULT_MODELS["nebius"]["ultra"])

    if provider == "azure_openai":
        return _get(
            src,
            f"AZURE_OPENAI_DEPLOYMENT_{role.upper()}",
            f"AZURE_OPENAI_MODEL_{role.upper()}",
            default=DEFAULT_MODELS["azure_openai"][role],
        )

    if provider == "anthropic":
        return _get(
            src,
            f"ANTHROPIC_MODEL_{role.upper()}",
            default=DEFAULT_MODELS["anthropic"][role],
        )

    if provider == "gemini":
        return _get(
            src,
            f"GEMINI_MODEL_{role.upper()}",
            default=DEFAULT_MODELS["gemini"][role],
        )

    return _get(
        src,
        f"OPENAI_COMPAT_MODEL_{role.upper()}",
        f"OPENAI_MODEL_{role.upper()}",
        default=DEFAULT_MODELS["openai_compatible"][role],
    )


def _api_key_for(src: Mapping[str, str], provider: str) -> str:
    if provider == "nebius":
        return _get(src, "NEBIUS_API_KEY")
    if provider == "azure_openai":
        return _get(src, "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_KEY")
    if provider == "anthropic":
        return _get(src, "ANTHROPIC_API_KEY")
    if provider == "gemini":
        return _get(src, "GEMINI_API_KEY", "GOOGLE_API_KEY")
    return _get(src, "OPENAI_COMPAT_API_KEY", "OPENAI_API_KEY")


def _base_url_for(src: Mapping[str, str], provider: str) -> str:
    if provider == "nebius":
        return _get(src, "NEBIUS_BASE_URL", default=NEBIUS_BASE_URL)
    if provider == "azure_openai":
        return _get(src, "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_BASE_URL")
    if provider == "gemini":
        return _get(src, "GEMINI_BASE_URL", default=GEMINI_OPENAI_BASE_URL)
    if provider == "openai_compatible":
        return _get(src, "OPENAI_COMPAT_BASE_URL", "OPENAI_BASE_URL")
    return ""


def load_config(environ: Mapping[str, str] | None = None) -> ProviderConfig:
    """Read provider settings from a mapping (defaults to os.environ)."""
    src: Mapping[str, str] = environ if environ is not None else os.environ

    provider = normalize_provider(_get(src, "LLM_PROVIDER", default="nebius"))
    models = {role: _role_model(src, provider, role) for role in ROLES}

    timeout = float(_get(src, "LLM_TIMEOUT", "NEBIUS_TIMEOUT", default="150"))
    structured = _get(src, "LLM_STRUCTURED", "NEBIUS_STRUCTURED", default="0") == "1"

    effort: dict[str, str] = {}
    if provider == "nebius":
        effort = {
            models["nano"]: _get(src, "NEBIUS_EFFORT_NANO", "LLM_EFFORT_NANO", default="low"),
            models["super"]: _get(src, "NEBIUS_EFFORT_SUPER", "LLM_EFFORT_SUPER", default="medium"),
            models["ultra"]: _get(src, "NEBIUS_EFFORT_ULTRA", "LLM_EFFORT_ULTRA", default="high"),
        }
    else:
        for role in ROLES:
            val = _get(src, f"LLM_EFFORT_{role.upper()}")
            if val:
                effort[models[role]] = val

    return ProviderConfig(
        provider=provider,
        models=models,
        api_key=_api_key_for(src, provider),
        base_url=_base_url_for(src, provider),
        api_version=_get(src, "AZURE_OPENAI_API_VERSION", default="2024-10-21"),
        dedicated_nano_base_url=(
            _get(src, "NEBIUS_DEDICATED_BASE_URL") if provider == "nebius" else ""
        ),
        timeout=timeout,
        structured=structured,
        effort={k: v for k, v in effort.items() if v},
    )


def require_api_key(cfg: ProviderConfig) -> None:
    if cfg.api_key:
        return
    hints = {
        "nebius": "NEBIUS_API_KEY",
        "azure_openai": "AZURE_OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "openai_compatible": "OPENAI_COMPAT_API_KEY or OPENAI_API_KEY",
    }
    raise RuntimeError(
        f"Missing API key for LLM_PROVIDER={cfg.provider}. Set {hints[cfg.provider]}."
    )
