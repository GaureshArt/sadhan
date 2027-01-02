"""Local Git views. Only a confirmed, reviewed index can be committed."""

import asyncio
import os
import signal
from contextlib import suppress

from .terminal import plain
from .tools.shell import _env


async def git(root, *args):
    env = {k: v for k, v in _env().items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_LITERAL_PATHSPECS="1")
    proc = await asyncio.create_subprocess_exec(
        "git", "--no-pager", "-c", "color.ui=false", "-c", "core.fsmonitor=false", *args,
        start_new_session=True,
        cwd=root, env=env, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    try:
        async with asyncio.timeout(30):
            output = bytearray()
            while chunk := await proc.stdout.read(16384):
                output.extend(chunk)
                if len(output) > 128000:
                    raise ValueError("Git output too large. Inspect with !git and narrow the staged changes.")
            await proc.wait()
    except BaseException:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.communicate()
        raise
    text = plain(output.decode(errors="replace")).strip()
    if proc.returncode:
        raise ValueError(text or "Git command failed.")
    return text


async def git_report(root):
    status = await git(root, "status", "--short", "--branch")
    staged = await git(root, "diff", "--cached", "--no-ext-diff", "--no-textconv", "--stat")
    changes = await git(root, "diff", "--no-ext-diff", "--no-textconv", "--stat")
    history = await git(root, "log", "-5", "--oneline") if await git(root, "rev-parse", "--revs-only", "HEAD") else ""
    return f"{status}\n\nStaged\n{staged or 'None'}\n\nUnstaged\n{changes or 'None'}\n\nRecent commits\n{history or 'None'}"


async def commit_preview(root, message):
    if not message:
        names = (await git(root, "diff", "--cached", "--name-only")).splitlines()
        message = "Update " + (", ".join(names)[:140] if len(names) <= 3 else f"{len(names)} staged files")
    if not message.isprintable() or len(message) > 200:
        raise ValueError("Use /commit MESSAGE with a one-line message up to 200 characters.")
    if await git(root, "rev-parse", "--show-prefix"):
        raise ValueError("Open Sadhan at the repository root to commit.")
    tree = await git(root, "write-tree")
    diff = await git(root, "diff", "--cached", "--no-ext-diff", "--no-textconv")
    if not diff:
        raise ValueError("Nothing staged. Stage selected files with !git add -- path first.")
    head = await git(root, "rev-parse", "--revs-only", "HEAD")
    branch = await git(root, "branch", "--show-current")
    return message, branch or "(detached HEAD)", head, tree, diff
