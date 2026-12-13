import asyncio
from unittest.mock import AsyncMock

from sadhan.agent import Agent
from sadhan.config import Config
from sadhan.messages import Message, TextBlock, ToolResultBlock, ToolUseBlock
from sadhan.progress import RunProgress
from sadhan.provider import ChatResult
from sadhan.tools.files import ReadFile
from sadhan.tools.registry import ToolRegistry


def test_edit_resets_reminder_only_after_a_real_change():
    progress = RunProgress(rounds=5)
    edit = ToolUseBlock(id="1", name="edit_file", input={"old_text": "x", "new_text": "x"})
    result = ToolResultBlock(tool_use_id="1", content="Already identical")
    progress.record([edit], [result])
    assert "question" in progress.reminder()
    edit.input["new_text"] = "y"
    progress.record([edit], [result.model_copy(update={"is_error": True})])
    assert not progress.edited and not progress.reminder()
    progress.record([edit], [ToolResultBlock(tool_use_id="1", content="Edited")])
    assert progress.edited and progress.rounds == 0

    read = ToolUseBlock(id="2", name="read_file", input={"path": "a"})
    for step in range(1, 12):
        progress.record([read, read], [result, result])
        assert bool(progress.reminder()) == (step in {3, 11})


def test_reminder_is_transient_and_resets_between_requests(tmp_path):
    (tmp_path / "a").write_text("hello")
    tools = ToolRegistry()
    tools.add(ReadFile(tmp_path, 100))
    read = ToolUseBlock(id="1", name="read_file", input={"path": "a"})
    inspect = ChatResult(message=Message(role="assistant", content=[read]))
    done = ChatResult(message=Message(role="assistant", content=[TextBlock(text="done")]))
    provider = AsyncMock()
    provider.chat.side_effect = [inspect] * 6 + [done, done]
    agent = Agent(provider=provider, config=Config(), tools=tools, hooks=[])
    assert asyncio.run(agent.run("explain")) == done.message
    assert "question" in provider.chat.await_args.kwargs["messages"][-1].text
    assert asyncio.run(agent.run("again")) == done.message
    assert all("question" not in message.text for message in agent.state.messages)
    assert provider.chat.await_args.kwargs["messages"] is agent.state.messages
