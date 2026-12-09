# Contributing to Sadhan

Sadhan welcomes bug fixes, documentation improvements, and proposals grounded in a terminal workflow. A small reproduction or a clear example of the task you are trying to complete is often enough to start.

## Report a bug or request a feature

1. [Search existing issues](https://github.com/GaureshArt/sadhan/issues), including closed issues. If you find the same problem, add any details that help reproduce it.
2. Open the [issue chooser](https://github.com/GaureshArt/sadhan/issues/new/choose) and select **Bug report** or **Feature request**.
3. For a bug, include the command or UI actions, expected and observed behavior, Linux distribution, Python version, Sadhan version or Git commit, and relevant model route. Note whether you used the terminal UI, plain mode, or a one-shot prompt.
4. For a request, describe the task, what you do today, and one example of the desired result. For a larger change, an issue is a good place to discuss the design before investing in an implementation.

Use synthetic prompts and minimal sample files when possible. Remove API keys, authorization headers, private URLs, and personal data from logs and screenshots. If you suspect a vulnerability, use the repository’s private **Report a vulnerability** option when available, or contact the maintainer privately before sharing sensitive details.

## Set up a development checkout

Fork the repository on GitHub, clone your fork on Linux, and run the following from the repository root. You need Bash, Git, Python 3.12 or newer, and uv.

```bash
uv sync --locked
git switch -c fix/session-picker
uv run sadhan --help
```

To try a change interactively, point Sadhan at a small disposable project directory. Choose a tool-capable model you can access. Project plugins load only when explicitly enabled for that launch.

## Make and verify a change

- Keep the diff focused on the behavior described in the issue. Preserve existing CLI and session behavior unless the change calls for updating it.
- For a bug fix, add or update a regression test when practical. Mock provider responses and use temporary project directories for session, file, and skill tests.
- Update the README when a command, default, configuration option, or user-visible workflow changes. Keep dependency changes in sync with `uv.lock`.

Run these checks from the checkout:

```bash
uv run ruff check .
uv run python -m pytest -q
uv run python -c "import sadhan.__main__"
```

For terminal UI changes, also exercise the affected flow with the keyboard. For a provider change, distinguish mocked request checks from any live provider verification in your PR.

## Open a pull request

Push your branch to your fork and open a PR against Sadhan’s default branch. Give it a title that describes the user-visible change. In the description, link the relevant issue if there is one, explain the previous and new behavior, and list the checks you ran. A short terminal capture or before-and-after example helps reviewers evaluate an interactive change.

Before submitting, inspect `git diff --cached`. Keep local session transcripts, API keys, virtual environments, and personal plugin configuration out of the patch.
