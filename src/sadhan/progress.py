from dataclasses import dataclass

from .config import Config
from .event import CostReported
from .messages import ToolResultBlock, ToolUseBlock


@dataclass
class RunProgress:
    """Per-run counters. Only the current snapshot goes to the model."""

    tool_calls: int = 0
    edits: int = 0

    def record(self, calls: list[ToolUseBlock], results: list[ToolResultBlock]) -> None:
        # Bash can edit too. Count only changes confirmed by dedicated file tools.
        for call, result in zip(calls, results, strict=True):
            if result.is_error or call.name not in {"edit_file", "write_file"}:
                continue
            if call.name == "edit_file" and call.input.get("old_text") == call.input.get("new_text"):
                continue
            self.edits += 1

    def reminder(
        self,
        config: Config,
        step: int,
        *,
        seconds_left: float | None = None,
        context: tuple[int, int] | None = None,
        cost: CostReported | None = None,
    ) -> str:
        remaining = config.max_steps - step
        fields = [f"Step {step}/{config.max_steps} ({remaining} after this)"]
        low = remaining <= max(1, config.max_steps * 0.1)
        tools_left = None
        if config.max_tool_calls is None:
            fields.append(f"tool calls {self.tool_calls}")
        else:
            tools_left = config.max_tool_calls - self.tool_calls
            fields.append(f"tool calls {self.tool_calls}/{config.max_tool_calls} ({tools_left} left)")
            low |= tools_left <= max(1, config.max_tool_calls * 0.1)
        if seconds_left is not None and config.timeout is not None:
            fields.append(f"{max(0, seconds_left):.1f}s left")
            low |= seconds_left <= config.timeout * 0.1
        if cost:
            fields.append(cost.summary)
            if cost.limit is not None:
                low |= cost.spent >= cost.limit * 0.9
        if context:
            used, window = context
            fields.append(f"context ~{used}/{window} tokens")
        if self.edits:
            fields.append(f"file-tool changes {self.edits}")

        note = "[Run status] " + " | ".join(fields)
        if remaining == 0 or tools_left == 0:
            return note + "\nAnswer now without tools. State any incomplete or unverified work."
        if low:
            return note + "\nPrioritize the remaining requirement or decisive check. Reserve a turn to report results."
        return note
