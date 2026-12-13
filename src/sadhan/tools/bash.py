from pydantic import BaseModel, Field

from ..plugins import PluginHost
from .base import Tool
from .shell import PersistentShell


class BashParams(BaseModel):
    command: str = Field(description="The shell command to run")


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

    async def run(self, args: BashParams) -> str:
        output, code = await self.shell.run(args.command, self.timeout)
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
