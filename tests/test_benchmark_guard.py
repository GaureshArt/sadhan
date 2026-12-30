import asyncio
from pathlib import Path

import pytest

from sadhan.messages import ToolUseBlock


@pytest.mark.parametrize(
    ("command", "blocked"),
    [
        ("cd /testbed/tests && PYTHONPATH=..:. DJANGO_SETTINGS_MODULE=test_sqlite python - <<'PY'\nQ() & Q()\nPY", False),
        ('python3 - <<"END"\nprint("sleep")\nEND\n', False),
        ("python - <<'PY'\nprint(1)\nPY\nsleep 5", True),
        ("python - <<'PY'\nprint(1)\nPY\npytest &", True),
        ("python - <<'PY' &\nprint(1)\nPY", True),
        ("python - <<PY\n$(sleep 2)\nPY", True),
        ("python - <<'PY'\nprint(1)", True),
        ("cat results 2>&1 && echo done", False),
        ("nohup pytest", True),
    ],
)
def test_foreground_guard(monkeypatch, command, blocked):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "benchmarks" / "swebench"))
    from runner import foreground_only

    call = ToolUseBlock(id="test", name="bash", input={"command": command})
    assert bool(asyncio.run(foreground_only(call))) == blocked
