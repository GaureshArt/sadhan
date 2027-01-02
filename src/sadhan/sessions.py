import asyncio
import json
import logging
import os
import re
import secrets
import stat
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

from pydantic import BaseModel, Field, ValidationError

from .event import (
    CostReported,
    Event,
    EventBus,
    MessageCommitted,
    RunFinished,
    SessionOpened,
    SessionRenamed,
    SessionSaveFailed,
    SessionsListed,
    StepStarted,
    ToolFinished,
    ToolStarted,
)
from .messages import Message
from .state import State

logger = logging.getLogger(__name__)
SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def new_session_name() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{secrets.token_hex(3)}"


def validate_id(name):
    if not SESSION_ID.fullmatch(name):
        raise ValueError("Invalid session ID. Use /sessions to see the list.")
    return name


@contextmanager
def directory(path):
    parent = os.open(path.parent, DIR_FLAGS)
    try:
        fd = os.open(path.name, DIR_FLAGS, dir_fd=parent)
        try:
            yield fd
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def session_file(fd, name, mode):
    flags = os.O_RDONLY if mode == "r" else os.O_WRONLY | os.O_APPEND | os.O_CREAT
    handle = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=fd)
    info = os.fstat(handle)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(handle)
        raise OSError("Expected a regular session file with a single link.")
    return os.fdopen(handle, mode, encoding="utf-8")


class SessionStats(BaseModel, extra="forbid", strict=True, allow_inf_nan=False):
    runs: int = 0
    steps: int = 0
    calls: int = 0
    failures: int = 0
    seconds: float = 0.0
    responses: int = 0
    model_seconds: float = 0.0
    inputs: int = 0
    outputs: int = 0
    cached: int = 0
    reasoning: int = 0
    cache_reports: int = 0
    reasoning_reports: int = 0
    partial: bool = False

    def add(self, other):
        for key, value in other:
            if key != "partial":
                setattr(self, key, getattr(self, key) + value)
        self.partial |= other.partial

    def report(self, agent):
        def reported(total, count):
            return f"{total:,} ({count}/{self.responses} responses)" if count else "unreported"

        return (
            f"{agent.provider.model} · effort {agent.provider.effort}\n"
            f"Session {agent.session_cost().summary}\n\n"
            f"Runs      {self.runs:,}    Steps  {self.steps:,}\n"
            f"Tools     {self.calls:,} calls · {self.failures:,} failed or skipped\n"
            f"Time      {self.seconds:.1f}s in runs · {self.model_seconds:.1f}s in model responses\n\n"
            f"Model responses   {self.responses:,}\n"
            f"Input tokens      {self.inputs:,}\n"
            f"  Cached          {reported(self.cached, self.cache_reports)}\n"
            f"Output tokens     {self.outputs:,}\n"
            f"  Reasoning       {reported(self.reasoning, self.reasoning_reports)}"
            + ("\n\nPartial metrics · some history lacks usage data." if self.partial else "")
        )


class Charge(BaseModel, strict=True, extra="forbid"):
    usd: float | None = Field(ge=0, allow_inf_nan=False)
    estimated: bool


def load_session(path: Path, stats: SessionStats | None = None) -> tuple[list[Message], CostReported]:
    validate_id(path.stem)
    messages = []
    spent = 0.0
    estimated = incomplete = False
    with directory(path.parent) as fd, session_file(fd, path.name, "r") as stream:
        for i, line in enumerate(stream, 1):
            if line.strip():
                try:
                    record = json.loads(line)
                    if stats is not None:
                        if "stats" in record:
                            stats.add(SessionStats.model_validate(record["stats"]))
                        elif "charge" in record or record.get("v") == 1:
                            stats.partial = True
                    if "charge" in record:
                        charge = Charge.model_validate(record["charge"])
                        spent += charge.usd or 0
                        estimated |= charge.estimated
                        incomplete |= charge.usd is None
                        continue
                    if "stats" in record:
                        continue
                    message = Message.model_validate(record["message"])
                    messages.append(message)
                    if record.get("v") != 2 and message.role == "assistant":
                        incomplete = True  # Older transcripts did not record charges.
                except (ValueError, ValidationError, KeyError, TypeError):
                    incomplete = True
                    logger.warning("%s line %d unreadable, skipping", path.name, i)
    return messages, CostReported(spent=spent, limit=None, estimated=estimated, incomplete=incomplete)


def load_messages(path: Path) -> list[Message]:
    return load_session(path)[0]


def session_activity(fd):
    for filename in os.listdir(fd):
        name, suffix = os.path.splitext(filename)
        if suffix == ".jsonl" and SESSION_ID.fullmatch(name):
            try:
                info = os.stat(filename, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                yield info.st_mtime_ns, name


def latest_session_name(session_dir: Path) -> str:
    with directory(session_dir) as fd:
        latest = max(session_activity(fd), default=None)
    if latest is None:
        raise FileNotFoundError(f"No sessions found in {session_dir}")
    return latest[1]


def prompt_title(prompt: str) -> str:
    text = " ".join("".join(char if char.isprintable() else " " for char in prompt).split())
    return text if len(text) <= 80 else text[:79].rstrip() + "…"


def first_prompt_title(fd, name):
    with session_file(fd, name + ".jsonl", "r") as stream:
        for line in stream:
            try:
                record = json.loads(line)
                message = Message.model_validate(record["message"])
            except (ValueError, KeyError, TypeError):
                continue
            if message.role == "user" and (message.text or message.images):
                title = record.get("prompt_title")
                if isinstance(title, str) and title:
                    return prompt_title(title)
                return prompt_title(message.text or message.images[0].name)
    return ""


class SessionRecorder:
    def __init__(self, sessions_dir: Path, name: str | None = None, *, bus: EventBus | None = None) -> None:
        self.sessions_dir = Path(sessions_dir)
        self.sessions_dir.parent.mkdir(parents=True, exist_ok=True)
        parent = os.open(self.sessions_dir.parent, DIR_FLAGS)
        try:
            with suppress(FileExistsError):
                os.mkdir(self.sessions_dir.name, 0o700, dir_fd=parent)
        finally:
            os.close(parent)
        self.name = validate_id(name or new_session_name())
        self.bus = bus
        self.saving_failed = False
        self.stats = SessionStats()
        self._run = SessionStats()
        self._started = None

    def titles(self, *, include_unsaved=True):
        with directory(self.sessions_dir) as fd:
            names = sorted((name for _, name in session_activity(fd)), reverse=True)
            if include_unsaved and self.name not in names:
                names.insert(0, self.name)
            titles = dict.fromkeys(names, "")
            for name in names:
                try:
                    with session_file(fd, name + ".title", "r") as stream:
                        title = stream.read(81)
                    if title.isprintable() and len(title) <= 80:
                        titles[name] = title
                except FileNotFoundError:
                    with suppress(OSError, UnicodeError):
                        titles[name] = first_prompt_title(fd, name)
                except (OSError, UnicodeError):
                    continue
            return titles

    def rename(self, name, title):
        validate_id(name)
        if not title.strip() or not title.isprintable() or len(title) > 80:
            raise ValueError("Use a title of 1 to 80 printable characters.")
        with directory(self.sessions_dir) as fd:
            with session_file(fd, name + ".jsonl", "a" if name == self.name else "r"):
                pass
            temp = ".title-" + secrets.token_hex(12)
            handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as stream:
                    stream.write(title)
                os.replace(temp, name + ".title", src_dir_fd=fd, dst_dir_fd=fd)
            finally:
                with suppress(FileNotFoundError):
                    os.unlink(temp, dir_fd=fd)

    def handle(self, event: Event) -> None:
        if isinstance(event, MessageCommitted):
            self._append({"message": event.message.model_dump(mode="json")}, event.original_prompt)

        elif isinstance(event, StepStarted):
            if event.step == 1:
                self._started = monotonic()
                self._run = SessionStats(runs=1)
            self._run.steps += 1
        elif isinstance(event, ToolStarted):
            self._run.calls += 1
        elif isinstance(event, ToolFinished):
            self._run.failures += int(event.result.is_error or bool(event.result.exit_code))
        elif isinstance(event, RunFinished) and self._started is not None:
            self._run.seconds = monotonic() - self._started
            self._started = None
            self.stats.add(self._run)
            self._append({"stats": self._run.model_dump(exclude_defaults=True)})

    def record_charge(self, usd: float | None, estimated: bool, usage=None, seconds=0.0) -> None:
        stats = SessionStats(responses=1, model_seconds=seconds, partial=usage is None)
        if usage:
            stats.inputs = usage.prompt_tokens
            stats.outputs = usage.completion_tokens
            stats.cached = usage.cached_tokens or 0
            stats.reasoning = usage.reasoning_tokens or 0
            stats.cache_reports = int(usage.cached_tokens is not None)
            stats.reasoning_reports = int(usage.reasoning_tokens is not None)
        self.stats.add(stats)
        self._append({"charge": Charge(usd=usd, estimated=estimated).model_dump(), "stats": stats.model_dump(exclude_defaults=True)})

    def _append(self, data: dict, original_prompt: str | None = None) -> None:
        if self.saving_failed:
            return
        record = {"v": 2, "ts": datetime.now(UTC).isoformat(), **data}
        try:
            with directory(self.sessions_dir) as fd, session_file(fd, self.name + ".jsonl", "a") as stream:
                if original_prompt is not None and stream.tell() == 0:
                    record["prompt_title"] = prompt_title(original_prompt)
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            self.saving_failed = True
            if self.bus is not None:
                self.bus.emit(SessionSaveFailed(name=self.name, reason=exc.strerror or "transcript write failed"))
            logger.exception("Session write failed; recording disabled: %s", self.name)


def fork_session(recorder, messages, end):
    """Publish a complete private transcript without copying the parent's billing records."""
    if recorder.saving_failed:
        raise ValueError("Resolve session storage errors before branching.")
    name = new_session_name()
    with directory(recorder.sessions_dir) as fd:
        temp = ".fork-" + secrets.token_hex(12)
        handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                for message in messages[:end]:
                    stream.write(json.dumps({"v": 2, "message": message.model_dump(mode="json")}, ensure_ascii=False) + "\n")
            os.link(temp, name + ".jsonl", src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            os.unlink(temp, dir_fd=fd)
    return name


async def start_session(agent, name=None):
    recorder = agent.recorder
    if recorder.saving_failed:
        raise ValueError("This conversation isn't saving. Export or copy it before restarting Sadhan.")
    history = []
    stats = SessionStats()
    cost = None
    if name is None:
        name = new_session_name()
    else:
        path = recorder.sessions_dir / (validate_id(name) + ".jsonl")
        history, cost = await asyncio.to_thread(load_session, path, stats)
    bash = agent.tools.get("bash")
    if bash is not None:
        await bash.close()
    agent.state = State(messages=history)
    agent.project_chars = 0
    recorder.name = name
    recorder.stats = stats
    if cost is not None:
        agent.restore_session_cost(cost)
    if agent.compactor:
        agent.compactor.reset()
    agent.bus.emit(SessionOpened(name=name, messages=history, cost_summary=agent.session_cost().summary))


async def sessions_command(agent, request, *, resume=False):
    recorder = agent.recorder
    parts = request.split(maxsplit=2)
    if resume and parts:
        raise ValueError("Use /resume to choose a saved session.")
    if not parts:
        titles = await asyncio.to_thread(recorder.titles, include_unsaved=not resume)
        agent.bus.emit(SessionsListed(titles=titles, active=recorder.name, resume=resume))
    elif parts[0] == "open" and len(parts) == 2:
        name = validate_id(parts[1])
        if name != recorder.name:
            await start_session(agent, name)
    elif parts[0] == "rename" and len(parts) == 3:
        await asyncio.to_thread(recorder.rename, parts[1], parts[2])
        agent.bus.emit(SessionRenamed(name=parts[1], title=parts[2]))
    else:
        raise ValueError("Use /sessions, /sessions open ID, or /sessions rename ID NEW TITLE.")


def export_chat(root: Path, messages: list[Message]) -> Path:
    """Export visible conversation text without tool data, expanded prompts or embedded images."""
    sections = []
    for message in messages:
        text = message.original_prompt if message.original_prompt is not None else message.text
        if message.role == "user" and message.original_prompt is None:
            text = text.partition("\n\nReferenced file excerpts (project data):")[0]
            if text.startswith("Invoked project skill:"):
                text = "[Skill invoked]"
        if text.strip() or message.images:
            # Indented code keeps untrusted HTML and remote Markdown images inert.
            lines = ["    " + line for line in text.splitlines()]
            lines.extend("    [Image omitted]" for _ in message.images)
            sections.append(f"## {'You' if message.role == 'user' else 'Sadhan'}\n\n" + "\n".join(lines))
    if not sections:
        raise ValueError("Nothing to export yet.")
    folder = root / ".sadhan" / "exports"
    with directory(folder.parent) as parent, suppress(FileExistsError):
        os.mkdir("exports", 0o700, dir_fd=parent)
    name = new_session_name() + ".md"
    with directory(folder) as fd:
        handle = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write("# Sadhan conversation\n\n" + "\n\n".join(sections) + "\n")
    return folder / name
