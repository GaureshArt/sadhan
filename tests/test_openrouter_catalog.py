import asyncio
from types import SimpleNamespace

from sadhan import models
from sadhan.config import Config
from sadhan.event import EventBus
from sadhan.provider import LiteLLMProvider

GLM = "openrouter/z-ai/glm-5.3-flash"


def test_router_routes_require_chat_and_tools():
    rows = [
        None,
        {"id": "text-only", "supported_parameters": []},
        {"id": "batch", "supported_parameters": ["tools"], "endpoints": ["/api/v1/batches"]},
        {"id": "bad", "supported_parameters": "tools"},
        {"id": "z-ai/glm-5.3-flash", "supported_parameters": ["tools", "reasoning_effort"],
         "reasoning": {"supported_efforts": ["max", "high", "low"]}},
    ]
    assert models.router_catalog(rows) == {GLM: ["default", "low", "high", "max"]}


def test_select_live_glm_from_another_provider(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_BASE", raising=False)
    monkeypatch.setattr(models, "openrouter_rows", lambda: [{"id": "z-ai/glm-5.3-flash", "supported_parameters": ["tools"]}])
    provider = LiteLLMProvider("gpt-4o")
    agent = SimpleNamespace(provider=provider, config=Config(model=provider.model, context_window=12345), bus=EventBus())
    asyncio.run(models.models_command(agent, GLM))
    assert provider.model == GLM
    assert agent.config.model == GLM
    assert "gpt-4o" in provider.catalog[0]
    assert "OpenRouter (1 tool models)" in provider.catalog[1]


def test_offline_shortlist_and_custom_endpoint(monkeypatch):
    def offline():
        raise TimeoutError

    monkeypatch.delenv("OPENROUTER_API_BASE", raising=False)
    monkeypatch.setattr(models, "openrouter_rows", offline)
    catalog, source = models.available_models("gpt-4o", None)
    assert GLM in catalog and "offline" in source
    monkeypatch.setattr(models, "openrouter_rows", lambda: (_ for _ in ()).throw(AssertionError("unexpected network access")))
    assert models.available_models("openrouter/custom", "https://custom.example")[1] == "LiteLLM catalog"
