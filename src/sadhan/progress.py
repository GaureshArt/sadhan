from pydantic import BaseModel

from .messages import ToolResultBlock, ToolUseBlock


class RunProgress(BaseModel):
    """Count tool rounds, not individual calls in a batch."""

    edited: bool = False
    rounds: int = 0

    def record(self, calls: list[ToolUseBlock], results: list[ToolResultBlock]) -> None:
        for call, result in zip(calls, results, strict=True):
            if result.is_error or call.name not in {"edit_file", "write_file"}:
                continue
            if call.name == "edit_file" and call.input.get("old_text") == call.input.get("new_text"):
                continue
            self.edited = True
            self.rounds = 0
            return
        self.rounds += 1

    def reminder(self) -> str | None:
        # Bash can edit or verify too. Never infer workspace state from a command string.
        first = 3 if self.edited else 6
        if self.rounds < first or (self.rounds - first) % 8:
            return None
        if self.edited:
            return (
                "Check the requested outcome against your changes and verification so far. "
                "If covered and reviewed, finish now. Otherwise address only the remaining gap."
            )
        return (
            "What specific question remains? If the evidence answers the request, finish now. "
            "If a change is requested and the cause is clear, try a focused edit."
        )
