import asyncio
from types import SimpleNamespace

from sadhan import models
from sadhan.config import Config
from sadhan.event import EventBus, ModelsListed
from sadhan.model_picker import ModelPicker
from sadhan.provider import LiteLLMProvider
from sadhan.tui import TerminalUI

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


def test_picker_prioritizes_popular_and_exact_routes(tmp_path):
    from textual.widgets import Input

    active = "openrouter/test/active"
    names = [active, "openrouter/test/aaa", GLM, GLM + "x", models.POPULAR_ROUTES[0]]
    app = TerminalUI(tmp_path, active)
    app.history = []
    event = ModelsListed(models={name: ["default"] for name in names}, active=active, effort="default", source="test")

    async def check():
        async with app.run_test() as pilot:
            app.handle(event)
            await pilot.pause()
            picker = app.screen
            assert isinstance(picker, ModelPicker)
            assert picker.names[:3] == [active, models.POPULAR_ROUTES[0], GLM]
            picker.query_one(Input).value = "z-ai/glm-5.3-flash"
            await pilot.pause()
            assert picker.selected() == GLM

    asyncio.run(check())
