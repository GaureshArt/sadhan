import json
import logging
import secrets
from datetime import UTC, datetime
from pathlib import Path

from .event import Event, MessageCommitted

logger = logging.getLogger(__name__)


def new_session_name() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    tag = secrets.token_hex(3)
    return f"{stamp}-{tag}"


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
