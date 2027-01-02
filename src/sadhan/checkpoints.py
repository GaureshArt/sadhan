"""Private, bounded undo stack per checkout and session."""

import fcntl
import os
import secrets
from contextlib import suppress
from hashlib import sha256
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from .changes import Change, TurnChanges
from .sessions import directory, session_file
from .tools.files import DIR_FLAGS

LIMIT = 5
MAX_BYTES = 32 * 1024 * 1024
STACK = TypeAdapter(list[dict[str, Change]])


def check_private(fd):
    info = os.fstat(fd)
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Checkpoint directory must be private.")


class Checkpoints:
    def __init__(self, root, session):
        self.folder = Path.home() / ".sadhan" / "checkpoints"
        self.name = sha256(os.fsencode(root) + b"\0" + session.encode()).hexdigest() + ".json"
        self.stamp = None

    def load(self):
        try:
            with directory(self.folder) as fd:
                check_private(fd)
                with session_file(fd, self.name, "r") as stream:
                    info = os.fstat(stream.fileno())
                    if info.st_size > MAX_BYTES or info.st_uid != os.getuid() or info.st_mode & 0o077:
                        raise ValueError("Unsafe checkpoint file.")
                    data = stream.read(MAX_BYTES + 1)
                    self.stamp = (info.st_ino, info.st_ctime_ns)
        except FileNotFoundError:
            self.stamp = None
            return []
        try:
            entries = STACK.validate_json(data, strict=True)
        except ValidationError:
            raise ValueError("Invalid checkpoint data.") from None
        if len(entries) > LIMIT:
            raise ValueError("Invalid checkpoint count.")
        turns = []
        for files in entries:
            turn = TurnChanges()
            turn.files = files
            turns.append(turn)
        return turns

    def save(self, turns):
        entries = [t.files for t in turns[:LIMIT]]
        while len(data := STACK.dump_json(entries)) > MAX_BYTES:
            if len(entries) == 1:
                raise ValueError("Checkpoint too large.")
            entries.pop()
        self.folder.parent.mkdir(mode=0o700, exist_ok=True)
        parent = os.open(self.folder.parent, DIR_FLAGS)
        try:
            with suppress(FileExistsError):
                os.mkdir(self.folder.name, 0o700, dir_fd=parent)
        finally:
            os.close(parent)
        with directory(self.folder) as fd:
            check_private(fd)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            temp = ".tmp-" + secrets.token_hex(12)
            handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
            try:
                with os.fdopen(handle, "wb") as stream:
                    stream.write(data)
                current = None
                with suppress(FileNotFoundError):
                    info = os.stat(self.name, dir_fd=fd, follow_symlinks=False)
                    current = (info.st_ino, info.st_ctime_ns)
                if current != self.stamp:
                    raise ValueError("Checkpoint history changed in another session.")
                os.replace(temp, self.name, src_dir_fd=fd, dst_dir_fd=fd)
                info = os.stat(self.name, dir_fd=fd, follow_symlinks=False)
                self.stamp = (info.st_ino, info.st_ctime_ns)
            finally:
                with suppress(FileNotFoundError):
                    os.unlink(temp, dir_fd=fd)

    def push(self, turn):
        self.save([turn, *self.load()])
