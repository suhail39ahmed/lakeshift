"""Offline tests for LLM provider selection and config parsing (no network, no keys)."""
from __future__ import annotations

import unittest

from lakeshift.llm_config import (
    DEFAULT_MODELS,
    NEBIUS_BASE_URL,
    GEMINI_OPENAI_BASE_URL,
    load_config,
    normalize_provider,
    price_for,
    require_api_key,
    role_label,
    short_model_name,
)
from lakeshift import llm


class NormalizeProviderTests(unittest.TestCase):
    def test_default_and_aliases(self):
        self.assertEqual(normalize_provider(None), "nebius")
        self.assertEqual(normalize_provider("Nebius"), "nebius")
        self.assertEqual(normalize_provider("azure"), "azure_openai")
        self.assertEqual(normalize_provider("claude"), "anthropic")
        self.assertEqual(normalize_provider("google"), "gemini")
        self.assertEqual(normalize_provider("openrouter"), "openai_compatible")

    def test_unknown_raises(self):
        with self.assertRaises(ValueError):
            normalize_provider("not-a-provider")


class LoadConfigTests(unittest.TestCase):
    def test_nebius_defaults(self):
        cfg = load_config({"LLM_PROVIDER": "nebius", "NEBIUS_API_KEY": "x"})
        self.assertEqual(cfg.provider, "nebius")
        self.assertEqual(cfg.models, DEFAULT_MODELS["nebius"])
        self.assertEqual(cfg.base_url, NEBIUS_BASE_URL)
        self.assertEqual(cfg.effort[cfg.nano], "low")
        self.assertEqual(cfg.effort[cfg.super], "medium")
        self.assertEqual(cfg.effort[cfg.ultra], "high")
        self.assertFalse(cfg.structured)

    def test_nebius_legacy_env_still_works(self):
        cfg = load_config({
            "NEBIUS_API_KEY": "x",
            "NEBIUS_NANO_MODEL": "dedicated/my-nano",
            "NEBIUS_DEDICATED_BASE_URL": "https://api.tokenfactory.nebius.com/v1/",
            "NEBIUS_STRUCTURED": "1",
            "NEBIUS_TIMEOUT": "90",
            "NEBIUS_EFFORT_NANO": "minimal",
        })
        self.assertEqual(cfg.provider, "nebius")
        self.assertEqual(cfg.nano, "dedicated/my-nano")
        self.assertEqual(cfg.dedicated_nano_base_url, "https://api.tokenfactory.nebius.com/v1/")
        self.assertTrue(cfg.structured)
        self.assertEqual(cfg.timeout, 90.0)
        self.assertEqual(cfg.effort[cfg.nano], "minimal")

    def test_generic_model_overrides(self):
        cfg = load_config({
            "LLM_PROVIDER": "openai_compatible",
            "OPENAI_COMPAT_BASE_URL": "http://127.0.0.1:11434/v1",
            "OPENAI_COMPAT_API_KEY": "ollama",
            "LLM_MODEL_NANO": "llama3.2",
            "LLM_MODEL_SUPER": "llama3.1:70b",
            "LLM_MODEL_ULTRA": "llama3.1:70b",
        })
        self.assertEqual(cfg.provider, "openai_compatible")
        self.assertEqual(cfg.nano, "llama3.2")
        self.assertEqual(cfg.super, "llama3.1:70b")
        self.assertEqual(cfg.base_url, "http://127.0.0.1:11434/v1")

    def test_azure_deployments(self):
        cfg = load_config({
            "LLM_PROVIDER": "azure_openai",
            "AZURE_OPENAI_ENDPOINT": "https://example.openai.azure.com/",
            "AZURE_OPENAI_API_KEY": "secret",
            "AZURE_OPENAI_API_VERSION": "2024-10-21",
            "AZURE_OPENAI_DEPLOYMENT_NANO": "dep-nano",
            "AZURE_OPENAI_DEPLOYMENT_SUPER": "dep-super",
            "AZURE_OPENAI_DEPLOYMENT_ULTRA": "dep-ultra",
        })
        self.assertEqual(cfg.provider, "azure_openai")
        self.assertEqual(cfg.nano, "dep-nano")
        self.assertEqual(cfg.super, "dep-super")
        self.assertEqual(cfg.ultra, "dep-ultra")
        self.assertEqual(cfg.api_version, "2024-10-21")

    def test_anthropic_and_gemini_defaults(self):
        anth = load_config({"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "a"})
        self.assertEqual(anth.models, DEFAULT_MODELS["anthropic"])
        gem = load_config({"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "g"})
        self.assertEqual(gem.models, DEFAULT_MODELS["gemini"])
        self.assertEqual(gem.base_url, GEMINI_OPENAI_BASE_URL)

    def test_missing_key_message(self):
        cfg = load_config({"LLM_PROVIDER": "anthropic"})
        with self.assertRaises(RuntimeError) as ctx:
            require_api_key(cfg)
        self.assertIn("ANTHROPIC_API_KEY", str(ctx.exception))


class PricingAndLabelsTests(unittest.TestCase):
    def test_known_nebius_prices_only(self):
        self.assertEqual(price_for("nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B"), (0.06, 0.24))
        self.assertIsNone(price_for("claude-sonnet-4-5"))
        self.assertIsNone(price_for("gpt-4o"))

    def test_role_label(self):
        models = DEFAULT_MODELS["nebius"]
        self.assertEqual(role_label(models["nano"], models), "Nano")
        self.assertEqual(role_label("claude-haiku-4-5", {"nano": "claude-haiku-4-5"}), "Nano")
        self.assertEqual(short_model_name("nvidia/foo/bar"), "bar")


class LlmModuleReloadTests(unittest.TestCase):
    def test_reload_updates_role_constants(self):
        cfg = llm.reload_config({
            "LLM_PROVIDER": "openai_compatible",
            "OPENAI_COMPAT_BASE_URL": "http://localhost:8080/v1",
            "OPENAI_API_KEY": "sk-test",
            "LLM_MODEL_NANO": "small-model",
            "LLM_MODEL_SUPER": "mid-model",
            "LLM_MODEL_ULTRA": "big-model",
        })
        self.assertEqual(cfg.provider, "openai_compatible")
        self.assertEqual(llm.NANO, "small-model")
        self.assertEqual(llm.SUPER, "mid-model")
        self.assertEqual(llm.ULTRA, "big-model")
        self.assertIn("openai_compatible", llm.active_provider_label())
        # Restore Nebius defaults so other imports stay predictable in this process.
        llm.reload_config({"LLM_PROVIDER": "nebius", "NEBIUS_API_KEY": "test"})


if __name__ == "__main__":
    unittest.main()
