CONTROLS = {i: "�" for i in (*range(32), *range(127, 160)) if i not in (9, 10)}


def plain(value: str) -> str:
    return value.translate(CONTROLS)


BUILTIN_COMMANDS = {
    "commit": "Preview staged changes and confirm a local commit · /commit [message]",
    "git": "Review local status, change summaries and recent commits",
    "checkpoints": "List saved edit turns · /diff N previews a checkpoint",
    "fork": "Branch chat after latest answer or /fork N · /fork list",
    "notify": "Toggle completion alerts and the terminal bell for long runs",
    "retry": "Continue a failed run from its recorded results",
    "context": "See estimated token usage by context source",
    "doctor": "Check local setup without contacting providers",
    "tasks": "Inspect the latest model-reported task checklist",
    "plan": "Toggle read-only planning for agent requests",
    "models": "Choose a model and reasoning effort",
    "config": "Set tokens, temperature, run limits and session budget",
    "sessions": "Open or rename a saved session",
    "resume": "Choose a saved session in this project",
    "continue": "Open the most recently active session",
    "skills": "Browse installed project skills",
    "help": "Show commands, shortcuts and examples",
    "clear": "Clear the screen and keep conversation context",
    "copy": "Copy the latest assistant response",
    "export": "Save chat text to a private Markdown file",
    "new": "Start a fresh conversation and reset Bash",
    "stats": "Show session usage, performance and spending",
    "compact": "Summarize older turns in the active context",
    "init": "Preview and create project instructions in AGENTS.md",
    "diff": "Review the latest file tool checkpoint",
    "undo": "Confirm rollback of the latest file tool checkpoint",
    "exit": "Quit Sadhan",
}
