import asyncio

import pytest

from sadhan.tools.bash import BashParams, BashTool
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
