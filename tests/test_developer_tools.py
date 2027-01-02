import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from sadhan.agent import Agent
from sadhan.config import Config
from sadhan.event import EventBus
from sadhan.git_ui import commit_preview, git, git_report
from sadhan.mentions import matching_paths
from sadhan.messages import Message, TextBlock, ToolUseBlock
from sadhan.plugins import PluginHost
from sadhan.provider import ChatResult, LiteLLMProvider
from sadhan.tools.bash import BashTool, ManagedParams
from sadhan.tools.diagnose import DiagnosticParams, Diagnostics
from sadhan.tools.files import ReadParams, WriteParams, register
from sadhan.tools.search import GlobParams, GrepParams


@pytest.fixture
def host(tmp_path):
    h = PluginHost(Config(working_dir=tmp_path), EventBus())
    register(h)
    BashTool.register(h)
    return h


def test_search_and_read(host, tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.py").write_text("start\nHELLO\nend")
    (tmp_path / "external").symlink_to(tmp_path / "src")
    (tmp_path / "link.py").symlink_to(tmp_path / "src/a.py")
    (tmp_path / "binary").write_bytes(b"a\0HELLO")
    assert host.tools.get("glob").search(GlobParams(pattern="src/**/*.py")) == "src/a.py"
    assert host.tools.get("grep").search(GrepParams(query="hello", ignore_case=True)) == "src/a.py:2: HELLO"
    reader = host.tools.get("read_file")
    result = reader._run_sync(ReadParams(path="src/a.py", start_line=2, end_line=2, line_numbers=True))
    assert result == "next_line=end\n2: HELLO\n"
    with pytest.raises(ValueError):
        reader._run_sync(ReadParams(path="src/a.py", start_line=2, end_line=1))
    with pytest.raises(ValueError):
        host.tools.get("glob").search(GlobParams(path="../", pattern="*"))


@pytest.mark.parametrize("pattern", ["private/", "*.pem", "**/*.pem", "private/**/*.pem"])
def test_ignore_everywhere(host, tmp_path, pattern):
    (tmp_path / ".sadhanignore").write_text(pattern)
    (tmp_path / "private").mkdir()
    path = "private/a.pem"
    (tmp_path / path).write_text("hidden")
    assert not matching_paths(tmp_path, "private/a")
    assert host.tools.get("glob").search(GlobParams(pattern="*.pem")) == "No matches."
    assert host.tools.get("grep").search(GrepParams(query="hidden")) == "No matches."
    with pytest.raises(ValueError):
        host.tools.get("read_file")._run_sync(ReadParams(path=path))
    with pytest.raises(ValueError):
        host.tools.get("write_file")._run_sync(WriteParams(path="private/new.pem", content="hi"))


def test_ignore_unreadable(host, tmp_path):
    (tmp_path / ".sadhanignore").symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError):
        host.tools.get("glob").search(GlobParams(pattern="*"))


def test_diagnostics(tmp_path):
    (tmp_path / "check.py").write_text("raise RuntimeError()")
    (tmp_path / "bad.py").write_text("if :")
    (tmp_path / "bad.json").write_text("{")
    (tmp_path / "private.py").write_text("hidden")
    (tmp_path / ".sadhanignore").write_text("private.py")
    result = asyncio.run(Diagnostics(tmp_path).run(DiagnosticParams(paths=["check.py", "bad.py", "bad.json", "private.py"])))
    assert "Syntax OK" in result and "SyntaxError" in result and "JSONDecodeError" in result
    assert "excluded" in result and "hidden" not in result


def test_git_local_only(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))

    async def check():
        await git(tmp_path, "init", "-q")
        await git(tmp_path, "config", "user.email", "test@example.invalid")
        await git(tmp_path, "config", "user.name", "Tests")
        assert "Staged" in await git_report(tmp_path)
        with pytest.raises(ValueError, match="Nothing staged"):
            await commit_preview(tmp_path, "")
        (tmp_path / "one").write_text("1")
        await git(tmp_path, "add", "one")
        before = await commit_preview(tmp_path, "")
        assert before[0] == "Update one" and "+1" in before[-1]
        (tmp_path / "two").write_text("2")
        await git(tmp_path, "add", "two")
        assert await commit_preview(tmp_path, before[0]) != before
        (tmp_path / "three").write_text("3")
        await git(tmp_path, "commit", "-m", "test")
        assert "?? three" in await git_report(tmp_path)

    asyncio.run(check())


@pytest.mark.parametrize("finish", ["done", "error", "cancel"])
def test_background_cleanup(host, finish):
    async def check():
        provider = LiteLLMProvider("test")
        bash = host.tools.get("bash")
        agent = Agent(provider=provider, config=host.config, tools=host.tools, hooks=[])
        proc = None

        async def chat(**kwargs):
            nonlocal proc
            if agent.state.step == 1:
                block = ToolUseBlock(id="1", name="bash", input={"command": "echo ready; sleep 30", "background": True})
            else:
                proc = bash.jobs.jobs[1].process
                assert "ok" in await bash.run(ManagedParams(command="echo ok"))
                assert "running" in await bash.run(ManagedParams(job=1))
                if finish == "cancel":
                    raise asyncio.CancelledError
                if finish == "error":
                    raise RuntimeError("offline")
                block = TextBlock(text="done")
            return ChatResult(message=Message(role="assistant", content=[block]))

        provider.chat = AsyncMock(side_effect=chat)
        try:
            async with asyncio.timeout(4):
                if finish == "cancel":
                    with pytest.raises(asyncio.CancelledError):
                        await agent.run("start")
                else:
                    await agent.run("start")
                assert proc.returncode is not None and not bash.jobs.jobs
        finally:
            await host.tools.close()

    asyncio.run(check())


def test_agent_searches_avoid_bash(host):
    provider = LiteLLMProvider("test")
    agent = Agent(provider=provider, config=host.config, tools=host.tools, hooks=[])
    commands = ["grep literal src", "rg pattern", "git grep line", "ls *.py", "find . -name '*.py'"]
    calls = [ToolUseBlock(id=str(i), name="bash", input={"command": command}) for i, command in enumerate(commands)]
    provider.chat = AsyncMock(side_effect=[
        ChatResult(message=Message(role="assistant", content=calls)),
        ChatResult(message=Message(role="assistant", content=[TextBlock(text="done")])),
    ])
    bash = host.tools.get("bash")
    bash.run = AsyncMock()
    asyncio.run(agent.run("search"))
    bash.run.assert_not_awaited()
    assert all("native grep" in result.content for result in agent.state.messages[-2].content)
    agent.planning = True
    assert {item["function"]["name"] for item in agent.schemas()} == {"read_file", "grep", "glob"}


def test_dev_job_and_foreground_shell(host, tmp_path, monkeypatch):
    import os

    npm = tmp_path / "npm"
    npm.write_text("#!/bin/sh\necho ready\nexec sleep 30\n")
    npm.chmod(0o700)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")

    async def check():
        bash = host.tools.get("bash")
        try:
            async with asyncio.timeout(5):
                assert "Started job" in await bash.run(ManagedParams(command="npm run dev"))
                assert "Started job" in await bash.run(ManagedParams(command="sleep 30", background=True))
                assert "free" in await bash.run(ManagedParams(command="echo free"))
                while "ready" not in await bash.run(ManagedParams(job=1)):
                    await asyncio.sleep(0.01)
                assert "exit" in await bash.run(ManagedParams(job=1, stop=True))
                assert "running" in await bash.run(ManagedParams(job=2))
        finally:
            await host.tools.close()
        assert not bash.jobs.jobs

    asyncio.run(check())


def test_commit_confirmation_and_changed_index(tmp_path, host, monkeypatch):
    from sadhan.tui import TerminalUI

    monkeypatch.setenv("HOME", str(tmp_path))

    async def check():
        await git(tmp_path, "init", "-q")
        await git(tmp_path, "config", "user.email", "test@example.invalid")
        await git(tmp_path, "config", "user.name", "Test")
        target = tmp_path / "work"
        target.write_text("first")
        await git(tmp_path, "add", "work")
        app = TerminalUI(tmp_path, "test")
        app.agent = Agent(provider=LiteLLMProvider("test"), config=host.config, tools=host.tools, hooks=[])
        app.push_screen_wait = AsyncMock(return_value=False)
        app.notice = Mock()
        await app.local_command("/commit message")
        assert not await git(tmp_path, "rev-parse", "--revs-only", "HEAD")

        async def confirm(_):
            target.write_text("second")
            await git(tmp_path, "add", "work")
            return True

        app.push_screen_wait = confirm
        with pytest.raises(ValueError, match="changed"):
            await app.local_command("/commit message")
        app.push_screen_wait = AsyncMock(return_value=True)
        await app.local_command("/commit message")
        assert await git(tmp_path, "log", "-1", "--format=%s") == "message"

    asyncio.run(check())
