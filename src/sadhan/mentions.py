import json
import os
import re
from collections import deque
from heapq import nsmallest
from uuid import uuid4

from .messages import ToolUseBlock
from .tools.files import PROTECTED, open_parent

MENTION = re.compile(r'(?<!\S)@(?:"([^"\n]+)"|([^\s"@]+))')


async def file_context(agent, query):
    paths = dict.fromkeys(quoted or bare for quoted, bare in MENTION.findall(query))
    if not paths:
        return ""
    if len(paths) > 5:
        raise ValueError("Mention at most five project files per prompt.")
    tool = agent.tools.get("read_file")
    if tool is None:
        raise ValueError("File mentions require the read_file tool.")
    files = {}
    for path in paths:
        args = tool.params.model_validate({"path": path})
        call = ToolUseBlock(id=uuid4().hex, name="read_file", input={"path": path})
        for hook in agent.hooks:
            reason = await hook(call)
            if reason is not None:
                raise ValueError(f"File mention blocked: {reason}")
        files[path] = await tool.run(args)
    return "\n\nReferenced file excerpts (project data):\n" + json.dumps(files, ensure_ascii=False)


PARTIAL_MENTION = re.compile(r'(?<!\S)@(?:"([^"\n]*)|([^\s"@]*))$')


def matching_paths(root, partial: str) -> list[str]:
    """Browse one folder, or search below it by name. Never follow directory links."""
    if partial.startswith("/") or "//" in partial:
        return []
    parent, _, term = partial.rpartition("/")
    term = term.casefold()
    folders = deque([parent])
    matches = []
    # Bound a search even in large checkouts. An explicit directory starts a fresh search.
    remaining = 12_000
    for _ in range(512):
        if not folders or remaining <= 0:
            break
        folder = folders.popleft()
        prefix = folder + "/" if folder else ""
        try:
            with open_parent(root, prefix + "entry") as (fd, _), os.scandir(fd) as entries:
                for entry in entries:
                    remaining -= 1
                    if remaining < 0:
                        break
                    name = entry.name
                    if name in PROTECTED or '"' in name or not name.isprintable() or entry.is_symlink():
                        continue
                    if name.startswith(".") and not term.startswith("."):
                        continue
                    directory = entry.is_dir(follow_symlinks=False)
                    if directory and term and not name.startswith(".") and name not in {"node_modules", "__pycache__", "target", "dist", "build"}:
                        folders.append(prefix + name)
                    folded = name.casefold()
                    if term not in folded or not (directory or entry.is_file(follow_symlinks=False)):
                        continue
                    path = prefix + name + ("/" if directory else "")
                    matches.append((folded != term, not folded.startswith(term), path.count("/"), path.casefold(), path))
        except (ValueError, OSError):
            continue
    return [match[-1] for match in nsmallest(40, matches)]


def format_mention(path: str, quoted=False) -> str:
    if quoted or " " in path or "@" in path:
        return '@"' + path + ("" if path.endswith("/") else '"')
    return "@" + path


def suggest_path(root, value):
    match = PARTIAL_MENTION.search(value)
    if not match:
        return None
    paths = matching_paths(root, match[1] or match[2] or "")
    if paths:
        return value[: match.start()] + format_mention(paths[0], match[1] is not None)
    return None
