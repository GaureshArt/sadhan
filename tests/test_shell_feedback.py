import asyncio
from unittest.mock import AsyncMock

import pytest

from sadhan.agent import Agent
from sadhan.config import Config
from sadhan.messages import Message, TextBlock, ToolUseBlock
from sadhan.provider import ChatResult, LiteLLMProvider
from sadhan.tools.bash import BashParams, BashTool
from sadhan.tools.registry import ToolRegistry
from sadhan.tools.shell import PersistentShell


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("(echo FAILED; exit 1) 2>&1 | tail -1", "[exit code: 1]\nFAILED\n"),
        ("echo passed | tail -1", "passed\n"),
        ("true", "[exit code: 0, no output]"),
        ("yes | head -1", "[exit code: 141] Possible SIGPIPE"),
        ("false | (exit 3) | cat", "[exit code: 3]"),
    ],
)
def test_shell_feedback(tmp_path, command, expected):
    async def check():
        tool = BashTool(PersistentShell(tmp_path), timeout=5)
        try:
            output = await tool.run(BashParams(command=command))
            assert output.startswith(expected)
            assert await tool.run(BashParams(command="echo ready")) == "ready\n"
        finally:
            await tool.close()

    asyncio.run(check())


def test_exit_codes_and_timeouts_steer_without_aborting(tmp_path):
    shell = AsyncMock()
    shell.run.side_effect = [("failure 0.1s", 1), ("failure 0.2s", 1), ("[exit code: 1]", 0), TimeoutError("Timed out")]
    tools = ToolRegistry()
    tools.add(BashTool(shell, 5))
    provider = LiteLLMProvider("test")
    call = ToolUseBlock(id="1", name="bash", input={"command": "pytest"})
    check = ChatResult(message=Message(role="assistant", content=[call]))
    done = ChatResult(message=Message(role="assistant", content=[TextBlock(text="blocked")]))
    provider.chat = AsyncMock(side_effect=[check] * 4 + [done])
    agent = Agent(provider=provider, config=Config(working_dir=tmp_path, max_consecutive_errors=2), tools=tools, hooks=[])
    assert asyncio.run(agent.run("check")).text == "blocked"
    notes = [req.kwargs["messages"][-1].text for req in provider.chat.await_args_list]
    assert "nonzero exit" in notes[1] and "Repeated action" in notes[2]
    assert "nonzero exit" not in notes[3] and "Repeated" not in notes[3]
    assert "partial effects" in agent.state.messages[-2].content[0].content
    assert all("Repeated action" not in msg.text for msg in agent.state.messages)
