import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from textual.widgets import Collapsible

from sadhan.__main__ import run_prompt
from sadhan.agent import MAX_PENDING, MAX_PENDING_CHARS, Agent
from sadhan.compaction import Compactor
from sadhan.config import Config
from sadhan.event import MessageCommitted, RunFinished, ToolStarted
from sadhan.messages import Message, TextBlock, ToolUseBlock
from sadhan.provider import ChatResult, LiteLLMProvider
from sadhan.sessions import SessionRecorder, load_messages
from sadhan.tools.bash import BashTool
from sadhan.tools.files import ReadFile, WriteFile
from sadhan.tools.registry import ToolRegistry
from sadhan.tui import TerminalUI


def reply(*blocks):
    return ChatResult(message=Message(role="assistant", content=list(blocks)))


DONE = reply(TextBlock(text="Done"))
WRITE = ToolUseBlock(id="write", name="write_file", input={"path": "output", "content": "updated"})
BASH = ToolUseBlock(id="shell", name="bash", input={"command": "pytest"})


def make_agent(root, chat, **limits):
    tools = ToolRegistry()
    tools.add(WriteFile(root))
    tools.add(ReadFile(root, 100))
    provider = LiteLLMProvider("test")
    provider.chat = AsyncMock(side_effect=chat)
    return Agent(provider=provider, config=Config(working_dir=root, **limits), tools=tools, hooks=[])


def test_project_guidance_is_transient_and_refreshes_between_runs(tmp_path):
    path = tmp_path / "AGENTS.md"
    path.write_text("Use local conventions.")
    agent = make_agent(tmp_path, [reply(WRITE), DONE, DONE, DONE], context_window=8192)
    agent.compactor = Compactor(agent.provider, agent.config, agent.bus)
    agent.provider.estimate_tokens = Mock(return_value=100)
    hook = AsyncMock(return_value=None)
    agent.hooks.append(hook)
    assert asyncio.run(run_prompt(agent, "start")) == 0
    assert [call.args[0].name for call in hook.await_args_list] == ["read_file", "write_file"]
    for call in agent.provider.chat.await_args_list:
        messages = call.kwargs["messages"]
        assert messages[0].role == "user" and "Use local conventions." in messages[0].text
        assert messages[1].text == "start" and call.kwargs["system_prompt"] == agent.config.system_prompt
        assert messages[0] not in agent.state.messages
    assert agent.provider.estimate_tokens.call_args.args[0][0] == messages[0]
    path.write_text("Revised instructions.")
    assert asyncio.run(run_prompt(agent, "again")) == 0
    assert "Revised instructions." in agent.provider.chat.await_args.kwargs["messages"][0].text
    path.unlink()
    assert asyncio.run(run_prompt(agent, "continue")) == 0
    assert agent.provider.chat.await_args.kwargs["messages"][0].text == "start"


def test_project_guidance_respects_permissions_and_explicit_mentions(tmp_path):
    (tmp_path / "AGENTS.md").write_text("Project rule")
    agent = make_agent(tmp_path, [DONE, DONE, DONE])
    hook = AsyncMock(return_value="denied")
    agent.hooks.append(hook)
    assert asyncio.run(run_prompt(agent, "first")) == 0
    assert agent.provider.chat.await_args.kwargs["messages"][0].text == "first"
    reader = agent.tools.remove("read_file")
    hook.return_value = None
    assert asyncio.run(run_prompt(agent, "second")) == 0
    assert agent.provider.chat.await_args.kwargs["messages"][0].text == "first"
    hook.assert_awaited_once()
    agent.tools.add(reader)
    assert asyncio.run(run_prompt(agent, "Review @AGENTS.md")) == 0
    assert hook.await_count == 2
    assert sum(m.text.count("Project rule") for m in agent.provider.chat.await_args.kwargs["messages"]) == 1


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "binary", "oversized", "invalid", "empty", "outside"])
def test_project_guidance_skips_unsafe_or_missing_files(tmp_path, kind):
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "AGENTS.md"
    outside.write_text("outside")
    path = root / "AGENTS.md"
    if kind == "symlink":
        path.symlink_to(outside)
    elif kind == "hardlink":
        path.hardlink_to(outside)
    elif kind != "outside":
        path.write_bytes({"binary": b"a\0b", "oversized": b"x" * 16385, "invalid": b"\xff", "empty": b"  "}[kind])
    agent = make_agent(root, [DONE])
    assert asyncio.run(run_prompt(agent, "start")) == 0
    assert agent.provider.chat.await_args.kwargs["messages"][0].text == "start"


async def terminal(agent):
    app = TerminalUI(agent.config.working_dir, "test")
    agent.bus.subscribe(app.handle)
    app.run_async = AsyncMock()
    await app.interact(agent, run_prompt)
    return app


def test_steer_during_bash_skips_write_and_saves_in_order(tmp_path):
    async def check():
        started, release = asyncio.Event(), asyncio.Event()

        async def run(command, timeout):
            started.set()
            await release.wait()
            return "passed", 0

        agent = make_agent(tmp_path, [reply(BASH, WRITE), DONE])
        shell = AsyncMock()
        shell.run.side_effect = run
        agent.tools.add(BashTool(shell, 10))
        recorder = SessionRecorder(tmp_path / ".sadhan/sessions", "test")
        agent.bus.subscribe(recorder.handle)
        events = []
        agent.bus.subscribe(events.append)
        app = await terminal(agent)
        async with app.run_test() as pilot, asyncio.timeout(10):
            await pilot.press("a", "enter")
            await started.wait()
            await pilot.press("b", "enter", "c", "enter")
            assert app.queued.display and "2 queued" in str(app.queued.render())
            assert agent.provider.chat.await_count == 1
            assert len(load_messages(recorder.sessions_dir / "test.jsonl")) == 2
            release.set()
            while app.busy:
                await pilot.pause()
            assert not app.queued.display and not app.input_box.value
            assert len(app.query(".request")) == 3
            assert "Skipped" in app.query(Collapsible).last().title

        assert [e.call.id for e in events if isinstance(e, ToolStarted)] == ["shell"]
        assert [e.status for e in events if isinstance(e, RunFinished)] == ["done"]
        assert not (tmp_path / "output").exists()
        saved = load_messages(recorder.sessions_dir / "test.jsonl")
        assert saved == agent.state.messages
        wire = agent.provider._to_wire(saved, None)
        assert [m["role"] for m in wire] == ["user", "assistant", "tool", "tool", "user", "user", "assistant"]
        assert wire[2] == {"role": "tool", "tool_call_id": "shell", "content": "passed"}
        assert wire[3]["tool_call_id"] == "write" and "Skipped" in wire[3]["content"]
        assert [m["content"] for m in wire[4:]] == ["b", "c", "Done"]

    asyncio.run(check())


@pytest.mark.parametrize("draft", ["", "keep"])
def test_escape_preserves_unsent_input_without_carrying_it_to_another_run(tmp_path, draft):
    async def check():
        async def chat(on_text_delta, **kwargs):
            on_text_delta("Partial")
            await asyncio.Event().wait()

        agent = make_agent(tmp_path, chat)
        app = await terminal(agent)
        async with app.run_test() as pilot, asyncio.timeout(10):
            await pilot.press("a", "enter", "b", "enter")
            app.input_box.value = "/sessions"
            await pilot.press("enter")
            assert app.input_box.value == "/sessions" and app.pending == ["b"]
            app.input_box.value = draft
            await pilot.press("escape")
            await pilot.pause()
            assert not app.busy and not app.queued.display
            assert app.input_box.value == (draft or "b")
            if draft:
                assert any("Unsent · b" in str(row.render()) for row in app.query(".note"))
            agent.provider.chat.side_effect = [DONE]
            app.input_box.value = "fresh"
            await pilot.press("enter")
            await pilot.pause()
            assert [m.text for m in agent.state.messages] == ["a", "Partial", "fresh", "Done"]

    asyncio.run(check())


@pytest.mark.parametrize("first", [DONE, reply(WRITE)])
def test_streaming_steer_precedes_dispatch_or_completion(tmp_path, first):
    requests = []

    async def chat(messages, **kwargs):
        requests.append(list(messages))
        if len(requests) == 1:
            agent.steer("read only")
            return first
        return DONE

    agent = make_agent(tmp_path, chat)
    assert asyncio.run(agent.run("start")) == DONE.message
    assert len(requests) == 2 and requests[1][-2] == Message.user("read only")
    assert "Step 2/" in requests[1][-1].text
    assert not (tmp_path / "output").exists()
    if first.message.tool_uses:
        assert requests[1][-3].content[0].is_error


def test_instruction_during_approval_prevents_dispatch(tmp_path):
    async def approve(call):
        agent.steer("cancel the edit")

    agent = make_agent(tmp_path, [reply(WRITE), DONE])
    agent.hooks.append(approve)
    assert asyncio.run(agent.run("start")) == DONE.message
    assert not (tmp_path / "output").exists()
    assert agent.state.messages[2].content[0].is_error


def test_steer_during_backoff_with_file_mention_is_committed_once(tmp_path, monkeypatch):
    (tmp_path / "notes").write_text("test data")
    reads = []

    async def hook(call):
        reads.append(call.input["path"])

    async def backoff(delay):
        if delay == 1:
            agent.steer("check @notes")

    agent = make_agent(tmp_path, [ConnectionError(), ConnectionError(), DONE])
    agent.hooks.append(hook)
    events = []
    agent.bus.subscribe(events.append)
    monkeypatch.setattr("sadhan.agent.asyncio.sleep", backoff)
    assert asyncio.run(agent.run("start")) == DONE.message
    assert reads == ["notes"]
    delivered = [e for e in events if isinstance(e, MessageCommitted) and e.steering]
    assert len(delivered) == 1 and delivered[0].original_prompt == "check @notes"
    assert "test data" in delivered[0].message.text
    assert agent.state.step == 3


def test_blocked_mention_stops_before_sending_any_of_the_pending_batch(tmp_path):
    async def deny(call):
        return "blocked"

    async def chat(**kwargs):
        agent.steer("wait")
        agent.steer("check @private")
        return DONE

    agent = make_agent(tmp_path, chat)
    agent.hooks.append(deny)
    assert asyncio.run(agent.run("start")) is None
    assert agent.state.status == "error" and agent.provider.chat.await_count == 1
    assert [m.text for m in agent.state.messages] == ["start", "Done"]


def test_new_input_during_compaction_keeps_both_messages(tmp_path):
    async def compact(messages, tools, *, project=None):
        if len(messages) == 3:
            agent.steer("second")
            return [Message.user("summary"), *messages[1:]]

    async def chat(messages, **kwargs):
        if agent.state.step == 1:
            agent.steer("first")
        return DONE

    agent = make_agent(tmp_path, chat)
    agent.compactor = AsyncMock(context_usage=None)
    agent.compactor.maybe_compact.side_effect = compact
    assert asyncio.run(agent.run("start")) == DONE.message
    assert [m.text for m in agent.state.messages] == ["summary", "Done", "first", "second", "Done"]


def test_steering_is_bounded_and_only_for_one_active_run(tmp_path):
    async def chat(**kwargs):
        if agent.state.step == 1:
            with pytest.raises(RuntimeError, match="already active"):
                await agent.run("overlap")
            for invalid in [" ", " /models other", "/review", "x" * (MAX_PENDING_CHARS + 1)]:
                with pytest.raises(ValueError):
                    agent.steer(invalid)
            for i in range(MAX_PENDING):
                agent.steer(str(i))
            with pytest.raises(ValueError):
                agent.steer("overflow")
        return DONE

    agent = make_agent(tmp_path, chat)
    with pytest.raises(ValueError, match="No active run"):
        agent.steer("early")
    assert asyncio.run(agent.run("start")) == DONE.message
    assert [m.text for m in agent.state.messages[2:-1]] == list(map(str, range(MAX_PENDING)))
    with pytest.raises(ValueError, match="No active run"):
        agent.steer("late")


@pytest.mark.parametrize("limit", ["max_steps", "max_cost", "max_tool_calls"])
def test_steering_does_not_reset_limits(tmp_path, limit):
    async def chat(**kwargs):
        if agent.state.step == 1:
            if limit == "max_tool_calls":
                return reply(BASH)
            agent.steer("more")
            agent.provider.spent = 1
            return DONE
        return reply(WRITE)

    async def run(command, timeout):
        agent.steer("more")
        return "ok", 0

    agent = make_agent(tmp_path, chat, **{limit: 1})
    shell = AsyncMock()
    shell.run.side_effect = run
    agent.tools.add(BashTool(shell, 10))
    assert asyncio.run(agent.run("start")) is None
    assert agent.state.status == "error" and not (tmp_path / "output").exists()
    if limit == "max_tool_calls":
        assert agent.state.step == 2 and agent.state.messages[-1].content[0].is_error
    else:
        assert agent.provider.chat.await_count == 1
        assert [m.text for m in agent.state.messages] == ["start", "Done"]
