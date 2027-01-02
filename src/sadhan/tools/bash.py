import re
from uuid import uuid4

from pydantic import BaseModel, Field

from ..messages import ToolUseBlock
from ..plugins import PluginHost
from .base import Tool
from .jobs import Jobs
from .shell import PersistentShell


class BashParams(BaseModel):
    command: str = Field(description="The shell command to run")


async def local_bash(agent, command: str) -> tuple[str, int]:
    """Run a user command outside the agent's shell, history and tool events."""
    command = command.strip()
    if not command:
        raise ValueError("Enter a Bash command after !")
    call = ToolUseBlock(id=uuid4().hex, name="bash", input={"command": command})
    for hook in agent.hooks:
        reason = await hook(call)
        if reason is not None:
            raise PermissionError(f"[BLOCKED] {reason}")

    shell = PersistentShell(agent.config.working_dir)
    try:
        output, code = await shell.run(command, agent.config.command_timeout)
    finally:
        await shell.close()
    limit = agent.config.max_output_chars
    if len(output) > limit:
        half = limit // 2
        output = output[:half] + "\n… output shortened …\n" + output[-half:]
    return output.rstrip("\n"), code


class BashTool(Tool):
    name = "bash"
    description = (
        "Run Bash with pipefail in the project directory. Nonzero exit codes are reported. "
        "cd and exported variables persist between calls. A timeout or interruption restarts Bash and clears that state."
    )
    params = BashParams

    def __init__(self, shell: PersistentShell, timeout: float) -> None:
        self.shell = shell
        self.timeout = timeout
        self.exit_code: int | None = None

    async def run(self, args: BashParams) -> str:
        output, code = await self.shell.run(args.command, self.timeout)
        self.exit_code = code
        if code == 0:
            return output if output.strip() else "[exit code: 0, no output]"
        status = f"[exit code: {code}]"
        if code == 141:
            status += " Possible SIGPIPE. A reader such as head may have closed the pipe early."
        return f"{status}\n{output}"

    async def close(self) -> None:
        await self.shell.close()

    def register(host: PluginHost) -> None:
        shell = PersistentShell(host.config.working_dir)
        host.add_tool(ManagedBash(shell, host.config.command_timeout))


class ManagedParams(BashParams, extra="forbid"):
    command: str = Field("", description="Foreground command or long-running foreground server. Do not append &.")
    background: bool = Field(False, description="Run in a separate job and return immediately. Use for servers and watchers.")
    job: int | None = Field(None, ge=1, description="Read a running job's recent logs by ID. Omit command.")
    stop: bool = Field(False, description="Stop the specified job.")


SERVER = re.compile(r"(?:^|&&|;)\s*(?:(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:dev|start|serve|preview)|"
                    r"python3?\s+(?:-m\s+http\.server|manage\.py\s+runserver)|vite|uvicorn|flask\s+run)(?:\s|$)")


class ManagedBash(BashTool):
    params = ManagedParams
    description = BashTool.description + (
        " For servers and watchers set background=true. Jobs run from project root in separate shells, "
        "up to four per run. Inspect via job ID, stop with job and stop=true. Never daemonize or detach."
    )

    def __init__(self, shell, timeout):
        super().__init__(shell, timeout)
        self.jobs = Jobs(shell.working_dir)

    async def run(self, args):
        self.exit_code = None
        if args.job is not None:
            if args.command or args.background:
                raise ValueError("Use job alone to inspect logs, or add stop=true.")
            return await self.jobs.inspect(args.job, args.stop)
        if not args.command.strip() or args.stop:
            raise ValueError("Provide a command or an existing job ID.")
        if args.command.rstrip().endswith("&"):
            raise ValueError("Use background=true instead of &.")
        if args.background or SERVER.search(args.command):
            return await self.jobs.start(args.command)
        return await super().run(args)

    async def close(self):
        await self.jobs.close()
        await super().close()
