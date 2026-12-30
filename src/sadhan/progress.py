import json
import re
from collections import deque
from dataclasses import dataclass, field

from .config import Config
from .event import CostReported
from .messages import ToolResultBlock, ToolUseBlock

# Some wrappers print the inner status before a successful tail or grep.
_INNER_FAILURE = re.compile(r"(?m)^(?:[\w./-]+[ \t]+)?EXIT=[1-9]\d*\b")


@dataclass
class RunProgress:
    """Per-run counters. Only the current snapshot goes to the model."""

    tool_calls: int = 0
    edits: int = 0
    _edited_paths: set[str] = field(default_factory=set)
    review_needed: bool = False
    first_edit_step: int | None = None
    truncations: int = 0
    corrections: int = 0
    reasoning_tokens: int | None = None
    model_seconds: float = 0
    stop_reason: str | None = None
    calls_since_edit: int = 0
    last_bash_exit: int | None = None
    guidance: str = ""
    _recent: deque[int] = field(default_factory=lambda: deque(maxlen=8))
    _evidence: deque[set[int]] = field(default_factory=lambda: deque(maxlen=32))

    def redirect(self) -> None:
        self.guidance = ""
        self.review_needed = False
        self._edited_paths.clear()
        self._recent.clear()
        self._evidence.clear()

    def _overlaps(self, output: str) -> bool:
        # Different searches can return the same code. Ignore boilerplate and tiny results.
        lines = {hash(line) for line in output.splitlines() if len(line.strip()) >= 16}
        if len(lines) < 4:
            return False
        novel = lines.difference(*self._evidence)
        self._evidence.append(lines)
        return len(novel) * 3 <= len(lines)

    def record(self, calls: list[ToolUseBlock], results: list[ToolResultBlock]) -> None:
        self.guidance = ""
        self.review_needed = False
        failed = masked = False
        for call, result in zip(calls, results, strict=True):
            changed = call.name == "write_file" or (call.name == "edit_file" and call.input.get("old_text") != call.input.get("new_text"))
            if changed and not result.is_error:
                self.edits += 1
                self.calls_since_edit = 0
                self.last_bash_exit = None
                self._recent.clear()
                self._evidence.clear()
                path = call.input.get("path")
                if isinstance(path, str) and path:
                    self._edited_paths.add(path.removeprefix("./"))
                self.guidance = "Check the changed behavior with the smallest relevant test or inspection. Review the diff before finishing."
                continue

            self.calls_since_edit += 1
            if call.name == "bash" and result.exit_code is not None:
                self.last_bash_exit = result.exit_code
                failed |= result.exit_code != 0
                masked |= result.exit_code == 0 and bool(_INNER_FAILURE.search(result.content))

            # Keep bounded fingerprints, never copies of commands or file contents.
            # Failing test output can vary with timing even for an identical invocation.
            outcome = result.exit_code if result.exit_code else result.content
            key = hash((call.name, json.dumps(call.input, sort_keys=True), result.is_error, outcome))
            overlap = call.name in {"read_file", "bash"} and not result.is_error and not result.exit_code and self._overlaps(result.content)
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
            elif overlap:
                self.guidance = (
                    "Most of this evidence was already seen. What uncertainty still changes the decision? "
                    "Check only that, try a reversible fix if requested and justified, or answer from the evidence."
                )
            self._recent.append(key)

        if masked:
            self.guidance = (
                "Bash exited zero but the output reports a nonzero inner status. "
                "Check the original diagnostic and preserve the failing command's status."
            )
        if (failed or masked) and len(self._edited_paths) > 1:
            self.review_needed = True
            self.guidance += (
                f" Changes span {len(self._edited_paths)} files. If this is a regression, reconsider the shared "
                "change before editing more callers or changing test expectations. Check the affected interaction."
            )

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
        if config.max_output_tokens:
            fields.append(f"output cap {config.max_output_tokens} tokens per reply")
        if context:
            used, window = context
            fields.append(f"context ~{used}/{window} tokens")
        if self.edits or self.calls_since_edit:
            fields.append(f"file-tool changes {self.edits}")
            if self.edits:
                fields.append(f"calls since last file edit {self.calls_since_edit}")
                if self.last_bash_exit is None:
                    fields.append("no Bash result since edit")
            if self.last_bash_exit is not None:
                fields.append(f"last Bash exit {self.last_bash_exit}")

        note = "[Run status] " + " | ".join(fields)
        if remaining == 0 or tools_left == 0:
            return note + "\nAnswer now without tools. State any incomplete or unverified work."
        if correction or self.guidance:
            note += "\n" + (correction or self.guidance)
        if low:
            return note + "\nPrioritize the remaining requirement or decisive check. Reserve a turn to report results."
        return note
