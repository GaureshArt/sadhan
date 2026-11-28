import os
import re
import stat
from contextlib import ExitStack, contextmanager
from pathlib import Path

MAX_SKILL_BYTES = 16 * 1024
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


def _valid_name(name: str) -> bool:
    return name != "skills" and NAME.fullmatch(name) is not None


@contextmanager
def _skill_directory(root: Path, *parts: str):
    with ExitStack() as stack:
        fd = os.open(root, DIR_FLAGS)
        stack.callback(os.close, fd)
        for part in (".sadhan", "skills", *parts):
            fd = os.open(part, DIR_FLAGS, dir_fd=fd)
            stack.callback(os.close, fd)
        yield fd


def list_skills(root: Path) -> list[str]:
    names = []
    try:
        with _skill_directory(root) as directory:
            for name in os.listdir(directory):
                if not _valid_name(name):
                    continue
                try:
                    child = os.open(name, DIR_FLAGS, dir_fd=directory)
                    try:
                        info = os.stat("SKILL.md", dir_fd=child, follow_symlinks=False)
                    finally:
                        os.close(child)
                except (FileNotFoundError, NotADirectoryError, PermissionError):
                    continue
                if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    names.append(name)
    except FileNotFoundError:
        return []
    return sorted(names)


def load_skill(root: Path, name: str) -> str:
    if not _valid_name(name):
        raise ValueError("Invalid skill name. Use /skills to list project skills.")
    try:
        with _skill_directory(root, name) as directory:
            fd = os.open("SKILL.md", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError("SKILL.md must be a regular file with a single hard link.")
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    data = stream.read(MAX_SKILL_BYTES + 1)
            finally:
                os.close(fd)
    except FileNotFoundError:
        raise ValueError(f"Unknown skill /{name}. Use /skills to list project skills.") from None

    if len(data) > MAX_SKILL_BYTES:
        raise ValueError("SKILL.md exceeds the 16 KiB limit.")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("SKILL.md must contain valid UTF-8 text.") from None
    if not text.strip() or "\0" in text:
        raise ValueError("SKILL.md must contain nonempty text without NUL bytes.")
    return text
