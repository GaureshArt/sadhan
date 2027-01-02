"""Bounded native discovery. Never follow directory links or invoke a shell."""

import asyncio
import os
from collections import deque
from fnmatch import fnmatchcase

from pydantic import BaseModel, Field

from .base import Tool
from .files import PROTECTED, ignore_patterns, ignored, open_parent, read_text

SKIP = PROTECTED | {"node_modules", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}


class GlobParams(BaseModel, extra="forbid"):
    pattern: str = Field(min_length=1, max_length=256, description="File glob, e.g. *.py or src/**/*.ts")
    path: str = Field(default=".", description="Project-relative directory to search")
    limit: int = Field(default=80, ge=1, le=200)


class GrepParams(GlobParams):
    pattern: str = Field(default="*", min_length=1, max_length=256, description="Optional file glob")
    query: str = Field(min_length=1, max_length=512, description="Literal text to find")
    ignore_case: bool = False


class Glob(Tool):
    name = "glob"
    description = "Find project files recursively by filename or path pattern. Prefer this over Bash find or shell globs."
    params = GlobParams

    def __init__(self, root, limit):
        self.root = root
        self.limit = limit

    async def run(self, args):
        return await asyncio.to_thread(self.search, args)

    def search(self, args):
        folder = "" if args.path == "." else args.path.removeprefix("./").rstrip("/")
        if args.path.startswith("/") or not args.path or (folder and any(p in {"", ".", ".."} for p in folder.split("/"))):
            raise ValueError("Use a project-relative directory.")
        rules = ignore_patterns(self.root)
        if ignored(folder, rules):
            raise ValueError("Path excluded by .sadhanignore.")
        folders = deque([folder])
        lines = []
        scanned = size = read = 0
        needle = args.query.casefold() if isinstance(args, GrepParams) and args.ignore_case else getattr(args, "query", None)
        partial = "Search limit reached. Narrow path or pattern."
        while folders:
            folder = folders.popleft()
            prefix = folder + "/" if folder else ""
            with open_parent(self.root, prefix + "entry") as (fd, _), os.scandir(fd) as entries:
                for entry in entries:
                    scanned += 1
                    if scanned > 20000 or read > 16 * 1024 * 1024:
                        return "\n".join([*lines, partial])
                    name = entry.name
                    path = prefix + name
                    if name in SKIP or not name.isprintable() or ignored(path, rules):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        folders.append(path)
                        continue
                    pattern = args.pattern
                    candidate = path if "/" in pattern else name
                    if not (fnmatchcase(candidate, pattern) or fnmatchcase(candidate, pattern.replace("**/", ""))):
                        continue
                    if not entry.is_file(follow_symlinks=False) or entry.stat(follow_symlinks=False).st_nlink != 1:
                        continue
                    if needle is None:
                        matches = [path]
                    else:
                        try:
                            text, info = read_text(fd, name)
                        except (OSError, ValueError):
                            continue
                        read += info.st_size
                        matches = (f"{path}:{i}: {line[:400]}" for i, line in enumerate(text.splitlines(), 1)
                                   if needle in (line.casefold() if args.ignore_case else line))
                    for match in matches:
                        size += len(match) + 1
                        if len(lines) >= args.limit or size > self.limit:
                            return "\n".join([*lines, partial])
                        lines.append(match)
        return "\n".join(lines) or "No matches."


class Grep(Glob):
    name = "grep"
    description = "Search project text for a literal query. Returns file:line: excerpt. Prefer over Bash grep or rg."
    params = GrepParams
