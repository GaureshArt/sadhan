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
