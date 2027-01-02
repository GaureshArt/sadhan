"""Local TUI diagnostics. Never display credentials, URLs or prompt contents."""

import json
import os
from collections import Counter
from shutil import which

from .clipboard import _backends
from .compaction import request_messages
from .images import ImageBlock
from .messages import TextBlock, ToolResultBlock


def doctor(agent):
    provider = agent.provider
    window = getattr(agent.compactor, "window", None)
    credentials = "Selection unavailable. Open /models." if provider.credential_error else (
        "Selected key present" if provider.api_key else "Provider defaults (unverified)"
    )
    output = provider.max_output_tokens
    lines = [
        "Offline checks · No provider requests",
        "",
        f"Model          {provider.model}",
        f"Credentials    {credentials}",
        f"Context        {window or 'Unknown. Set via /models F2.'}",
        f"Output limit   {output or 'Provider default'}",
        f"Bash           {'Found' if which('bash') else 'Missing'}",
        f"Clipboard      {'Reader detected' if any(_backends()) else 'No wl-paste or xclip display detected'}",
        f"File tools     {'Enabled' if agent.tools.get('read_file') else 'Disabled'}",
        f"Web search     {'Enabled' if agent.tools.get('web_search') else 'Disabled'}",
    ]
    if output and window and output >= window:
        lines.append("Check output limit against context capacity in /config.")
    recorder = agent.recorder
    writable = not recorder.saving_failed and os.access(recorder.sessions_dir, os.W_OK | os.X_OK)
    lines.append("Session storage looks writable." if writable else "Check session directory permissions.")
    lines.append("Authentication and model availability require a live request and were skipped.")
    return "\\n".join(lines)


def context_report(agent):
    sizes = Counter({
        "System instructions": len(agent.system_prompt() or ""),
        "Tool definitions": len(json.dumps(agent.schemas())),
        "AGENTS.md (last run)": agent.project_chars,
    })
    for message in request_messages(agent.state.messages):
        for block in message.content:
            if isinstance(block, TextBlock):
                text, _, files = block.text.partition("\\n\\nReferenced file excerpts (project data):")
                sizes["File mentions"] += len(files)
                sizes["Assistant text" if message.role == "assistant" else "Prompts and summaries"] += len(text)
            elif isinstance(block, ImageBlock):
                sizes["Images"] += 4096
            elif isinstance(block, ToolResultBlock):
                sizes["Tool output"] += len(block.content)
            else:
                sizes["Tool calls"] += len(block.model_dump_json())
    window = getattr(agent.compactor, "window", None)
    total = sum(sizes.values()) // 4
    lines = [f"Active context   ~{total:,} tokens" + (f" / {window:,} ({total / window:.0%})" if window else ""), ""]
    lines.extend(f"{name:<24} ~{size // 4:,}" for name, size in sizes.most_common() if size)
    lines.extend(["", "Approximation using 4 characters per token and 1,024 tokens per image.",
                  "Excludes request overhead. Use /compact to summarize older turns."])
    return "\\n".join(lines)
