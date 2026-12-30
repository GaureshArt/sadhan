from pathlib import Path
from types import SimpleNamespace

import pytest

from sadhan.config import Config
from sadhan.tools.files import ReadFile, ReadParams, WriteParams, register
from sadhan.tools.registry import ToolRegistry


def test_file_tools_share_the_shell_workspace(tmp_path):
    tools = ToolRegistry()
    register(SimpleNamespace(config=Config(working_dir=tmp_path), add_tool=tools.add), workspace=Path("/testbed"))
    tools.get("write_file")._run_sync(WriteParams(path="/testbed/a", content="ok"))
    read = ReadFile(tmp_path, 100)
    for path in ("a", "./a", str(tmp_path / "a")):
        assert read._run_sync(ReadParams(path=path)).endswith("\nok")


@pytest.mark.parametrize("path", ["/etc/passwd", "/testbed2/a", "/testbed/../a", "/testbed/.git/a", "./.sadhan/a", "/testbed/link/a"])
def test_absolute_paths_cannot_escape_file_guards(tmp_path, path):
    (tmp_path / "link").symlink_to(tmp_path.parent)
    read = ReadFile(tmp_path, 100)
    read.workspace = Path("/testbed")
    with pytest.raises(ValueError, match="outside|relative|protected|Symlinks"):
        read._run_sync(ReadParams(path=path))
