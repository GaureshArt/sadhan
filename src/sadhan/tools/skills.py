import asyncio

from pydantic import BaseModel, ConfigDict, Field

from ..event import SkillInvoked
from ..plugins import PluginHost
from ..skills import read_skill, skill_catalog
from .base import Tool


class LoadSkillParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=64, description="An advertised skill name without a leading slash.")


class LoadSkillTool(Tool):
    name = "load_skill"
    params = LoadSkillParams

    def __init__(self, host: PluginHost, catalog: dict[str, str]):
        self.root = host.config.working_dir
        self.bus = host.bus
        self.catalog = catalog
        entries = "\n".join(f"- {name}: {description}" for name, description in catalog.items())
        self.description = f"Load a project procedure when it matches the user's task. Available skills:\n{entries}"

    async def run(self, args: LoadSkillParams) -> str:
        if args.name not in self.catalog:
            raise ValueError("Choose a skill listed in the tool description.")
        description, instructions = await asyncio.to_thread(read_skill, self.root, args.name)
        if description != self.catalog[args.name]:
            raise ValueError("The skill description changed. Restart Sadhan to refresh the catalog.")
        self.bus.emit(SkillInvoked(name=args.name))
        return instructions


def register(host: PluginHost) -> None:
    catalog = skill_catalog(host.config.working_dir)
    if catalog:
        host.add_tool(LoadSkillTool(host, catalog))
