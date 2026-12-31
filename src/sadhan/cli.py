import sys
import warnings
from getpass import GetPassWarning, getpass

from rich.console import Console
from rich.text import Text

from .credentials import ProviderKeys
from .event import (
    ContextCompacted,
    CostReported,
    ErrorOccurred,
    Event,
    GaugeReported,
    ImagesSkipped,
    MessageCommitted,
    ModelChanged,
    ModelsListed,
    ProjectPluginsSkipped,
    RunFinished,
    SessionOpened,
    SessionRenamed,
    SessionSaveFailed,
    SessionsListed,
    SkillInvoked,
    SkillsListed,
    StepStarted,
    TextDelta,
    TokenUsageReported,
    ToolFinished,
    ToolStarted,
    WebToolsChanged,
)
from .images import preview
from .modalities import UNKNOWN, icons, model_line
from .terminal import plain


class CliRenderer:
    def __init__(self) -> None:
        self._mid_line = False

    def handle(self, event: Event) -> None:
        if not isinstance(event, TextDelta) and self._mid_line:
            print()
            self._mid_line = False

        if isinstance(event, TextDelta):
            print(plain(event.delta), end="", flush=True)
            self._mid_line = True
        elif isinstance(event, ToolStarted):
            print(plain(f"Tool Invoked: {event.call.name}"))
        elif isinstance(event, ToolFinished):
            if event.result.is_error:
                print(plain(f"Tool failed: {event.result.content}"))
            else:
                print(plain(f"Tool Result: {event.result.content}"))
        elif isinstance(event, ImagesSkipped):
            print(event.reason)
        elif isinstance(event, MessageCommitted) and event.message.role == "assistant" and event.message.images:
            console = Console()
            for image in event.message.images:
                console.print(preview(image, min(64, console.width)))
        elif isinstance(event, StepStarted):
            print(f"Step {event.step} started.")
        elif isinstance(event, RunFinished):
            if event.status != "done":
                print(f"Run {event.status}.")
        elif isinstance(event, ErrorOccurred):
            print(plain(f"Error: {event.error}"))
        elif isinstance(event, ProjectPluginsSkipped):
            print("Project Python plugins skipped. Start Sadhan with --allow-project-plugins to load them if you trust this project.")
        elif isinstance(event, SessionsListed):
            if event.resume and not event.titles:
                print("No saved sessions in this project.")
                return
            for name, title in event.titles.items():
                print(plain(f"{'*' if name == event.active else ' '} {name}  {title}"))
            print("Use /sessions open ID or /sessions rename ID NEW TITLE.")
        elif isinstance(event, SessionSaveFailed):
            print(plain(event.warning), file=sys.stderr, flush=True)
        elif isinstance(event, SessionOpened):
            print(plain(f"Opened {event.name} ({len(event.messages)} messages) · Session {event.cost_summary}"))
        elif isinstance(event, SessionRenamed):
            print(plain(f"Renamed {event.name} to {event.title}"))
        elif isinstance(event, ModelsListed):
            print(plain(event.source))
            print("   ".join(f"{glyph} {name}" for name, glyph in icons().items()))
            width = max((Text(name).cell_len for name in event.models), default=20) + 41
            print(model_line("Model", UNKNOWN, width, header=True).plain + "   Effort")
            for model, levels in event.models.items():
                row = model_line(model, event.modalities.get(model, UNKNOWN), width, marker="*" if model == event.active else " ")
                print(plain(f"{row.plain}   {' / '.join(levels)}"))
            print("Use /models MODEL [EFFORT] to switch.")
            if event.web_enabled:
                print("Use /models tinyfish to configure web search and fetch.")
        elif isinstance(event, WebToolsChanged):
            print(event.message)
        elif isinstance(event, ModelChanged):
            print(plain(f"Model: {event.model} · effort {event.effort}"))
        elif isinstance(event, SkillsListed):
            print(plain("\n".join(f"/{name}" for name in event.names) or "No project skills installed."))
        elif isinstance(event, SkillInvoked):
            print(plain(f"Using skill /{event.name}"))
        elif isinstance(event, CostReported):
            print(f"Run {event.summary}")
        elif isinstance(event, TokenUsageReported):
            print(
                f"Tokens IN:{event.prompt_tokens} / OUT: {event.completion_tokens} | "
                f"Total Tokens IN:{event.total_prompt_tokens} / OUT: {event.total_completion_tokens}"
            )
        elif isinstance(event, GaugeReported):
            if event.context_tokens * 2 >= event.context_window:
                print(f"[context {event.context_tokens:,} / {event.context_window:,} tokens]")
        elif isinstance(event, ContextCompacted):
            kind = "truncated" if event.fallback else "summarized"
            print(f"[context {kind}: {event.before_tokens:,} -> {event.after_tokens:,} tokens, {event.replaced_messages} messages replaced]")


def choose_model_key(model, route, base, session_keys):
    keys = ProviderKeys(route, base, session_keys)
    choices, warning = keys.choices()
    print(plain(f"{model} · Credentials for {route} · {keys.destination}"))
    if warning:
        print(plain(warning))
    for index, (kind, name) in enumerate(choices, 1):
        label = name if kind in ("default", "new") else f"{kind} · {name}"
        print(plain(f"{index}. {label}"))
    try:
        answer = input("Choose a number, or press Enter to cancel: ").strip()
        if not answer:
            return None
        if not answer.isascii() or not answer.isdecimal() or not 1 <= int(answer) <= len(choices):
            raise ValueError("Choose a listed credential.")
        kind, name = choices[int(answer) - 1]
        if kind != "new":
            return keys.select(kind, name)
        name = input("Key name: ").strip()
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            value = getpass("API key (hidden): ").strip()
        persist = not warning and input("Save in desktop keyring under this name? [y/N] ").lower() == "y"
        return keys.add(name, value, persist)
    except (KeyboardInterrupt, EOFError):
        return None
    except GetPassWarning:
        raise ValueError("Hidden input is unavailable in this terminal.") from None
