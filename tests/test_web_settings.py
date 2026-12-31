import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import SecretStr
from textual.widgets import Input

from sadhan.__main__ import run_prompt
from sadhan.agent import Agent
from sadhan.config import Config
from sadhan.credentials import Credential, ProviderKeys
from sadhan.event import EventBus
from sadhan.key_picker import KeyPicker
from sadhan.models import models_command
from sadhan.plugins import PluginHost
from sadhan.provider import LiteLLMProvider
from sadhan.tools import web
from sadhan.tui import TerminalUI


def make_agent(tmp_path, enabled=True):
    config = Config(working_dir=tmp_path, web_enabled=enabled)
    host = PluginHost(config=config, bus=EventBus())
    if enabled:
        web.register(host)
    provider = LiteLLMProvider("test/model")
    provider.api_key = SecretStr("dummy-chat")
    return Agent(provider=provider, config=config, tools=host.tools, hooks=[], bus=host.bus)


@pytest.mark.parametrize("keys", [("ctrl+t",), (*"TinyFish", "enter"), (*"tiny", "enter")])
def test_silent_start_and_tinyfish_picker(tmp_path, monkeypatch, caplog, keys):
    monkeypatch.delenv(web.API_KEY_ENV, raising=False)
    monkeypatch.setattr(ProviderKeys, "saved_names", lambda self: [])
    factory = Mock(return_value=AsyncMock())
    monkeypatch.setattr(web, "AsyncTinyFish", factory)
    agent = make_agent(tmp_path)
    assert not agent.tools.names() and not caplog.records
    factory.assert_not_called()
    app = TerminalUI(tmp_path, agent.provider.model)
    agent.bus.subscribe(app.handle)
    agent.provider.catalog = ({"test/model": ["default"]}, "offline")
    app.run_async = AsyncMock()

    async def check():
        await app.interact(agent, run_prompt)
        async with app.run_test(size=(90, 32)) as pilot:
            await models_command(agent, "")
            await pilot.press(*keys)
            await pilot.pause()
            assert isinstance(app.screen, KeyPicker)
            assert app.screen.provider == "tinyfish"
            await pilot.press("enter")
            app.screen.query_one("#key-name", Input).value = "Work"
            secret = app.screen.query_one("#api-key", Input)
            assert secret.password
            secret.focus()
            secret.value = "dummy-web"
            await pilot.press("enter")
            await pilot.pause()
            factory.assert_called_once_with(api_key="dummy-web", timeout=web.TIMEOUT)
            assert agent.tools.names() == ["web_search", "web_fetch"]
            assert agent.provider.api_key.get_secret_value() == "dummy-chat"
            assert agent.provider.model == "test/model" and not agent.state.messages
            assert ProviderKeys("tinyfish", None, app.session_keys).session["Work"] == SecretStr("dummy-web")
        await agent.tools.close()
        factory.return_value.close.assert_awaited_once()

    asyncio.run(check())


def test_environment_cancel_replace_disable(tmp_path, monkeypatch):
    monkeypatch.setenv(web.API_KEY_ENV, "dummy-env")
    old, new = AsyncMock(), AsyncMock()
    factory = Mock(side_effect=[old, new])
    monkeypatch.setattr(web, "AsyncTinyFish", factory)
    agent = make_agent(tmp_path)
    factory.assert_called_once_with(api_key="dummy-env", timeout=web.TIMEOUT)
    agent.provider.choose_key = AsyncMock(side_effect=[None, Credential(SecretStr("dummy-new")), Credential()])

    async def check():
        await models_command(agent, "tinyfish")
        assert agent.tools.get("web_search").client is old
        old.close.assert_not_awaited()
        await models_command(agent, "tinyfish")
        old.close.assert_awaited_once()
        assert agent.tools.get("web_search").client is agent.tools.get("web_fetch").client is new
        await models_command(agent, "tinyfish")
        new.close.assert_awaited_once()
        assert not agent.tools.schemas() and agent.provider.catalog is None

    asyncio.run(check())


def test_no_web_blocks_configuration(tmp_path):
    agent = make_agent(tmp_path, enabled=False)
    agent.provider.choose_key = AsyncMock()
    with pytest.raises(ValueError, match="--no-web"):
        asyncio.run(models_command(agent, "tinyfish"))
    agent.provider.choose_key.assert_not_awaited()


def test_remembered_environment_key_is_scoped_rotates_and_can_be_cleared(tmp_path, monkeypatch):
    from sadhan.preferences import Preferences

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("OR_API_KEY", "first-value")
    monkeypatch.setenv("OPENROUTER_API_KEY", "other-account")
    base = "https://example.test/private"
    keys = ProviderKeys("openrouter", base, {})
    keys.select("Environment", "OR_API_KEY")
    keys.add("Temp", "one-use", False)
    Preferences.save_selection("openrouter/example", "low")
    Preferences.save(Config(max_cost=1))
    raw = Preferences.path().read_text()
    assert not any(value in raw for value in ("first-value", "other-account", "one-use", "OR_API_KEY", base))
    monkeypatch.setenv("OR_API_KEY", "rotated-value")
    prefs = Preferences.load()
    assert ProviderKeys("openrouter", base, {}).restore(prefs) == SecretStr("rotated-value")
    assert ProviderKeys("openrouter", "https://different.test", {}).restore(prefs) is None
    assert ProviderKeys("openai", base, {}).restore(prefs) is None
    monkeypatch.delenv("OR_API_KEY")
    with pytest.raises(ValueError, match="unavailable"):
        keys.restore(prefs)
    keys.select("default", "")
    assert keys.restore(Preferences.load()) is None


def test_restore_keyring_and_stop_before_completion_if_key_disappears(tmp_path, monkeypatch):
    from sadhan import __main__ as cli
    from sadhan.preferences import Preferences

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cli, "Compactor", lambda *_: None)
    vault = {}
    monkeypatch.setattr(ProviderKeys, "save", lambda self, name, key: vault.update({name: key}))
    monkeypatch.setattr(ProviderKeys, "saved_names", lambda self: list(vault))
    monkeypatch.setattr(ProviderKeys, "load", lambda self, name: vault[name])
    keys = ProviderKeys("openrouter", None, {})
    keys.add("Personal", "mock-personal", True)
    keys.add("Work", "mock-work", True)
    keys.select("Saved", "Personal")
    Preferences.save_selection("openrouter/demo", "high")
    raw = Preferences.path().read_text()
    assert "Personal" not in raw and "mock-personal" not in raw and "mock-work" not in raw
    completion = AsyncMock()
    monkeypatch.setattr("sadhan.provider.acompletion", completion)

    async def inspect(agent, prompt):
        assert agent.provider.api_key == SecretStr("mock-personal")
        return 0

    with monkeypatch.context() as first:
        first.setattr(cli, "run_prompt", inspect)
        assert asyncio.run(cli.amain(None, None, tmp_path, None, prompt="test", web=False)) == 0
    del vault["Personal"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "different-account")
    assert asyncio.run(cli.amain(None, None, tmp_path, None, prompt="test", web=False)) == 1
    completion.assert_not_awaited()


def test_saved_tinyfish_key_only_restored_with_web_enabled(tmp_path, monkeypatch):
    from sadhan import __main__ as cli

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cli, "Compactor", lambda *_: None)
    monkeypatch.setattr(ProviderKeys, "saved_names", lambda self: ["Search"])
    monkeypatch.setattr(ProviderKeys, "load", lambda self, name: SecretStr("mock-search"))
    ProviderKeys("tinyfish", None, {}).select("Saved", "Search")
    factory = Mock(return_value=AsyncMock())
    monkeypatch.setattr(web, "AsyncTinyFish", factory)
    monkeypatch.setattr(cli, "run_prompt", AsyncMock(return_value=0))
    for enabled in (False, True):
        asyncio.run(cli.amain("openrouter/demo", None, tmp_path, None, prompt="check", web=enabled))
        assert factory.call_count == int(enabled)
    factory.assert_called_once_with(api_key="mock-search", timeout=web.TIMEOUT)


def test_openai_key_follows_effective_endpoint(tmp_path, monkeypatch):
    from sadhan.preferences import Preferences

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "mock-key")
    monkeypatch.setenv("OPENAI_API_BASE", "https://first.test")
    ProviderKeys("openai", None, {}).select("Environment", "OPENAI_API_KEY")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://second.test")
    assert ProviderKeys("openai", None, {}).restore(Preferences.load()) is None
    assert ProviderKeys("openai", "https://first.test", {}).restore(Preferences.load()) == SecretStr("mock-key")
