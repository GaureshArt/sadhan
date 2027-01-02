"""Turn-scoped local Bash process groups with bounded output."""

import asyncio
import os
import signal
from contextlib import suppress
from dataclasses import dataclass, field

from .shell import _env


@dataclass
class Job:
    process: asyncio.subprocess.Process
    tail: bytearray = field(default_factory=bytearray)

    def __post_init__(self):
        self.reader = asyncio.create_task(self.drain())

    async def drain(self):
        while chunk := await self.process.stdout.read(16384):
            self.tail.extend(chunk)
            del self.tail[:-16384]

    async def close(self):
        with suppress(ProcessLookupError):
            os.killpg(self.process.pid, signal.SIGTERM)
            await asyncio.sleep(0.15)
            os.killpg(self.process.pid, signal.SIGKILL)
        await self.process.wait()
        await self.reader


class Jobs:
    def __init__(self, root):
        self.root = root
        self.jobs = {}
        self.serial = 0

    async def start(self, command):
        if len(self.jobs) >= 4:
            raise ValueError("Four background jobs already tracked. Stop one first.")
        launch = asyncio.create_task(asyncio.create_subprocess_exec(
            "bash", "-o", "pipefail", "-c", command, cwd=self.root, env=_env(), start_new_session=True,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        ))
        try:
            proc = await asyncio.shield(launch)
        except asyncio.CancelledError:
            await Job(await launch).close()
            raise
        job = Job(proc)
        self.serial += 1
        self.jobs[self.serial] = job
        return f"Started job {self.serial}. Check logs for readiness. Automatically stopped at run end."

    async def inspect(self, number, stop):
        job = self.jobs.get(number)
        if not job:
            raise ValueError("Unknown job in this run.")
        if stop:
            await job.close()
            del self.jobs[number]
        code = job.process.returncode
        status = "running" if code is None else f"exit {code}"
        return f"Job {number} · {status}\n" + job.tail.decode(errors="replace")

    async def close(self):
        if self.jobs:
            await asyncio.gather(*(job.close() for job in self.jobs.values()))
            self.jobs.clear()
