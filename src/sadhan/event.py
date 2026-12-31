import logging
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .messages import Message, ToolResultBlock, ToolUseBlock
from .modalities import ModelIO

logger = logging.getLogger(__name__)


class Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    agent_id: str = "main"


class StepStarted(Event):
    type: Literal["step_started"] = "step_started"
    step: int = Field(ge=0)


class ToolStarted(Event):
    type: Literal["tool_started"] = "tool_started"
    call: ToolUseBlock


class ToolFinished(Event):
    type: Literal["tool_finished"] = "tool_finished"
    call: ToolUseBlock
    result: ToolResultBlock


class RunFinished(Event):
    type: Literal["run_finished"] = "run_finished"
    status: Literal["done", "error", "cancelled"]
    message: Message | None = None


class ErrorOccurred(Event):
    type: Literal["error_occurred"] = "error_occurred"
    error: str = Field(..., min_length=1)


class ImagesSkipped(Event):
    type: Literal["images_skipped"] = "images_skipped"
    reason: str = "Image input isn't supported or confirmed for this model. Images skipped. Use /models to switch."


class ProjectPluginsSkipped(Event):
    type: Literal["project_plugins_skipped"] = "project_plugins_skipped"


class SessionsListed(Event):
    type: Literal["sessions_listed"] = "sessions_listed"
    resume: bool = False
    titles: dict[str, str]
    active: str


class SessionOpened(Event):
    type: Literal["session_opened"] = "session_opened"
    cost_summary: str = ""
    name: str
    messages: list[Message]


class SessionSaveFailed(Event):
    type: Literal["session_save_failed"] = "session_save_failed"
    name: str
    reason: str

    @property
    def warning(self) -> str:
        return f"Session {self.name} isn’t saving ({self.reason}). Copy unsaved messages before switching sessions or quitting."


class SessionRenamed(Event):
    type: Literal["session_renamed"] = "session_renamed"
    name: str
    title: str


class SkillsListed(Event):
    type: Literal["skills_listed"] = "skills_listed"
    names: tuple[str, ...]


class SkillInvoked(Event):
    type: Literal["skill_invoked"] = "skill_invoked"
    name: str


class ModelsListed(Event):
    type: Literal["models_listed"] = "models_listed"
    models: dict[str, list[str]]
    modalities: dict[str, ModelIO] = Field(default_factory=dict)
    active: str
    effort: str
    source: str
    context_window: int | None = None
    max_output_tokens: int | None = None
    saved_outputs: dict[str, int] = Field(default_factory=dict)
    defaults: tuple[int | None, int | None] = (None, None)
    web_enabled: bool = True


class WebToolsChanged(Event):
    enabled: bool

    @property
    def message(self) -> str:
        return "TinyFish web search and fetch enabled." if self.enabled else "TinyFish web tools disabled for this session."


class ModelChanged(Event):
    type: Literal["model_changed"] = "model_changed"
    model: str
    effort: str


class ReasoningDelta(Event):
    type: Literal["reasoning_delta"] = "reasoning_delta"
    delta: str


class TextDelta(Event):
    type: Literal["text_delta"] = "text_delta"
    delta: str


class MessageCommitted(Event):
    original_prompt: str | None = None
    steering: bool = False
    type: Literal["message_committed"] = "message_committed"
    message: Message


class TokenUsageReported(Event):
    type: Literal["token_usage_reported"] = "token_usage_reported"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0


class CostReported(Event):
    type: Literal["cost_reported"] = "cost_reported"
    spent: float
    limit: float | None
    estimated: bool
    incomplete: bool

    @property
    def summary(self) -> str:
        if self.incomplete and not self.spent:
            return "cost unknown"
        amount = f"${self.spent:.6g}"
        if self.estimated:
            amount = "~" + amount
        if self.incomplete:
            return f"known cost {amount} (partial)"
        if self.limit is None:
            return f"cost {amount}"
        return f"cost {amount}/${self.limit:g} (${max(0, self.limit - self.spent):.6g} left)"


class GaugeReported(Event):
    type: Literal["gauge_reported"] = "gauge_reported"
    context_tokens: int = 0
    context_window: int = 0


class ContextCompacted(Event):
    type: Literal["context_compacted"] = "context_compacted"
    before_tokens: int = 0
    after_tokens: int = 0
    replaced_messages: int = 0
    fallback: bool = False


Handler = Callable[[Event], None]


class EventBus:
    def __init__(self) -> None:
        self.handlers: list[Handler] = []

    def subscribe(self, handler: Handler) -> Callable[[], None]:
        self.handlers.append(handler)

        def unsubscribe() -> None:
            if handler in self.handlers:
                self.handlers.remove(handler)

        return unsubscribe

    def emit(self, event: Event) -> None:
        for handler in list(self.handlers):
            try:
                handler(event)
            except Exception:
                logger.exception("Event handler failed")
