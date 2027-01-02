from typing import Literal

from pydantic import BaseModel, Field

from .base import Tool


class Task(BaseModel, extra="forbid"):
    title: str = Field(min_length=1, max_length=100)
    status: Literal["pending", "active", "done"]


class Checklist(BaseModel, extra="forbid"):
    tasks: list[Task] = Field(min_length=1, max_length=12)


class UpdateTasks(Tool):
    name = "update_tasks"
    description = (
        "For multi-stage work, publish the full checklist and refresh it at milestones. "
        "Batch with other tools when possible. Mark only completed work done. Skip for simple requests."
    )
    params = Checklist

    async def run(self, args):
        icons = {"done": "[x]", "active": "[>]", "pending": "[ ]"}
        if any(not t.title.strip() or not t.title.isprintable() for t in args.tasks):
            raise ValueError("Use short, printable task titles.")
        return "\\n".join(f"{icons[t.status]} {t.title}" for t in args.tasks)
