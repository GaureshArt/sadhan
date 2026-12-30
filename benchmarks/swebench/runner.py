"""Generate one SWE-bench Lite prediction with Sadhan."""

import argparse
import asyncio
import json
import os
import re
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import yaml
from environment import checkout
from metrics import Metrics

from sadhan.__main__ import MODEL
from sadhan.agent import Agent
from sadhan.compaction import Compactor
from sadhan.config import Config
from sadhan.event import EventBus
from sadhan.hooks import bash_approval
from sadhan.messages import Message
from sadhan.models import DEFAULT, LEVELS
from sadhan.plugins import PluginHost
from sadhan.provider import LiteLLMProvider
from sadhan.tools import files
from sadhan.tools.bash import BashTool
from sadhan.tools.registry import ToolRegistry

RESULTS = Path(__file__).resolve().parent / "results"


PROMPT = """Fix the issue below with a minimal source patch. You start in /testbed.
Use targeted searches and read_file, then edit_file when the cause is clear. Reproduce the bug
when practical. Work from the checked-out source. Avoid browsing old releases or unrelated classes.
Once you have a plausible cause, test a small reversible edit instead of gathering more examples.
Verify the fix with the reproducer and the closest relevant test case or file. Prefer the
repository's own test runner. Inspect git diff and finish once these checks support the fix.
Only expand testing to investigate a concrete failure caused by your change. The grader runs
separately. Avoid broad suites, unrelated baseline comparisons, git stash and reverting your fix.
Run short foreground commands only. On timeout, narrow the check or report the limitation.
Leave changes uncommitted. Summarize the patch and checks, including anything unverified."""

RECOVERY = """The checkout still has no changes. Review your command results and implement the actual
source fix in /testbed. Check git status and git diff before finishing. If blocked, explain why."""


async def foreground_only(call):
    """Discourage detached tests and polling without matching quoted Python or redirects."""
    if call.name != "bash":
        return
    command = call.input["command"]
    # Only a quoted delimiter makes the body literal. Keep checking the shell on both sides.
    header, _, body = command.partition("\n")
    heredoc = re.fullmatch(
        r"""[ \t]*(?:cd[ \t]+[\w./-]+[ \t]*&&[ \t]*)?(?:\w+=[\w./:+-]*[ \t]+)*"""
        r"""python[\d.]*[ \t]+-[ \t]*<<[ \t]*(['"])(\w+)\1[ \t]*""",
        header,
    )
    if heredoc:
        end = re.search(rf"^{heredoc[2]}$", body, re.MULTILINE)
        if not end:
            return "Close the quoted heredoc on a line of its own."
        command = header + "\n" + body[end.end():]
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return "Use a complete, quoted foreground command."
    if any(word == "&" or os.path.basename(word) in {"nohup", "sleep", "watch"} for word in words):
        return "No background jobs or polling. Run a focused foreground check or finish with the evidence already collected."


class BenchmarkTools(ToolRegistry):
    """Temporarily offer only file tools when exploration stalls."""

    file_rounds = 0

    def schemas(self):
        schemas = super().schemas()
        if self.file_rounds:
            return [schema for schema in schemas if schema["function"]["name"] != "bash"]
        return schemas

    async def check_call(self, call):
        if self.file_rounds and call.name == "bash":
            return "Bash is paused. Inspect the relevant source with read_file and use edit_file for a justified change."


class BenchmarkAgent(Agent):
    """Keep the correction in the same run so all limits remain cumulative."""

    def __init__(self, *, shell, base, metrics, **kwargs):
        super().__init__(**kwargs)
        self.shell = shell
        self.base = base
        self.metrics = metrics
        self.retried = False
        self.bash_calls = 0
        self.redirects = 0
        self.edited = False

    async def _check_progress(self):
        if self.edited:
            return
        calls = self.state.last_assistant.tool_uses
        self.bash_calls += sum(call.name == "bash" for call in calls)
        if self.tools.file_rounds:
            self.tools.file_rounds -= 1
        elif self.bash_calls < 10:
            return

        # Check the working tree without staging files or disturbing the model's git diff.
        self.edited = bool(await asyncio.to_thread(self.shell.git, "status", "--porcelain", "--", ".", ":(exclude).sadhan"))
        if self.edited:
            self.tools.file_rounds = 0
            return
        if self.bash_calls >= 10 and not self.tools.file_rounds:
            self.bash_calls = 0
            self.redirects += 1
            self.tools.file_rounds = 3
            self.metrics.record("No changes after Bash exploration. Switching to file tools for up to three rounds.")
            self._commit(
                Message.user(
                    "The working tree is still unchanged. Pause shell exploration. Use read_file on the most likely source "
                    "and edit_file to test a minimal fix supported by the evidence. Do not make an arbitrary edit. "
                    "Bash returns after a change or three file-tool rounds. If blocked, explain the specific blocker."
                )
            )

    async def _step(self):
        done = await super()._step()
        if not done:
            await self._check_progress()
            return False
        if self.retried or self.state.step >= self.config.max_steps:
            return done
        if self.metrics.calls >= self.config.max_tool_calls or self.provider.spent >= self.config.max_cost:
            return True
        if await asyncio.to_thread(self.shell.patch, self.base):
            return True
        self.retried = True
        self.metrics.record("Empty patch. Requesting one correction within the remaining budget.")
        self._commit(Message.user(RECOVERY))
        return False


async def generate(shell, config, prompt, log, base, effort=DEFAULT):
    bus = EventBus()
    metrics = Metrics(log, shell)
    bus.subscribe(metrics.handle)
    host = PluginHost(config=config, bus=bus)
    host.tools = BenchmarkTools()
    host.before_tool(host.tools.check_call)
    files.register(host, workspace=Path("/testbed"))
    host.add_tool(BashTool(shell, config.command_timeout))
    bash_approval.register(host, interactive=False)
    host.before_tool(foreground_only)
    provider = LiteLLMProvider(config.model)
    provider.effort = effort
    provider.max_output_tokens = config.max_output_tokens
    agent = BenchmarkAgent(
        shell=shell,
        base=base,
        metrics=metrics,
        provider=provider,
        config=config,
        tools=host.tools,
        hooks=host.before_tool_hooks,
        bus=bus,
        compactor=Compactor(provider, config, bus),
    )
    try:
        await agent.run(PROMPT + "\n\n" + prompt)
    except asyncio.CancelledError:
        metrics.record("Interrupted. Saving the current working tree for review.")
    finally:
        await host.tools.close()
    return metrics.summary(agent)


async def smoke(shell, config):
    host = PluginHost(config=config, bus=EventBus())
    files.register(host, workspace=Path("/testbed"))
    try:
        tool = host.tools.get("write_file")
        await tool.run(tool.params(path="sadhan_probe.txt", content="probe\n"))
        output, code = await shell.run("git diff --quiet && cat sadhan_probe.txt && python --version", 15)
        if code or not output.startswith("probe\n"):
            raise RuntimeError("Container and file tools do not share a checkout.")
        print(output.strip())
    finally:
        await shell.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--task-repo", type=Path, default=Path.home() / "benchmarks/SWE-bench/swe-bench-tasks")
    parser.add_argument("--output-dir", type=Path, help="new directory for this run")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--context-window", type=int, help="Override the context size used for compaction")
    parser.add_argument("--effort", choices=(DEFAULT, *LEVELS), default=DEFAULT, help="reasoning effort for models supporting it")
    parser.add_argument("--max-output-tokens", type=int, help="Maximum generated tokens per model request")
    parser.add_argument("--max-steps", type=int, default=50)
    parser.add_argument("--max-tool-calls", type=int, default=80)
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument("--max-cost", type=float, default=0.05, help="USD threshold for further model calls (default $0.05)")
    parser.add_argument("--dry-run", action="store_true", help="check container, tools and patch extraction without model calls")
    args = parser.parse_args()
    for name in ("context_window", "max_output_tokens"):
        value = getattr(args, name)
        if value is not None and value < 1:
            parser.error(f"--{name.replace('_', '-')} must be positive")
    instance = args.instance_id
    if not re.fullmatch(r"[\w.-]+__[\w.-]+-\d+", instance):
        parser.error("Invalid instance ID")
    task = args.task_repo / "tasks" / instance
    meta = yaml.safe_load((task / "task.yaml").read_text())
    if meta["instance_id"] != instance or meta["split"] != "test" or "SWE-bench/SWE-bench_Lite" not in meta["datasets"]:
        parser.error("Expected a SWE-bench Lite test instance")
    base = meta["base_commit"]
    if not re.fullmatch("[0-9a-f]{40}", base) or not meta["image"].startswith("swebench/"):
        parser.error("Invalid task image or base commit")
    if not args.model.startswith("openrouter/"):
        parser.error("Select an openrouter/ model for this runner")
    if not args.dry_run and not os.environ.get("OPENROUTER_API_KEY"):
        parser.error("Set OPENROUTER_API_KEY or use --dry-run")
    config = Config(
        model=args.model, max_steps=args.max_steps, max_tool_calls=args.max_tool_calls, timeout=args.timeout, max_cost=args.max_cost,
        context_window=args.context_window, max_output_tokens=args.max_output_tokens,
    )
    print(f"Preparing {instance} from {meta['image']}", flush=True)
    with checkout(meta["image"], base) as shell:
        config = config.model_copy(update={"working_dir": shell.working_dir})
        if args.dry_run:
            asyncio.run(smoke(shell, config))
            patch = shell.patch(base)
            if "+probe" not in patch or patch.count("diff --git ") != 1:
                raise RuntimeError("Patch extraction failed")
            print("Dry run passed. No API calls or predictions.")
            return 0
        out = args.output_dir or RESULTS / instance / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        out.mkdir(parents=True, mode=0o700)
        print(f"Results: {out}", flush=True)
        with (out / "agent.log").open("w") as log:
            metrics = asyncio.run(generate(shell, config, (task / "problem_statement.md").read_text(), log, base, args.effort))
        patch = shell.patch(base)
        completed = metrics["agent_status"] == "done"
        metrics["status"] = ("ready" if patch else "empty_patch") if completed else ("partial_patch" if patch else "agent_error")
        if metrics["agent_status"] == "cancelled":
            metrics["status"] = "interrupted"
        metrics["evaluation_ready"] = bool(patch) and completed
        metrics.update(instance_id=instance, model=args.model, base_commit=base, has_patch=bool(patch))
        (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
        (out / "changes.patch").write_text(patch)
        print(json.dumps(metrics, indent=2))
        if metrics["status"] == "interrupted":
            print("Run interrupted. Inspect changes.patch before retrying. No prediction submitted.")
            return 130
        if not patch:
            raise RuntimeError("No patch generated. Skip evaluation and inspect agent.log for the final answer and tool errors.")
        prediction = {"instance_id": instance, "model_name_or_path": f"sadhan-{args.model.replace('/', '-')}", "model_patch": patch}
        (out / "predictions.jsonl").write_text(json.dumps(prediction) + "\n")
        if not metrics["evaluation_ready"]:
            print("Run ended early. Review the partial patch before grading.")
            return 1
        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from None
