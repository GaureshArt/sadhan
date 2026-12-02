from pydantic import BaseModel, Field

from ..plugins import PluginHost
from .base import Tool
from .shell import PersistentShell


class BashParams(BaseModel):
    command: str = Field(description="The shell command to run")


class BashTool(Tool):
    name = "bash"
    description = (
        "Run a shell command in the project directory and return its output. "
        "cd and exported variables persist between calls. A timeout or interruption restarts Bash and clears that state."
    )
    params = BashParams

    def __init__(self, shell: PersistentShell, timeout: float) -> None:
        self.shell = shell
        self.timeout = timeout

    async def run(self, args: BashParams) -> str:
        output, code = await self.shell.run(args.command, self.timeout)
        if code != 0:
            output += f"\n[exit code: {code}]"
        return output

    async def close(self) -> None:
        await self.shell.close()

    def register(host: PluginHost) -> None:
        shell = PersistentShell(host.config.working_dir)
        host.add_tool(BashTool(shell, host.config.command_timeout))
