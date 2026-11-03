import json
import logging
import secrets
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from .event import Event, MessageCommitted
from .messages import Message

logger = logging.getLogger(__name__)


def new_session_name() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    tag = secrets.token_hex(3)
    return f"{stamp}-{tag}"


def load_messages(path: Path) -> list[Message]:
    messages: list[Message] = []
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                message = record["message"]
                messages.append(Message.model_validate(message))
            except (json.JSONDecodeError, ValidationError, KeyError):
                logger.warning("%s line  %d unreadable, skipping", path.name, i)
    return messages


def latest_session_name(session_dir: Path) -> str:
    files = sorted(session_dir.glob("*.jsonl"))
    if not files:
        raise FileNotFoundError(f"No sessions found in {session_dir}")
    return files[-1].stem


class SessionRecorder:
    def __init__(self, sessions_dir: Path, name: str | None = None) -> None:
        self.sessions_dir = Path(sessions_dir)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.name = name or new_session_name()
        self.path = self.sessions_dir / f"{self.name}.jsonl"
        self._failed = False

    def handle(self, event: Event) -> None:
        if not isinstance(event, MessageCommitted) or self._failed:
            return
        record = {
            "v": 1,
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "message": event.message.model_dump(mode="json"),
        }
        try:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            self._failed = True
            logger.exception("Session write failed; recording disabled: %s", self.path)
