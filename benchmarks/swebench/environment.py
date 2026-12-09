"""Run commands in the locally built task image, sharing only a disposable checkout."""

import asyncio
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from sadhan.tools.shell import PersistentShell


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True)


class DockerShell(PersistentShell):
    def __init__(self, root, container):
        super().__init__(root)
        self.container = container

    async def _start(self):
        if self._proc is None or self._proc.returncode is not None:
            self._proc = await asyncio.create_subprocess_exec(
                "docker",
                "exec",
                "-i",
                self.container,
                "bash",
                "--noprofile",
                "--norc",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                start_new_session=True,
            )
        return self._proc

    async def run(self, command, timeout):
        try:
            output, self.exit_code = await super().run(command, timeout)
            return output, self.exit_code
        except TimeoutError:
            # Killing the docker exec client alone leaves its command running.
            await asyncio.to_thread(docker, "restart", "-t", "0", self.container)
            raise

    def git(self, *args):
        return docker("exec", self.container, "git", *args)

    def patch(self, base):
        self.git("add", "-A", "--", ".", ":(exclude).sadhan")
        return self.git("diff", "--cached", "--binary", "--no-ext-diff", base, "--", ".", ":(exclude).sadhan")


@contextmanager
def checkout(image, base):
    with TemporaryDirectory(prefix="sadhan-bench-") as tmp:
        source = docker("create", "--pull=never", image, "true").strip()
        try:
            docker("cp", f"{source}:/testbed/.", tmp)
        finally:
            docker("rm", "-v", source)
        container = docker(
            "run",
            "-d",
            "--pull=never",
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=256",
            "--memory=3g",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "-e",
            "HOME=/tmp",
            "-e",
            "PATH=/opt/miniconda3/envs/testbed/bin:/opt/miniconda3/bin:/usr/local/bin:/usr/bin:/bin",
            "-v",
            f"{tmp}:/testbed:Z",
            "-w",
            "/testbed",
            image,
            "sleep",
            "infinity",
        ).strip()
        try:
            shell = DockerShell(Path(tmp), container)
            # Task images can mark every file executable. Agent Bash and extraction must agree.
            shell.git("config", "--local", "core.filemode", "false")
            shell.git("reset", "--mixed", base)
            if shell.patch(base):
                raise RuntimeError("Image checkout differs from the task base. Refusing to submit unrelated changes.")
            yield shell
        finally:
            docker("rm", "-f", "-v", container)
