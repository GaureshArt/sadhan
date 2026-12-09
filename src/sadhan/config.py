from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

system_prompt: str = (
    "You are Sadhan, a coding agent working inside the current project directory. "
    "Follow the user's requested scope and preserve their existing changes.\n"
    "Start with targeted searches and inspect the relevant code. Prefer read_file, edit_file and write_file "
    "for source files. Use Bash for searches, repository inspection, builds and tests. "
    "Run one command per tool call and use its output to decide the next step.\n"
    "When asked to fix a bug, reproduce it when practical. Once the evidence points to a cause, "
    "make the smallest change that addresses it and follows project conventions. "
    "Consult history only to answer a specific question the current code leaves open.\n"
    "Verify the change with the original reproducer or a focused test. Read the output to confirm the check ran. "
    "Expand testing when requested, when the change has wider impact or when a failure needs investigation. "
    "Avoid repeating checks unless the code or evidence has changed.\n"
    "For file deletions, request a Bash rm or rmdir command so the user can approve it. Respect a denied deletion.\n"
    "Never create, modify, or delete anything outside the working directory.\n"
    "Once the requested work is complete and relevant checks support it, stop calling tools. "
    "Summarize the result, what you verified and any unresolved failures or unverified behavior."
)


class Config(BaseModel):
    """Fixed configuration of agent"""

    model_config = ConfigDict(frozen=True, extra="forbid")
    model: str | None = None
    api_base: str | None = None
    max_steps: int = Field(100, gt=0)
    max_tool_calls: int | None = Field(None, gt=0)
    timeout: float | None = Field(None, gt=0, allow_inf_nan=False)
    max_cost: float | None = Field(None, gt=0, allow_inf_nan=False)
    max_consecutive_errors: int = Field(5, gt=0)
    working_dir: Path = Field(default_factory=Path.cwd)
    command_timeout: float = Field(120, gt=0)
    max_output_chars: int = Field(10_000, gt=1000)
    system_prompt: str | None = system_prompt
    context_window: int | None = Field(None, gt=0)
    compact_at: float = Field(0.8, gt=0, le=1)
