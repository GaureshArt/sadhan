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


def test_turn_diff_combines_edits_with_original_dirty_contents(tmp_path):
    from sadhan.changes import TurnChanges
    from sadhan.tools.files import EditFile, EditParams, WriteFile

    path = tmp_path / "dirty"
    path.write_text("local work\nold\n")
    changes = TurnChanges()
    editor, writer = EditFile(tmp_path), WriteFile(tmp_path)
    editor.on_change = writer.on_change = changes.record
    editor._run_sync(EditParams(path="./dirty", old_text="old", new_text="middle"))
    editor._run_sync(EditParams(path=str(path), old_text="middle", new_text="new"))
    writer._run_sync(WriteParams(path="empty", content=""))
    preview = changes.preview().plain
    assert "local work" in preview and "-old" in preview and "+new" in preview and "middle" not in preview
    assert "Created  'empty'" in preview
    changes.reset()
    assert not changes.files
