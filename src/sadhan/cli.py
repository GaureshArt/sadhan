from .event import (
    ContextCompacted,
    ErrorOccurred,
    Event,
    GaugeReported,
    ModelChanged,
    ModelsListed,
    ProjectPluginsSkipped,
    RunFinished,
    SessionOpened,
    SessionRenamed,
    SessionsListed,
    SkillInvoked,
    SkillsListed,
    StepStarted,
    TextDelta,
    TokenUsageReported,
    ToolFinished,
    ToolStarted,
)


class CliRenderer:
    def __init__(self) -> None:
        self._mid_line = False

    def handle(self, event: Event) -> None:
        if not isinstance(event, TextDelta) and self._mid_line:
            print()
            self._mid_line = False

        if isinstance(event, TextDelta):
            print(event.delta, end="", flush=True)
            self._mid_line = True
        elif isinstance(event, ToolStarted):
            print(f"Tool Invoked: {event.call.name}")
        elif isinstance(event, ToolFinished):
            if event.result.is_error:
                print(f"Tool failed: {event.result.content}")
            else:
                print(f"Tool Result: {event.result.content}")
        elif isinstance(event, StepStarted):
            print(f"Step {event.step} started.")
        elif isinstance(event, RunFinished):
            if event.status != "done":
                print(f"Run {event.status}.")
        elif isinstance(event, ErrorOccurred):
            print(f"Error: {event.error}")
        elif isinstance(event, ProjectPluginsSkipped):
            print("Project Python plugins skipped. Start Sadhan with --allow-project-plugins to load them if you trust this project.")
        elif isinstance(event, SessionsListed):
            if event.resume and not event.titles:
                print("No saved sessions in this project.")
                return
            for name, title in event.titles.items():
                print(f"{'*' if name == event.active else ' '} {name}  {title}")
            print("Use /sessions open ID or /sessions rename ID NEW TITLE.")
        elif isinstance(event, SessionOpened):
            print(f"Opened {event.name} ({len(event.messages)} messages)")
        elif isinstance(event, SessionRenamed):
            print(f"Renamed {event.name} to {event.title}")
        elif isinstance(event, ModelsListed):
            print(event.source)
            for model, levels in event.models.items():
                print(f"{'*' if model == event.active else ' '} {model}   {' / '.join(levels)}")
            print("Use /models MODEL [EFFORT] to switch.")
        elif isinstance(event, ModelChanged):
            print(f"Model: {event.model} · effort {event.effort}")
        elif isinstance(event, SkillsListed):
            print("\n".join(f"/{name}" for name in event.names) or "No project skills installed.")
        elif isinstance(event, SkillInvoked):
            print(f"Using skill /{event.name}")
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
