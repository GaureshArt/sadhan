"""One in-memory checkpoint for the active TUI turn."""

from dataclasses import dataclass
from difflib import unified_diff

from rich.text import Text

from .terminal import plain
from .tools.files import version

MAX_SNAPSHOT_CHARS = 8 * 1024 * 1024
MAX_PREVIEW = 60_000


@dataclass
class Change:
    before: str | None
    after: str
    stamp: tuple[int, ...]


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
            self.files[path] = Change(before, after, version(current))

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
