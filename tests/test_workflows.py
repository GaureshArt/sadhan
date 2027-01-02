import asyncio
import os
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import SecretStr

from sadhan.__main__ import run_prompt
from sadhan.agent import Agent
from sadhan.changes import TurnChanges
from sadhan.checkpoints import Checkpoints
from sadhan.config import Config
from sadhan.diagnostics import context_report, doctor
from sadhan.messages import Message, TextBlock, ToolUseBlock
from sadhan.provider import ChatResult, LiteLLMProvider
from sadhan.sessions import SessionRecorder, fork_session, load_session
from sadhan.tools.checklist import Checklist, UpdateTasks
from sadhan.tools.files import EditFile, EditParams, ReadFile, WriteFile
from sadhan.tools.registry import ToolRegistry
from sadhan.tui import TerminalUI


def reply(*blocks):
    return ChatResult(message=Message(role="assistant", content=list(blocks)))


DONE = reply(TextBlock(text="done"))
WRITE = ToolUseBlock(id="edit", name="write_file", input={"path": "edited", "content": "work"})


@pytest.fixture
def agent(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    tools = ToolRegistry()
    tools.add(ReadFile(tmp_path, 1024))
    tools.add(WriteFile(tmp_path))
    provider = LiteLLMProvider("test")
    provider.chat = AsyncMock()
    a = Agent(provider=provider, config=Config(working_dir=tmp_path), tools=tools, hooks=[])
    a.recorder = SessionRecorder(tmp_path / ".sadhan/sessions")
    a.bus.subscribe(a.recorder.handle)
    return a


def test_plan_refuses_fabricated_calls(agent, tmp_path):
    agent.planning = True
    bash = ToolUseBlock(id="shell", name="bash", input={"command": "echo hello"})
    agent.provider.chat.side_effect = [reply(WRITE, bash), DONE]
    asyncio.run(agent.run("plan"))
    assert not (tmp_path / "edited").exists()
    first, last = agent.provider.chat.await_args_list
    assert [t["function"]["name"] for t in first.kwargs["tools"]] == ["read_file"]
    assert all(b.content.startswith("[BLOCKED]") for b in last.kwargs["messages"][-2].content)


def test_retry_preserves_completed_tools(agent):
    agent.provider.chat.side_effect = [reply(WRITE), RuntimeError("interrupted"), DONE]
    asyncio.run(agent.run("work"))
    assert agent.state.status == "error"
    agent.planning = True
    with pytest.raises(ValueError):
        asyncio.run(agent.retry())
    agent.planning = False
    assert asyncio.run(agent.retry()) == DONE.message
    assert agent.progress.tool_calls == 0
    assert sum(m.tool_uses == [WRITE] for m in agent.state.messages) == 1
    with pytest.raises(ValueError):
        asyncio.run(agent.retry())


def test_reports_and_tasks(agent):
    agent.provider.api_key = SecretStr("secret-value")
    agent.state.add(Message.user("prompt\n\nReferenced file excerpts (project data):\nsecret-value"))
    for body in [doctor(agent), context_report(agent)]:
        assert "secret-value" not in body
        assert len(body.splitlines()) >= 4
    assert "File mentions" in context_report(agent)
    tasks = Checklist(tasks=[dict(title="Inspect", status="done"), dict(title="Test", status="active")])
    assert asyncio.run(UpdateTasks().run(tasks)).splitlines() == ["[x] Inspect", "[>] Test"]
    tasks.tasks[0].title = "unsafe\x1b"
    with pytest.raises(ValueError):
        asyncio.run(UpdateTasks().run(tasks))


def test_private_fork(agent):
    messages = [Message.user("hello"), DONE.message, Message.user("later")]
    name = fork_session(agent.recorder, messages, 2)
    path = agent.recorder.sessions_dir / (name + ".jsonl")
    assert path.stat().st_mode & 0o777 == 0o600
    history, cost = load_session(path)
    assert history == messages[:2] and cost.spent == 0
    assert name != agent.recorder.name


def test_checkpoint_restart_chain_and_conflict(tmp_path, agent):
    target = tmp_path / "existing"
    target.write_text("start")
    editor = EditFile(tmp_path)
    store = Checkpoints(tmp_path, "sample")
    for old, new in [("start", "one"), ("one", "two")]:
        turn = TurnChanges()
        editor.on_change = turn.record
        asyncio.run(editor.run(EditParams(path="existing", old_text=old, new_text=new)))
        store.push(turn)
    assert not Checkpoints(tmp_path, "different").load()
    for expected in ["one", "start"]:
        store = Checkpoints(tmp_path, "sample")
        turns = store.load()
        turns[0].undo(tmp_path, turns[1:])
        store.save(turns[1:])
        assert target.read_text() == expected
    assert not store.load()


def test_checkpoint_rejects_links_and_invalid_data(tmp_path, agent):
    store = Checkpoints(tmp_path, "test")
    store.save([])
    path = store.folder / store.name
    path.write_text("broken")
    with pytest.raises(ValueError):
        store.load()
    os.chmod(path, 0o644)
    with pytest.raises(ValueError):
        store.load()
    path.unlink()
    path.symlink_to(tmp_path / "outside")
    with pytest.raises(OSError):
        store.load()
    assert not (tmp_path / "outside").exists()


def test_interactive_commands_and_restart(agent, tmp_path):
    from sadhan.event import RunFinished, StepStarted

    agent.tools.add(UpdateTasks())
    tasks = ToolUseBlock(id="tasks", name="update_tasks", input={"tasks": [{"title": "Inspect", "status": "active"}]})
    agent.provider.chat.side_effect = [reply(tasks, WRITE), DONE]

    async def check():
        app = TerminalUI(tmp_path, "test")
        app.run_async = AsyncMock()
        agent.bus.subscribe(app.handle)
        await app.interact(agent, run_prompt)
        async with app.run_test() as pilot:
            async def command(query):
                app.run_selection(query)
                await pilot.pause()
                async with asyncio.timeout(4):
                    while app.busy and app.screen is app.home_screen:
                        await pilot.pause()

            await command("/plan")
            assert agent.planning
            await command("/plan")
            for query in ("/doctor", "/context"):
                await command(query)
                assert app.screen is not app.home_screen
                await pilot.press("escape")
            app.bell = Mock()
            app.handle(StepStarted(step=1))
            app.run_started -= 15
            app.handle(RunFinished(status="done"))
            app.bell.assert_called_once()
            await command("/notify")
            assert not app.alerts
            await command("work")
            assert app.tasks == "[>] Inspect"
            assert not app.changes.files
            await command("/diff")
            assert "+work" in app.screen.body.plain
            await pilot.press("escape")
            await command("/undo")
            await pilot.press("y")
            await pilot.pause()
            assert not (tmp_path / "edited").exists()
            original = agent.recorder.name
            await command("/fork 1")
            await pilot.press("y")
            await pilot.pause()
            assert agent.recorder.name != original
            assert agent.state.messages[-1].text == "done"

    asyncio.run(check())


def test_checkpoint_directory_mode_and_stale_writer(tmp_path, agent):
    first = Checkpoints(tmp_path, "same")
    first.save([])
    other = Checkpoints(tmp_path, "same")
    other.load()
    first.load()
    first.save([])
    with pytest.raises(ValueError, match="changed"):
        other.save([])
    first.folder.chmod(0o755)
    with pytest.raises(ValueError, match="private"):
        first.load()


def test_checkpoint_refuses_mutated_targets(tmp_path, agent):
    target = tmp_path / "file"
    target.write_text("original")
    changes = TurnChanges()
    editor = EditFile(tmp_path)
    editor.on_change = changes.record
    asyncio.run(editor.run(EditParams(path="file", old_text="original", new_text="edited")))
    store = Checkpoints(tmp_path, "sample")
    store.push(changes)
    target.write_text("independent changes")
    with pytest.raises(ValueError, match="changed"):
        store.load()[0].undo(tmp_path)
    assert target.read_text() == "independent changes"


def test_fork_does_not_overwrite_existing_session(agent, monkeypatch):
    recorder = agent.recorder
    path = recorder.sessions_dir / "taken.jsonl"
    path.write_text("untouched")
    monkeypatch.setattr("sadhan.sessions.new_session_name", lambda: "taken")
    with pytest.raises(FileExistsError):
        fork_session(recorder, [DONE.message], 1)
    assert path.read_text() == "untouched"
    assert not list(recorder.sessions_dir.glob(".fork-*"))
