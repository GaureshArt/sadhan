import json
from collections import deque
from dataclasses import dataclass, field

from .config import Config
from .event import CostReported
from .messages import ToolResultBlock, ToolUseBlock


@dataclass
class RunProgress:
    """Per-run counters. Only the current snapshot goes to the model."""

    tool_calls: int = 0
    edits: int = 0
    guidance: str = ""
    _recent: deque[int] = field(default_factory=lambda: deque(maxlen=8))

    def redirect(self) -> None:
        self.guidance = ""
        self._recent.clear()

    def record(self, calls: list[ToolUseBlock], results: list[ToolResultBlock]) -> None:
        self.guidance = ""
        for call, result in zip(calls, results, strict=True):
            changed = call.name == "write_file" or (call.name == "edit_file" and call.input.get("old_text") != call.input.get("new_text"))
            if changed and not result.is_error:
                self.edits += 1
                self._recent.clear()
                self.guidance = "Check the changed behavior with the smallest relevant test or inspection. Review the diff before finishing."
                continue

            # Keep bounded fingerprints, never copies of commands or file contents.
            # Failing test output can vary with timing even for an identical invocation.
            outcome = result.exit_code if result.exit_code else result.content
            key = hash((call.name, json.dumps(call.input, sort_keys=True), result.is_error, outcome))
            if result.is_error and result.content.startswith("[BLOCKED]"):
                self.guidance = "Respect the denied action. Continue only within the allowed scope."
            elif key in self._recent:
                match = f"exit {result.exit_code}" if result.exit_code else "the same output"
                self.guidance = (
                    f"Repeated action with {match}. Compare the evidence. Before retrying, identify what changed. "
                    "Otherwise test a different hypothesis, make a justified edit if requested, or finish with the findings."
                )
            elif result.exit_code in (126, 127):
                self.guidance = "Check the executable name, working directory and project's documented runner before changing source code."
            elif result.exit_code:
                self.guidance = (
                    "Interpret the nonzero exit in context. A search may simply have no matches. "
                    "For a failed check, isolate the first cause and confirm the intended test actually ran."
                )
            elif result.is_error:
                self.guidance = "Review the failed call and any successful results in this batch. Correct only the failed part."
            self._recent.append(key)

    def reminder(
        self,
        config: Config,
        step: int,
        *,
        seconds_left: float | None = None,
        context: tuple[int, int] | None = None,
        cost: CostReported | None = None,
        correction: str | None = None,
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
        if correction or self.guidance:
            note += "\n" + (correction or self.guidance)
        if low:
            return note + "\nPrioritize the remaining requirement or decisive check. Reserve a turn to report results."
        return note
