"""On-demand syntax checks, independent of repository scripts and plugins."""

import asyncio
import json
import sys
import tomllib
from pathlib import Path

from pydantic import BaseModel, Field

from .base import Tool
from .files import check_path, open_parent, read_text
from .shell import _env


class DiagnosticParams(BaseModel, extra="forbid"):
    paths: list[str] = Field(min_length=1, max_length=10, description="Project-relative source paths")


class Diagnostics(Tool):
    name = "diagnostics"
    description = (
        "Batch syntax checks for Python, JSON, TOML and JavaScript after related edits. "
        "No project code is executed. Does not replace lint, type checks or tests."
    )
    params = DiagnosticParams

    def __init__(self, root):
        self.root = root

    async def run(self, args):
        results = []
        for path in dict.fromkeys(args.paths):
            try:
                result = await self.check(path)
            except (OSError, ValueError, RecursionError, TimeoutError) as exc:
                result = f"Check failed ({type(exc).__name__}): {str(exc)[:240]}"
            results.append(f"{path[:200]!r}: {result}")
        return "\n".join(results)

    async def check(self, path):
        suffix = Path(path).suffix
        check_path(self.root, path)
        with open_parent(self.root, path) as (fd, name):
            text, _ = read_text(fd, name)
        if suffix == ".json":
            json.loads(text)
        elif suffix == ".toml":
            tomllib.loads(text)
        elif suffix in {".py", ".pyi", ".js", ".mjs", ".cjs"}:
            if suffix in {".py", ".pyi"}:
                command = [sys.executable, "-I", "-S", "-c", "import sys; compile(sys.stdin.buffer.read(), '<input>', 'exec')"]
            else:
                mode = "commonjs" if suffix == ".cjs" else "module"
                command = ["node", "--check", "--input-type=" + mode]
            proc = await asyncio.create_subprocess_exec(
                *command, cwd="/", env={"PATH": _env().get("PATH", "")}, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
            )
            try:
                async with asyncio.timeout(5):
                    _, stderr = await proc.communicate(text.encode())
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
            if proc.returncode:
                return "Syntax check failed: " + stderr.decode(errors="replace")[-700:]
        else:
            return "Unsupported file type. Use project checks."
        return "Syntax OK"
