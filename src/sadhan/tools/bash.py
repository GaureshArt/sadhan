from uuid import uuid4

from pydantic import BaseModel, Field

from ..messages import ToolUseBlock
from ..plugins import PluginHost
from .base import Tool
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
        host.add_tool(BashTool(shell, host.config.command_timeout))
