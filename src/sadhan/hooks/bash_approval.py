import asyncio
import re
import sys

_CATEGORIES = (
    ("privilege escalation", re.compile(r"\b(sudo|doas)\b|\bsu\s+\w")),
    ("file deletion", re.compile(r"""(?:^|[\s/;&|(`'"=])(?:rm|rmdir|unlink)(?=$|[\s;&|)`'"])""")),
    ("file deletion", re.compile(r"""\bfind\b[^;|&]*?\s-delete(?=$|[\s;&|)`'"])""")),
    ("fork bomb", re.compile(r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;?\s*:")),
    ("shutdown / reboot", re.compile(r"\b(shutdown|reboot|poweroff|halt)\b|\binit\s+[06]\b|\bsystemctl\s+(reboot|poweroff|halt)\b")),
    ("disk destroy", re.compile(r"\bmkfs(\.\w+)?\b|\bwipefs\b|\bdd\b[^\n]*\bof=/dev/")),
    ("piped remote execution", re.compile(r"\b(curl|wget)\b[^\n|;&]*\|\s*\S*(ba|z|k)?sh\b")),
)
_COLLAPSE_SPACES = re.compile(r"\s+")


def _classify(cmd: str) -> str | None:
    collapsed = _COLLAPSE_SPACES.sub(" ", cmd)
    for name, pattern in _CATEGORIES:
        if pattern.search(collapsed):
            return name
    return None


def register(host, *, interactive: bool = True, confirm=None):
    """Hook contract: async fn(ToolUseBlock) -> str | None. Approval = y/N prompt for flagged bash."""

    async def bash_approval(call):
        if call.name != "bash":
            return None

        cmd = _COLLAPSE_SPACES.sub(" ", call.input.get("command", ""))
        category = _classify(cmd)
        if category is None:
            return None

        if not interactive:
            return "Approval required. One-shot mode cannot prompt for Bash approval."
        if confirm is not None:
            allowed = await confirm(category, call.input["command"])
            return None if allowed else "user declined"
        if not sys.stdin.isatty():
            return "approval required; stdin is not a terminal (auto-denied)"

        label = (cmd[:80] + "…") if len(cmd) > 80 else cmd
        try:
            answer = await asyncio.to_thread(input, f"\nsadhan wants to run [{category}]: {label}\n  Allow? [y/N] ")
        except EOFError:
            return "approval prompt ended (no stdin); auto-denied"

        return None if answer.strip().lower() in ("y", "yes") else "user declined"

    host.before_tool(bash_approval)
