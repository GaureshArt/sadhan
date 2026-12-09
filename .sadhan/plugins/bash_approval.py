"""Compatibility with checkouts that previously supplied the Bash approval hook here."""

from sadhan.hooks import bash_approval


def register(host):
    # Startup already registered the hook with the active UI's confirmation callback.
    if not any(getattr(hook, "__module__", None) == bash_approval.__name__ for hook in host.before_tool_hooks):
        bash_approval.register(host)
