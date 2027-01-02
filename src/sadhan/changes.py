"""One checkpoint for a TUI turn."""

import os
from dataclasses import dataclass
from difflib import unified_diff

from rich.text import Text

from .terminal import plain
from .tools.files import open_parent, read_text, save_text, version

MAX_SNAPSHOT_CHARS = 8 * 1024 * 1024
MAX_PREVIEW = 60_000


@dataclass
class Change:
    before: str | None
    after: str
    stamp: tuple[int, ...]
    prior: tuple[int, ...] | None = None


class TurnChanges:
    def __init__(self):
        self.files: dict[str, Change] = {}
        self.reset()

    def reset(self):
        self.files.clear()
        self.problem = ""
        self.size = 0

    def record(self, path, before, after, original, current):
        if self.problem:
            return
        previous = self.files.get(path)
        if previous:
            if not original or previous.stamp != version(original) or previous.after != before:
                self.problem = f"File changed outside Sadhan between edits: {path!r}."
                return
            before = previous.before
            self.size -= len(previous.after)
        else:
            self.size += len(before or "")
        self.size += len(after)
        if self.size > MAX_SNAPSHOT_CHARS:
            self.problem = "The turn exceeded the in-memory checkpoint limit."
            return
        if before == after:
            self.size -= len(before) + len(after)
            self.files.pop(path, None)
        else:
            prior = previous.prior if previous else version(original) if original else None
            self.files[path] = Change(before, after, version(current), prior)

    def undo_prompt(self):
        if self.problem:
            raise ValueError(self.problem + " Incomplete checkpoint. Undo disabled.")
        if not self.files:
            raise ValueError("Nothing to undo. Only the last turn’s edit_file and write_file changes are tracked.")
        paths = [f"{'Delete' if change.before is None else 'Restore'}  {path!r}" for path, change in self.files.items()]
        return "Bash and plugin changes, chat history and charges will remain.\n\n" + "\n".join(paths)

    def undo(self, root, older=()):
        self.undo_prompt()
        total = len(self.files)
        # Check every path before modifying any. Recheck each file immediately before restoring it.
        for apply in (False, True):
            for path, change in list(self.files.items()):
                try:
                    with open_parent(root, path) as (directory, name):
                        current, info = read_text(directory, name)
                        if version(info) != change.stamp or current != change.after:
                            raise ValueError("File changed after the agent's edit.")
                        if not apply:
                            continue
                        if change.before is None:
                            if version(os.stat(name, dir_fd=directory, follow_symlinks=False)) != change.stamp:
                                raise ValueError("File changed during undo.")
                            os.unlink(name, dir_fd=directory)
                        else:
                            save_text(directory, name, change.before, info)
                            for turn in older:
                                if prior := turn.files.get(path):
                                    if prior.stamp == change.prior and prior.after == change.before:
                                        prior.stamp = version(os.stat(name, dir_fd=directory, follow_symlinks=False))
                                    break
                        del self.files[path]
                except (OSError, ValueError) as exc:
                    reason = exc.strerror if isinstance(exc, OSError) else str(exc)
                    raise ValueError(f"Undo stopped at {path!r}. {reason} Reverted {total - len(self.files)} of {total} files.") from None
        self.reset()

    def preview(self):
        text = Text()
        text.append("Only edit_file and write_file are tracked. Bash and plugin changes are excluded.\n", style="dim")
        if self.problem:
            text.append(plain(self.problem) + " Checkpoint incomplete.", style="bold red")
            return text
        if not self.files:
            text.append("No file tool changes to show.", style="bold")
        for path, change in self.files.items():
            status = "Created" if change.before is None else "Edited"
            text.append(f"\n{status}  {path!r}\n", style="bold #92c5ef")
            old = (change.before or "").splitlines(keepends=True)
            new = change.after.splitlines(keepends=True)
            for i, line in enumerate(unified_diff(old, new)):
                if i < 2:
                    continue
                if len(text) + len(line) > MAX_PREVIEW or len(text.spans) >= 2500:
                    text.append("… preview truncated. Inspect remaining changes in your editor.", style="bold")
                    return text
                style = {"+": "#90d6a1", "-": "#f0a49d", "@": "#92c5ef"}.get(line[0], "#acaca6")
                text.append(plain(line.rstrip("\n").replace("\r", "␍")) + "\n", style=style)
                if not line.endswith("\n"):
                    text.append("\\ No newline at end of file\n", style="dim")
        return text
