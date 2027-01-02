import asyncio
import errno
import os
import secrets
import stat
from contextlib import ExitStack, contextmanager, suppress
from fnmatch import fnmatchcase
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ..plugins import PluginHost
from .base import Tool

MAX_BYTES = 256 * 1024
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
PROTECTED = {".git", ".sadhan"}


class FileParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(
        min_length=1,
        description="Prefer project-relative paths like src/main.py. Stay under the project root. No .. or symlinks.",
    )


class ReadParams(FileParams):
    start_line: int | None = Field(None, ge=1, description="First line, inclusive. Do not combine lines with character offsets.")
    end_line: int | None = Field(None, ge=1, description="Last line, inclusive.")
    line_numbers: bool = False
    offset: int = Field(default=0, ge=0, description="Character offset. Start at 0, then use next_offset.")


class WriteParams(FileParams):
    content: str = Field(max_length=MAX_BYTES, description="Complete text for the new file.")


class EditParams(FileParams):
    old_text: str = Field(min_length=1, max_length=MAX_BYTES, description="Exact text that occurs once.")
    new_text: str = Field(max_length=MAX_BYTES, description="Replacement text. Use an empty string to delete the match.")


@contextmanager
def open_parent(root: Path, path: str):
    parts = path.split("/")
    if any(part in {"", ".", ".."} for part in parts) or "\0" in path:
        raise ValueError("Use a project-relative path such as src/main.py.")
    if any(part in PROTECTED for part in parts):
        raise ValueError("The .git and .sadhan directories are protected.")

    with ExitStack() as stack:
        directory = os.open(root, DIR_FLAGS)
        stack.callback(os.close, directory)
        for part in parts[:-1]:
            directory = os.open(part, DIR_FLAGS, dir_fd=directory)
            stack.callback(os.close, directory)
        yield directory, parts[-1]


def read_text(directory: int, name: str, *, max_bytes: int = MAX_BYTES) -> tuple[str, os.stat_result]:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Choose a regular file with a single hard link.")
        if info.st_size > max_bytes:
            raise ValueError(f"File exceeds the {max_bytes}-byte limit.")
        data = stream.read(max_bytes + 1)

    if len(data) > max_bytes:
        raise ValueError(f"File exceeds the {max_bytes}-byte limit.")
    if b"\0" in data:
        raise ValueError("File contains NUL bytes. Choose a UTF-8 text file.")
    try:
        return data.decode("utf-8"), info
    except UnicodeDecodeError:
        raise ValueError("File is not valid UTF-8.") from None


def ignore_patterns(root: Path) -> tuple[str, ...]:
    try:
        with open_parent(root, ".sadhanignore") as (directory, name):
            text, _ = read_text(directory, name, max_bytes=16384)
    except FileNotFoundError:
        return ()
    except (ValueError, OSError):
        raise ValueError("Cannot safely read .sadhanignore. File access stopped.") from None
    patterns = tuple(p.strip().strip("/") for p in text.splitlines() if p.strip() and not p.strip().startswith("#"))
    if len(patterns) > 128 or any(len(p) > 256 for p in patterns):
        raise ValueError("Use at most 128 ignore patterns of up to 256 characters each.")
    return patterns


def path_match(path: str, pattern: str, *, parents=False) -> bool:
    """A double star consumes zero or more path components, a single star never crosses a slash."""
    parts = path.split("/")
    if "/" not in pattern:
        return any(fnmatchcase(part, pattern) for part in parts) if parents else fnmatchcase(parts[-1], pattern)
    positions = {0}
    for token in pattern.split("/"):
        if token == "**":
            positions = range(min(positions), len(parts) + 1)
        else:
            positions = {i + 1 for i in positions if i < len(parts) and fnmatchcase(parts[i], token)}
        if not positions:
            return False
    return parents or len(parts) in positions


def ignored(path: str, patterns: tuple[str, ...]) -> bool:
    return any(path_match(path, pattern, parents=True) for pattern in patterns)


def check_path(root, path):
    if ignored(path, ignore_patterns(root)):
        raise ValueError("Path excluded by .sadhanignore.")


def version(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def save_text(directory: int, name: str, text: str, original: os.stat_result | None = None) -> None:
    data = text.encode("utf-8")
    if len(data) > MAX_BYTES or b"\0" in data:
        raise ValueError(f"Output must be UTF-8 text without NUL bytes, at most {MAX_BYTES} bytes.")

    temp = f".sadhan-tmp-{secrets.token_hex(16)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    
    fd = os.open(temp, flags, 0o666 if original is None else 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            if original is not None:
                os.fchmod(stream.fileno(), original.st_mode & 0o777)

        if original is None:
            os.link(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
        else:
            current = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if version(current) != version(original):
                raise ValueError("File changed during the edit. Read it again.")
            os.replace(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temp, dir_fd=directory)


class FileTool(Tool):
    def __init__(self, root: Path):
        self.root = root
        self.workspace = root
        self.on_change = None

    async def run(self, args):
        if self.on_change is None:
            return await asyncio.to_thread(self._run_sync, args)
        # Do not let a cancelled turn leave a write running against the next checkpoint.
        write = asyncio.create_task(asyncio.to_thread(self._run_sync, args))
        try:
            return await asyncio.shield(write)
        except asyncio.CancelledError:
            with suppress(Exception):
                await write
            raise

    def _run_sync(self, args):
        try:
            # Remove only the exact workspace prefix. Keep traversal and symlink checks in open_parent.
            path = args.path.removeprefix("./")
            if args.path.startswith("/"):
                prefix = str(self.workspace).rstrip("/") + "/"
                if not args.path.startswith(prefix):
                    raise ValueError("Path outside the project. Use a project-relative path such as src/main.py.")
                path = args.path[len(prefix):]
            check_path(self.root, path)
            if path == ".sadhanignore" and self.name != "read_file":
                raise ValueError("Only the user should change .sadhanignore.")
            with open_parent(self.root, path) as (directory, name):
                return self.execute(directory, name, args, path)
        except FileExistsError:
            raise ValueError("File already exists. Read it and use edit_file.") from None
        except FileNotFoundError:
            raise ValueError(f"File or parent directory does not exist: {args.path}") from None
        except PermissionError:
            raise ValueError(f"Permission denied: {args.path}") from None
        except OSError as exc:
            if exc.errno in {errno.ELOOP, errno.ENOTDIR}:
                raise ValueError("Use real directories for parent components. Symlinks are unsupported.") from None
            raise ValueError(f"{args.path}: {exc.strerror}") from None

    def execute(self, directory, name, args, path):
        raise NotImplementedError


class ReadFile(FileTool):
    name = "read_file"
    description = "Read UTF-8 by one-based line range or character offset. Follow next_line or next_offset for truncated pages."
    params = ReadParams

    def __init__(self, root: Path, page_chars: int):
        super().__init__(root)
        self.page_chars = page_chars

    def execute(self, directory, name, args, path):
        text, _ = read_text(directory, name)
        if args.start_line or args.end_line or args.line_numbers:
            start = args.start_line or 1
            if args.offset or (args.end_line and args.end_line < start):
                raise ValueError("Use either an offset or an ascending line range.")
            lines = text.splitlines(keepends=True)
            if start > max(1, len(lines)):
                raise ValueError(f"File has {len(lines)} lines.")
            result = []
            size = 0
            for number, line in enumerate(lines[start - 1:args.end_line], start):
                value = f"{number}: {line}" if args.line_numbers else line
                if size + len(value) > self.page_chars:
                    if not result:
                        raise ValueError("Line too long. Use character offsets instead.")
                    return f"next_line={number}\n" + "".join(result)
                result.append(value)
                size += len(value)
            return "next_line=end\n" + "".join(result)
        if args.offset > len(text):
            raise ValueError("Offset exceeds the file length. Start again at offset 0.")
        end = min(args.offset + self.page_chars, len(text))
        next_offset = str(end) if end < len(text) else "end"
        return f"next_offset={next_offset}\n{text[args.offset:end]}"


class WriteFile(FileTool):
    name = "write_file"
    description = "Create a new UTF-8 file at a project-relative path. Its parent must already exist. Fails if the file exists."
    params = WriteParams

    def execute(self, directory, name, args, path):
        save_text(directory, name, args.content)
        if self.on_change:
            self.on_change(path, None, args.content, None, os.stat(name, dir_fd=directory, follow_symlinks=False))
        return f"Created {args.path}"


class EditFile(FileTool):
    name = "edit_file"
    description = "Replace one exact match in an existing UTF-8 file. Read it first and include enough context for a unique match."
    params = EditParams

    def execute(self, directory, name, args, path):
        text, original = read_text(directory, name)
        start = text.find(args.old_text)
        if start < 0:
            raise ValueError("Exact text missing. Read the file again and check whitespace.")
        if text.find(args.old_text, start + 1) >= 0:
            raise ValueError("Multiple matches. Include more surrounding text.")
        if args.old_text == args.new_text:
            return f"Already identical: {args.path}"

        end = start + len(args.old_text)
        updated = text[:start] + args.new_text + text[end:]
        save_text(directory, name, updated, original)
        if self.on_change:
            self.on_change(path, text, updated, original, os.stat(name, dir_fd=directory, follow_symlinks=False))
        return f"Edited {args.path}"


def register(host: PluginHost, *, workspace: Path | None = None) -> None:
    from .search import Glob, Grep

    root = host.config.working_dir
    for search in (Glob, Grep):
        host.add_tool(search(root, host.config.max_output_chars))
    for tool in (ReadFile(root, page_chars=host.config.max_output_chars - 32), EditFile(root), WriteFile(root)):
        tool.workspace = workspace or root
        host.add_tool(tool)
