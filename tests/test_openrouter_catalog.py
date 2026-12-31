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


def test_last_selection_survives_restart_and_temporary_overrides(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from sadhan import __main__ as cli
    from sadhan.preferences import Preferences

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cli, "Compactor", lambda *_: None)
    monkeypatch.setattr(models, "Compactor", lambda *_: None)
    Preferences.save(Config(model=GLM, max_output_tokens=8192, max_cost=0.1))
    provider = LiteLLMProvider("openrouter/other")
    provider.preferences = Preferences.load()
    provider.catalog = ({GLM: ["default", "high"], "openrouter/other": ["default"]}, "offline")
    agent = SimpleNamespace(provider=provider, config=Config(model=provider.model), bus=EventBus())
    assert asyncio.run(cli.run_prompt(agent, f"/models {GLM} high")) == 0
    provider.choose_key = AsyncMock(return_value=None)
    assert asyncio.run(cli.run_prompt(agent, "/models openrouter/other")) == 0
    assert asyncio.run(cli.run_prompt(agent, f"/models {GLM} invalid")) == 1
    assert Preferences.load().limits.max_cost == 0.1
    Preferences.save(agent.config)

    launches = []

    async def inspect(agent, prompt):
        launches.append((agent.provider.model, agent.provider.effort, agent.provider.max_output_tokens))
        return 0

    monkeypatch.setattr(cli, "run_prompt", inspect)
    for flags in ([], ["--effort", "default"], ["--model", "openrouter/other"], []):
        monkeypatch.setattr("sys.argv", ["sadhan", "--cwd", str(tmp_path), "--no-web", *flags, "inspect"])
        assert cli.main() == 0
    assert launches == [
        (GLM, "high", 8192),
        (GLM, "default", 8192),
        ("openrouter/other", "default", None),
        (GLM, "high", 8192),
    ]
