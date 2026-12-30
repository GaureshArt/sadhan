"""Benchmark progress and local, redacted diagnostics."""

import json
import os
import re
from time import monotonic

from sadhan.event import ErrorOccurred, MessageCommitted, StepStarted, ToolFinished, ToolStarted


def redact(text):
    key = os.getenv("OPENROUTER_API_KEY")
    if key:
        text = text.replace(key, "[REDACTED]")
    text = re.sub(r"(?i)\b(?:sk-|ghp_|github_pat_)[\w.-]+", "[REDACTED]", text)
    text = re.sub(r"(?i)(bearer\s+|https?://)[^\s/@]+@", r"\1[REDACTED]@", text)
    return re.sub(r"""(?i)(bearer\s+|[\w-]*(?:key|token|password|secret)["']?\s*[:=]\s*["']?)[^\s"']+""", r"\1[REDACTED]", text)


class Metrics:
    def __init__(self, log, shell):
        self.log = log
        self.shell = shell
        self.start = monotonic()
        self.calls = 0

    def record(self, line, detail=None):
        line = redact(line)
        print(line, flush=True)
        if detail:
            line += " " + json.dumps(redact(str(detail))[:6000], ensure_ascii=True)
        print(line, file=self.log, flush=True)

    def handle(self, event):
        if isinstance(event, StepStarted):
            self.record(f"Step {event.step}")
        elif isinstance(event, ToolStarted):
            self.calls += 1
            call = event.call
            self.record(f"Tool {call.name!r}", call.input.get("command" if call.name == "bash" else "path"))
        elif isinstance(event, ToolFinished):
            if event.result.is_error:
                self.record("Tool error", event.result.content)
            elif event.call.name == "bash":
                self.record(f"Bash exit {self.shell.exit_code}", event.result.content)
            else:
                self.record("Tool succeeded")
        elif isinstance(event, MessageCommitted) and event.message.role == "assistant" and not event.message.tool_uses:
            self.record("Agent answer", event.message.text or "(empty)")
        elif isinstance(event, ErrorOccurred):
            self.record("Agent error", event.error)

    def summary(self, agent):
        state = agent.state
        progress = agent.progress
        return {
            "agent_status": state.status,
            "recovery_attempted": agent.retried or bool(progress.corrections),
            "empty_patch_recovery_attempted": agent.retried,
            "termination_reason": progress.stop_reason or state.status,
            "truncated_responses": progress.truncations,
            "response_corrections": progress.corrections,
            "file_tool_changes": progress.edits,
            "first_file_edit_step": progress.first_edit_step,
            "model_seconds": round(progress.model_seconds, 2),
            "reasoning_tokens": progress.reasoning_tokens,
            "effort": agent.provider.effort,
            "max_output_tokens": agent.config.max_output_tokens,
            "exploration_redirects": agent.redirects,
            "steps": state.step,
            "tool_calls": self.calls,
            "elapsed_seconds": round(monotonic() - self.start, 2),
            "prompt_tokens": state.total_prompt_tokens,
            "completion_tokens": state.total_completion_tokens,
            "cost_usd": agent.provider.spent,
            "max_cost_usd": agent.config.max_cost,
        }
