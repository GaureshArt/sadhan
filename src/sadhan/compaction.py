import logging

import litellm

from .config import Config
from .event import EventBus, GaugeReported
from .messages import Message

logger = logging.getLogger(__name__)


def resolve_context_window(config: Config) -> int | None:
    if config.context_window:
        return config.context_window
    model = config.model or ""
    if model.startswith(("ollama", "ollama_chat")):
        return None
    try:
        info = litellm.get_model_info(model)
    except Exception:
        return None
    return info.get("max_input_tokens")


class Compactor:
    def __init__(self, provider, config: Config, bus: EventBus) -> None:
        self.provider = provider
        self.config = config
        self.bus = bus
        self.window = resolve_context_window(config)
        if self.window is None:
            logger.warning(
                "context window unknown for %s; pass --context-window to enable the gauge",
                config.model,
            )

    async def maybe_compact(self, messages: list[Message], tools: list[dict]) -> list[Message] | None:
        if self.window is None:
            return None
        used = self.provider.estimate_tokens(messages, tools, self.config.system_prompt)
        self.bus.emit(GaugeReported(context_tokens=used, context_window=self.window))
        return None
