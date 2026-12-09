import json
import os
import re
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


def suggest_path(root, value):
    match = re.search(r'(?<!\S)@(?:"([^"\n]*)|([^\s"@]*))$', value)
    if not match:
        return None
    partial = match[1] or match[2] or ""
    parent, _, prefix = partial.rpartition("/")
    if partial.startswith("/"):
        return None
    try:
        with open_parent(root, f"{parent}/entry" if parent else "entry") as (fd, _), os.scandir(fd) as entries:
            matches = []
            for entry in entries:
                name = entry.name
                if name in PROTECTED or not name.startswith(prefix) or (name.startswith(".") and not prefix.startswith(".")):
                    continue
                if '"' in name or not name.isprintable() or entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    matches.append(name + "/")
                elif entry.is_file(follow_symlinks=False):
                    matches.append(name)
            if not matches:
                return None
    except (ValueError, OSError):
        return None
    path = (parent + "/" if parent else "") + min(matches)
    if match[1] is not None or " " in path:
        path = '"' + path + ("" if path.endswith("/") else '"')
    return value[: match.start()] + "@" + path
