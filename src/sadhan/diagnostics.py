"""Local TUI diagnostics. Never display credentials, URLs or prompt contents."""

import os
from shutil import which

from .clipboard import _backends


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
