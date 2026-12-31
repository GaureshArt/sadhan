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


def test_undo_checks_all_paths_before_restoring_and_preserves_local_edits(tmp_path):
    from sadhan.changes import TurnChanges
    from sadhan.tools.files import EditFile, EditParams, WriteFile

    path = tmp_path / "dirty"
    path.write_bytes(b"local work\r\nold\r\n")
    path.chmod(0o750)
    changes = TurnChanges()
    editor, writer = EditFile(tmp_path), WriteFile(tmp_path)
    editor.on_change = writer.on_change = changes.record
    editor._run_sync(EditParams(path="dirty", old_text="old", new_text="new"))
    writer._run_sync(WriteParams(path="created", content="hello"))
    editor._run_sync(EditParams(path="created", old_text="hello", new_text="hello again"))
    assert "Delete" in changes.undo_prompt() and "Restore" in changes.undo_prompt()
    changes.undo(tmp_path)
    assert path.read_bytes() == b"local work\r\nold\r\n" and path.stat().st_mode & 0o777 == 0o750
    assert not (tmp_path / "created").exists()
    with pytest.raises(ValueError, match="Nothing to undo"):
        changes.undo(tmp_path)
    editor._run_sync(EditParams(path="dirty", old_text="old", new_text="new"))
    writer._run_sync(WriteParams(path="created", content="hello"))
    (tmp_path / "created").write_text("human")
    with pytest.raises(ValueError, match="Reverted 0 of 2"):
        changes.undo(tmp_path)
    assert "new" in path.read_text() and (tmp_path / "created").read_text() == "human"
    (tmp_path / "created").unlink()
    (tmp_path / "created").symlink_to(path)
    with pytest.raises(ValueError, match="Reverted 0 of 2"):
        changes.undo(tmp_path)
    assert (tmp_path / "created").is_symlink()


def test_undo_refuses_interleaved_external_changes(tmp_path):
    from sadhan.changes import TurnChanges
    from sadhan.tools.files import EditFile, EditParams

    editor = EditFile(tmp_path)
    changes = TurnChanges()
    editor.on_change = changes.record
    target = tmp_path / "file"
    target.write_text("initial")
    editor._run_sync(EditParams(path="file", old_text="initial", new_text="edit"))
    target.write_text("manual")
    editor._run_sync(EditParams(path="file", old_text="manual", new_text="manual plus edit"))
    with pytest.raises(ValueError, match="Incomplete"):
        changes.undo(tmp_path)
    assert target.read_text() == "manual plus edit"
