"""Local Git views. Only a confirmed, reviewed index can be committed."""

import asyncio
import os

from .terminal import plain


async def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_LITERAL_PATHSPECS="1")
    proc = await asyncio.create_subprocess_exec(
        "git", "--no-pager", "-c", "color.ui=false", "-c", "core.fsmonitor=false", *args,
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
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.communicate()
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
