import asyncio
from unittest.mock import AsyncMock

from sadhan.agent import Agent
from sadhan.config import Config
from sadhan.messages import Message, TextBlock, ToolResultBlock, ToolUseBlock
from sadhan.progress import RunProgress
from sadhan.provider import ChatResult
from sadhan.tools.files import ReadFile
from sadhan.tools.registry import ToolRegistry


def test_only_confirmed_changes_count():
    progress = RunProgress()
    edit = ToolUseBlock(id="1", name="edit_file", input={"old_text": "x", "new_text": "x"})
    result = ToolResultBlock(tool_use_id="1", content="Already identical")
    progress.record([edit], [result])
    edit.input["new_text"] = "y"
    progress.record([edit], [result.model_copy(update={"is_error": True})])
    assert progress.edits == 0
    progress.record([edit], [ToolResultBlock(tool_use_id="1", content="Edited")])
    assert progress.edits == 1


def test_guidance_tracks_tightest_limit():
    progress = RunProgress(tool_calls=4)
    config = Config(max_steps=20, max_tool_calls=10, timeout=100)
    note = progress.reminder(config, 4, seconds_left=8, context=(500, 1000))
    assert "8.0s left" in note and "context ~500/1000" in note and "Prioritize" in note
    assert "Prioritize" not in progress.reminder(config, 4, seconds_left=80)
    assert "Prioritize" in progress.reminder(config, 19)
    assert "Answer now" in progress.reminder(config, 20)
    progress.tool_calls = 10
    assert "Answer now" in progress.reminder(config, 5)


def test_reminder_is_transient_and_resets_between_requests(tmp_path):
    (tmp_path / "a").write_text("hello")
    tools = ToolRegistry()
    tools.add(ReadFile(tmp_path, 100))
    read = ToolUseBlock(id="1", name="read_file", input={"path": "a"})
    inspect = ChatResult(message=Message(role="assistant", content=[read, read.model_copy(update={"id": "2"})]))
    done = ChatResult(message=Message(role="assistant", content=[TextBlock(text="done")]))
    provider = AsyncMock(spec=["chat"])
    provider.chat = AsyncMock()
    provider.chat.side_effect = [inspect] * 2 + [done, done]
    agent = Agent(provider=provider, config=Config(max_steps=3, max_tool_calls=5, timeout=60), tools=tools, hooks=[])
    assert asyncio.run(agent.run("explain")) == done.message
    notes = [call.kwargs["messages"][-1].text for call in provider.chat.await_args_list]
    assert "Step 1/3 (2 after this)" in notes[0] and "s left" in notes[0]
    assert "tool calls 2/5 (3 left)" in notes[1]
    assert "tool calls 4/5 (1 left)" in notes[2] and "Answer now" in notes[2]
    assert asyncio.run(agent.run("again")) == done.message
    assert all("[Run status]" not in message.text for message in agent.state.messages)
    note = provider.chat.await_args.kwargs["messages"][-1].text
    assert "Step 1/3" in note and "tool calls 0/5" in note


def test_changed_evidence_edits_and_steering_clear_repeat_guidance():
    progress = RunProgress()
    read = ToolUseBlock(id="1", name="read_file", input={"path": "a"})
    result = ToolResultBlock(tool_use_id="1", content="a")
    progress.record([read], [result])
    progress.record([read], [result])
    assert "Repeated" in progress.guidance
    progress.record([read], [result.model_copy(update={"content": "b"})])
    assert not progress.guidance
    progress.record([ToolUseBlock(id="2", name="write_file", input={"path": "b"})], [ToolResultBlock(tool_use_id="2", content="ok")])
    assert "Review the diff" in progress.guidance
    progress.record([read], [result])
    assert not progress.guidance
    progress.redirect()
    progress.record([read], [result])
    assert not progress.guidance and progress.edits == 1


def test_overlapping_results_across_different_searches():
    progress = RunProgress()
    lines = [f"distinct line of source {i}" for i in range(10)]
    for i in range(2):
        call = ToolUseBlock(id=str(i), name="bash", input={"command": f"sed -n '{i+1},10p' a.py"})
        result = ToolResultBlock(tool_use_id=str(i), content="\n".join(lines[i:]))
        progress.record([call], [result])
    assert "already seen" in progress.guidance
    progress.redirect()
    progress.record([call], [result])
    assert not progress.guidance


def test_progress_distinguishes_changes_from_shell_results():
    progress = RunProgress()
    shell = ToolUseBlock(id="1", name="bash", input={"command": "pytest"})
    write = ToolUseBlock(id="2", name="write_file", input={"path": "a"})
    failed = ToolResultBlock(tool_use_id="1", content="failure", exit_code=1)
    progress.record([shell], [failed])
    assert "file-tool changes 0" in progress.reminder(Config(), 2)
    progress.record([write], [ToolResultBlock(tool_use_id="2", content="Created a")])
    assert "no Bash result since edit" in progress.reminder(Config(), 3)
    progress.record([shell], [failed])
    note = progress.reminder(Config(), 4)
    assert "last Bash exit 1" in note and "file-tool changes 1" in note
    assert "no Bash result" not in note


def test_expanding_scope_and_masked_failures_prompt_review():
    progress = RunProgress()

    def edit(path):
        call = ToolUseBlock(id="a", name="edit_file", input={"path": path, "old_text": "x", "new_text": "y"})
        progress.record([call], [ToolResultBlock(tool_use_id="a", content="Edited")])

    shell = ToolUseBlock(id="b", name="bash", input={"command": "check"})
    failure = ToolResultBlock(tool_use_id="b", content="errors", exit_code=1)
    masked = ToolResultBlock(tool_use_id="b", content="EXIT=1\nFAILED (errors=3)", exit_code=0)
    success = ToolResultBlock(tool_use_id="b", content="queries EXIT=0 OK", exit_code=0)
    edit("a.py")
    edit("./a.py")
    progress.record([shell], [failure])
    assert not progress.review_needed
    edit("b.py")
    progress.record([shell], [failure])
    assert progress.review_needed and "2 files" in progress.guidance
    progress.record([shell, shell], [masked, success])
    assert progress.review_needed and "inner status" in progress.guidance
    assert "test expectations" in progress.guidance
    assert progress.last_bash_exit == 0
    progress.record([shell], [success])
    assert not progress.review_needed and "inner status" not in progress.guidance
    progress.redirect()
    progress.record([shell], [failure])
    assert not progress.review_needed
