# Sadhan

**An open-source coding agent for the Linux terminal.** Bring a model that can call tools, point Sadhan at a repository, and follow the work from the first file read to the final test run. You can inspect diffs, steer a task while it runs, and pick up the conversation tomorrow.

[Quick start](#quick-start) · [Architecture](#architecture) · [Commands](#commands) · [Models and keys](#models-and-keys) · [Working in the terminal](#working-in-the-terminal) · [Run limits](#limit-a-run) · [Benchmarks](#benchmarks) · [Contributing](CONTRIBUTING.md)

## Quick start

You'll need **Linux, Bash, Git, Python 3.12+** and a model that supports tool calls. Sadhan is in alpha. Start in a project you trust. [Bash runs with your permissions](#execution-and-trust).

### Install the published release

From your project directory, install [Sadhan from PyPI](https://pypi.org/project/sadhan/) in a virtual environment.

```bash
python3 -m venv ~/.venvs/sadhan
source ~/.venvs/sadhan/bin/activate
python -m pip install --upgrade --pre sadhan
sadhan --help
sadhan
```

### Install from source

This guide covers `0.1.0a3`. Use a source checkout to try changes before they reach PyPI. Start in a fresh shell with [uv](https://docs.astral.sh/uv/getting-started/installation/) installed.

```bash
git clone https://github.com/GaureshArt/sadhan.git
cd sadhan
uv sync --locked
source .venv/bin/activate
sadhan
```

Use `sadhan --cwd /path/to/project` to work in another repository. For a command available outside the virtual environment, run `uv tool install --editable .` from the checkout.

### Try a first task

1. Type `/models`, search for a model you can access, press **Enter** and [choose credentials](#models-and-keys). You can also [run a local model](#use-a-local-model-with-ollama).
2. In a repository with a README, try the prompt below. Expand a tool row to see what Sadhan read.
3. Ask a follow-up, or type `/exit`. Next time you launch Sadhan in this project, `/continue` opens the latest transcript.

> Read @README.md and find the smallest test command that checks this project. Explain what it covers. Leave the files unchanged.

## Architecture

![Sadhan’s agent loop connects the terminal to a model through LiteLLM. Tool calls pass through hooks and return results to the loop. Events update the terminal and save committed messages.](docs/architecture.svg)

Suppose you ask Sadhan to fix a failing test. Each trip through the loop gives the model fresh evidence about the repository.

1. **Prepare the request.** The [entry point](src/sadhan/__main__.py) expands skills and [file mentions](src/sadhan/mentions.py). The [agent](src/sadhan/agent.py) checks the run limits and asks the [compactor](src/sadhan/compaction.py) whether older turns need summarizing.
2. **Ask the model.** The [provider adapter](src/sadhan/provider.py) sends the conversation and available tool schemas through LiteLLM. A temporary [progress note](src/sadhan/progress.py) includes step and tool counts, cost information and remaining limits. The model might request a Bash command to reproduce the failure.
3. **Check and execute.** A cutoff or malformed tool reply triggers [bounded correction](#when-a-model-reply-fails) before any calls run. For each call in order, the agent looks up the tool in the [registry](src/sadhan/tools/registry.py), validates its arguments and runs [approval hooks](src/sadhan/hooks/bash_approval.py). The command output or the reason for a denial goes back into the conversation.
4. **Use the result.** The next request includes that evidence and, on supported routes, [reasoning from the latest tool request](#reasoning-across-tool-calls). The model can inspect the source, propose an edit, rerun the test or answer. A valid final reply ends the loop unless you've queued [steering](#steer-a-running-task).

The dashed arrows show [events](src/sadhan/event.py). The [terminal](src/sadhan/tui.py) displays streamed output as it arrives. The [session recorder](src/sadhan/sessions.py) writes committed messages to JSONL so you can resume the conversation.

[Open the full diagram](docs/architecture.svg) · [Read the design notes](https://blog.gauresh.art/demystifying-ai-harnesses)

## Commands

Type `/` in the terminal UI to search built-in commands and installed skills by name or description. Use ↑/↓ to move, Enter to select, and Esc to dismiss. During a run, Esc cancels the active task.

| Command | What you can do |
| --- | --- |
| `/help` | Browse commands, keyboard shortcuts and examples. Use PgUp/PgDn to scroll and Esc to close. |
| `/git` | Review branch status, staged and unstaged change summaries and five recent commits. |
| `/commit [message]` | Preview the staged diff and confirm a local commit. Omit the message for a filename-based suggestion. |
| `/plan` | Toggle read-only planning for the agent. The header shows PLAN while enabled. |
| `/tasks` | Inspect the latest model-reported checklist, even during a run. |
| `/doctor` | Check local setup, credential selection, clipboard support, limits and session storage offline. |
| `/context` | Estimate how much space instructions, prompts, files, images and tool results occupy. |
| `/retry` | Confirm a new attempt using the failed run's recorded results. |
| `/notify` | Toggle a TUI alert and terminal bell for runs lasting at least 10 seconds. |
| `/fork` | Branch through the latest answer. Use `/fork list` to choose an earlier answer with `/fork N`. |
| `/checkpoints` | List recent file tool checkpoints for this session, newest first. |
| `/new` | Start a new conversation with fresh context, Bash state, usage counters and session budget. Keep your selected model and preferences. |
| `/clear` | Clear the visible chat. Keep the model context, prompt history, spending and saved transcript. |
| `/copy` | Copy the most recent assistant text, even after clearing the screen. |
| `/export` | Write conversation text to a new Markdown file in `.sadhan/exports/`. |
| `/stats` | Review the current session’s runs, steps, tool calls, failures, model time, token usage and spending. |
| `/compact` | Ask the current model to summarize older turns while keeping the most recent turn intact. |
| `/init` | Preview project instructions and confirm creation of `AGENTS.md` in the project root. |
| `/diff` | Inspect the latest checkpoint or use `/diff N` for an older one. |
| `/undo` | Review and confirm reverting the latest checkpoint. |
| `/config` | Set output tokens, temperature, step and tool limits, timeout and run/session budgets in the TUI. |
| `/models` | Choose a model, reasoning effort, token limits and credentials. |
| `/sessions` | Filter sessions in this project by title or ID. Enter opens a session. F2 renames it. |
| `/continue` | Open the session with the most recently updated transcript in this project. |
| `/resume` | Pick a saved conversation from the current project and continue it. |
| `/skills` | Browse project skills, preview their instructions or description, and insert a skill into the prompt. |
| `/review Focus on error handling` | Invoke a project skill named `review` with an optional request. |
| `/exit` | Quit Sadhan. Ctrl+D also exits the terminal UI. |

### Plan and follow a task

Toggle `/plan`, then ask **“Read @src/main.py and propose a fix with tests.”** Sadhan limits model tool calls to the built-in file reader, glob and grep. Bash, web requests through tools, edits and plugins are unavailable to the model. User-issued local commands such as `!git status` still work. Toggle `/plan` again and ask Sadhan to implement the plan. This mode lasts until you switch it off or exit the TUI.

During regular multi-stage work, the model can publish a checklist. The live indicator shows the completed count and current task. Use `/tasks` to see all items. Progress reflects the model's updates and can be absent or incomplete. Completion alerts are on by default for long runs. Terminal settings control whether the bell is audible.

After a run error, `/retry` asks for confirmation and continues in the same conversation and mode. Sadhan includes previous results without replaying tool calls itself. The model can still request tools again. Check partial changes first. Run limits restart while session charges remain. Retry is available until the next run or session change.

Use `/fork list` and then, for example, `/fork 2` to copy the transcript through the second assistant answer, including attachments and tool results. The fork has fresh Bash state, statistics, checkpoint history and spending. Both conversations share the same workspace. Forking does not restore files.

`/doctor` skips live authentication and model checks. `/context` uses approximate local counts, which can differ from provider usage.

### Developer tools

- **Search.** Ask Sadhan to find files with `glob` or search literal text with `grep`. Both run locally without Bash. Use `pattern` for a filename or project-relative glob such as `src/**/*.py`, `path` for a directory and `query` for the text to find. Grep supports `ignore_case`. Search skips symlinks, common dependency and cache directories, and protected paths. Narrow large searches when results are capped. With native search enabled, Sadhan redirects common agent Bash searches such as `rg`, `grep` and `find` to these tools. Bash still runs with your operating-system permissions.
- **Read.** Ask for lines 20–60 with line numbers. The `read_file` tool accepts inclusive, one-based `start_line`, `end_line` and optional `line_numbers`. Character offsets remain available separately.
- **Diagnostics.** The model can call `diagnostics` with up to ten project paths after a group of edits. This checks syntax for Python, JSON, TOML and JavaScript (Node required). It treats `.js` and `.mjs` as modules and `.cjs` as CommonJS. No hook runs on each write. Run project lint, type checks and tests for deeper verification.
- **Dev servers.** Ask the agent to start a server and run checks in the same turn. The agent's Bash tool recognizes common startup commands like `npm run dev`, or it can set `background=true` for other watchers. Up to four jobs can run alongside the persistent foreground shell. Each starts in the project root with a separate environment. Use `job` with the returned ID to inspect the latest 16 KiB of output, or add `stop=true` to stop it. Sadhan stops managed process groups when a run finishes, fails or is cancelled. Avoid detached processes, which can escape group cleanup. User-entered `!` commands still run in the foreground.
- **Git.** Stage specific files with `!git add -- path`, inspect `/git`, then enter `/commit Fix input handling`. Review the staged diff before pressing **y**. Git hooks can run. Sadhan rechecks the preview before committing and never pushes automatically. Use a trusted repository.

#### Exclude project files

A project-root `.sadhanignore` can contain the following patterns.

```text
.env
.env.*
*.pem
private/
src/**/generated/
```

One pattern per line. Blank lines and lines starting with `#` are ignored. A name matches at any depth, paths with slashes start at the project root, and `**` matches zero or more directories. Negation is unsupported. Limits are 16 KiB and 128 patterns of up to 256 characters each.

Rules apply to built-in file reads and writes, discovery, file mentions, automatic project instructions and diagnostics. **Bash, Git, plugins, skills and existing transcripts are outside this filter.** Keep credentials outside the workspace.

### Review and undo changes

In the TUI, use `/diff` after a task to see what changed. Open `/undo` to review which files will be restored or deleted. Press **y** to proceed or **n** or **Esc** to cancel.

- Each checkpoint covers one turn’s built-in `edit_file` and `write_file` calls. Sadhan keeps the original text, including pre-existing uncommitted edits. It removes files created by those tools when you confirm undo.
- Bash, plugins and other external changes are outside the checkpoint. Use `!git status --short` and `!git diff` to inspect your working tree separately. Undo leaves Git history, the index, conversation and charges intact.
- With file tools enabled, Sadhan saves up to five recent edit turns per project and session under `~/.sadhan/checkpoints/` (32 MiB combined per stack). Snapshots contain plaintext file contents. Keep this directory private. Resume the same session to access them after restarting. Read-only turns leave the latest checkpoint available. Use `/undo` repeatedly to revert newest first.
- Large previews can be shortened. If the checkpoint exceeds 8,388,608 characters or files change between edits, Sadhan disables undo for that checkpoint.
- Sadhan checks all tracked paths before restoring them and checks each again before writing. A conflict during the initial check leaves every file alone. If a later write fails, Sadhan reports how many files it already restored.

### Manage context and sessions

Most commands require an idle TUI prompt. Use `/tasks` during a run to inspect progress. Built-in command names are reserved for Sadhan. Use a different name for conflicting project skills.

- **`/init`** inspects common directories, manifests and lockfiles locally. It runs no project scripts and never replaces an existing `AGENTS.md`. Review the draft before confirming.
- **Project instructions** load automatically from `AGENTS.md` in the working directory (`--cwd`) at the start of each run, including after `/resume`. Changes apply on your next prompt. Sadhan checks file read hooks and sends the guidance to the selected model without adding it to saved history. Keep secrets out of this file. Use a regular UTF-8 file up to 16 KiB. Sadhan skips symlinks, hard-linked files and parent or nested directories.
- **`/compact`** asks for confirmation before a potentially billable summary request. Run and session limits apply. Short conversations, failed summaries and summaries that would increase context leave the original messages in place. Compaction affects active context only. Resuming reloads the saved transcript.
- **`/stats`** includes reported model usage for retries and summaries. Cache and reasoning counts show how many responses supplied those details. Older sessions can have partial statistics. Run time measures agent turns, while model response time includes separate manual summaries.
- **`/export`** creates a private text-only Markdown file with a unique name. It includes the conversation even after `/clear` or `/compact`. Tool output, embedded images and automatically expanded file excerpts are omitted. Prompts and replies may still contain sensitive information. Review the file before sharing.

### Run a local Bash command

At an idle interactive prompt, type `!git status --short` or `! pwd` and press Enter. Sadhan displays the combined output and exit code when the command finishes. The command and output stay out of the model conversation and saved session. This works in the terminal UI and interactive `--plain` mode. One-shot and piped prompts reject `!` commands.

Each command runs in a fresh Bash shell starting in the project directory. Use `!cd src && ls` to change directory and list files in one command. File changes persist and can be seen by the agent. Normal Bash approval hooks and timeouts apply. In the terminal UI, Esc cancels the command.

### Other ways to run

```bash
sadhan --plain                            # Line-oriented interactive prompt
sadhan "Summarize the working-tree diff"  # Run one task and exit
sadhan --continue                         # Open the latest saved session in this project
sadhan --resume SESSION_ID                # Open a specific session
sadhan --help                             # Show all CLI options
```

In plain mode, use `/models MODEL [EFFORT]`, `/sessions open ID`, or `/sessions rename ID NEW TITLE`. One-shot mode returns a nonzero exit code on failure and denies Bash commands that require interactive approval.

## Models and keys

Sadhan uses LiteLLM. The initial route is `openrouter/deepseek/deepseek-v4.1-flash-1017`. For OpenRouter, you can set `OPENROUTER_API_KEY` in the launching shell or select a key interactively in `/models`.

After you confirm a selection in `/models`, Sadhan remembers the model and reasoning effort in `~/.sadhan/config.json` across projects and restarts. This file stores only references for selected keys. It contains no API key values or API bases. Pass `--api-base` again if you use a custom endpoint. Use `--model` or `--effort` to override the selection for one launch. A different model starts with default effort unless you specify one.

### Find a model

The picker queries OpenRouter for chat models that advertise tool support. It prioritizes exact IDs and popular routes. If discovery fails, Sadhan keeps the bundled LiteLLM catalog and adds a shortlist of OpenRouter models. A listing doesn't guarantee access with your key. Ollama and custom API bases skip the live OpenRouter lookup.

The **Input → Output** columns show the formats each model advertises. Highlight a row to see the full model ID and format names. `Img` means image input or output, `Vid` means video, and `Aud` means audio. Narrow columns use initials. A question mark indicates an unknown format. Sadhan currently accepts text and image prompts.

The default labels work without a patched font. If your terminal is configured to use Nerd Fonts v3, you can opt into outline icons with `SADHAN_ICONS=nerd sadhan`.

Search for `vision` or `in:image` to find models for screenshots. Combine filters with names, such as `openrouter vision` or `out:image` for image output.

Try searching for `z-ai/glm-5.3-flash` or launch the route directly with provider credentials already configured.

```bash
sadhan --model openrouter/z-ai/glm-5.3-flash
```

| In `/models` | Action |
| --- | --- |
| Type a name or ID | Filter by provider, model, or both. Check the full route below the list. |
| **Shift+↑/↓** · **↑/↓** | Move between providers and models. A dot marks the active model. |
| **Tab** | Cycle the reasoning efforts supported by the model. |
| **F2** | Set the context window and maximum output tokens. Press Enter after each field. |
| **Enter** | Choose credentials for the highlighted model. |

### Choose credentials

Check the route before selecting a key. For example, `gpt-4o` uses OpenAI and `openrouter/openai/gpt-4o` uses OpenRouter.

| Credential choice | When to use it |
| --- | --- |
| **Use provider default credentials** | Let LiteLLM use the provider’s configured authentication. For OpenRouter this commonly reads `OPENROUTER_API_KEY`. |
| **Environment** | Select a configured environment variable by name. |
| **Paste a new API key** | Enter a name such as `Work`, press Enter, then paste into the masked field. Choose **Use for this session** to keep the key until exit. |
| **Session / Saved** | Reuse a named key for the selected provider and endpoint. Reusing a name when adding a new key replaces the key in that store. |

To keep a new key after restarting, check **Save in desktop keyring** and click **Save and use key**. From the API key field, press **Tab**, **Space**, then **Enter** to do the same with the keyboard. **Esc** cancels.

Sadhan remembers the last **Saved** or **Environment** selection for each provider and endpoint. On startup it looks up the current value in the desktop keyring or environment. If that selection is unavailable, choose a key in `/models` before sending a request. **Use provider default credentials** clears the remembered choice for that endpoint. Session-only keys expire on exit and leave the previous saved choice unchanged.

If authentication fails, reopen `/models` and choose another key. The next model request checks access. Persistent key storage uses the Linux Secret Service desktop keyring. On a headless machine, use an environment variable or a session-only key.

### Context and output tokens

| Setting | What it controls | Default |
| --- | --- | --- |
| `--context-window` | Capacity used to decide when to summarize older conversation turns | Detect from model metadata |
| `--max-output-tokens` | Maximum tokens the model can generate in a single response | Provider default |

Open `/config` to change settings for the next prompt. For models that require an explicit output limit, try **4096** within the model’s allowance. Leave temperature blank for provider defaults, especially on reasoning models. Press **Enter** to apply or **Esc** to cancel. Sadhan saves these preferences in `~/.sadhan/config.json`. Temperature and output tokens are specific to each model. Run limits and budgets apply across projects. Explicit command-line flags override saved values for that launch. Saving again persists the displayed values.

Use **F2** to override these settings for a model. Leave a field blank for automatic behavior. Switching models restores the selected model’s saved output limit unless overridden by a launch flag or F2. In plain mode, `/models openrouter/z-ai/glm-5.3-flash default auto 16384` keeps automatic context detection and requests up to 16,384 output tokens. Use `auto auto` to clear both overrides.

### Reasoning across tool calls

When a model asks to run a tool, Sadhan can return the provider's reasoning data with the tool result. This lets the model continue its work after reading a file or running a command. OpenRouter routes can supply structured reasoning details. DeepSeek routes also support reasoning text.

Sadhan keeps this data in memory for the latest valid tool request and sends it only to the same model and API base. Steering the agent or ending the run clears it. Resuming a saved session restores the conversation without this reasoning data.

### Use a local model with Ollama

With an Ollama server running, pull a tool-capable model and select its local route explicitly.

```bash
ollama pull qwen3.5:4b
sadhan --model ollama_chat/qwen3.5:4b --no-web
```

For a remote Ollama server, add `--api-base http://HOST:11434`. To enable context compaction for Ollama, pass `--context-window` with the token limit configured on that server.

## Working in the terminal

[File mentions](#files-history-and-context) · [Steering](#steer-a-running-task) · [Images](#use-images) · [Prompt history](#recall-a-prompt) · [Web tools](#web-search-and-page-reading) · [Skills and plugins](#extend-sadhan)

### Files, history, and context

File-change rows show the project-relative path and line counts. Green `+` lines show additions and red `-` lines show removals. Small changes open automatically as you work. Expand larger edits or changes in a resumed conversation to inspect the preview.

- **File mentions.** Type `@src/main.py` or `@"docs/my notes.md"` to include a file in your prompt. Type `@` to browse the project, then type part of a filename to search subdirectories. Use ↑/↓ to highlight a result and Enter, Tab, → or a click to insert it. Select a directory to browse inside it. Click a file or image label in a sent prompt to copy its project path in terminals that allow clipboard access. Esc dismisses the list. You can also type the full path directly. Each prompt can mention up to five files. The first page of each file becomes part of the provider request and the saved conversation.
- **Sessions.** Transcripts live in `.sadhan/sessions/` under the selected project. The first prompt supplies the default title, and manual renames take precedence. Resume restores the conversation history. A new Sadhan process starts a fresh Bash shell. If a transcript write fails, Sadhan keeps the conversation open and displays a persistent warning. Export or copy unsaved messages before quitting. Session switching is blocked while saving has failed.
- **Context window.** The terminal shows estimated usage and capacity when available. Sadhan checks model metadata, including OpenRouter’s catalog for missing route limits. At 80% estimated usage by default, it attempts to summarize earlier turns while keeping recent messages. Use `--context-window 32768`, for example, to match a custom deployment or supply a missing limit.

### Steer a running task

While Sadhan is working in the terminal UI, type a correction and press **Enter**. For example, while tests are running, send **“Explain the failure before editing any files.”** The prompt shows how many messages are queued and previews the latest one.

Sadhan lets the current tool or model response finish, skips any tools from that response that haven't started, then sends the tool results and your messages in order on the next model request. Even if the model was writing a final answer, Sadhan continues within the same run. Steering can't undo work already performed.

- You can queue up to 8 messages totaling 16,000 characters. If a message won't fit, it stays in the prompt. You can include `@file` mentions. Wait for the run to finish before using slash commands or skills.
- **Esc** cancels the run. If the run stops with messages still queued, Sadhan returns them to the prompt for review. If you're already typing, it preserves your draft and displays the unsent messages in the transcript. Queued messages stay in memory until committed to the conversation.
- Steering is available in the terminal UI only. In a Bash approval dialog, **Enter** still denies the command.

### Write or paste a multiline prompt

In the terminal UI, **Enter** sends the prompt. **Ctrl+J** inserts a new line. **Shift+Enter** also works in terminals that report it separately from Enter.

Use **Ctrl+C** to copy selected text and **Ctrl+V** to paste text or an image. Your terminal's normal paste shortcut also works for text. With bracketed paste, Sadhan inserts the entire block at the cursor or replaces the selection, keeping indentation and line breaks. Review it before pressing Enter. The editor grows to eight visible lines, then scrolls. These controls also work while steering.

### Recall a prompt

Press ↑ on the first visible row of a prompt to recall older prompts and ↓ on the last row to move forward. Within a prompt, the arrows move between lines, including wrapped lines. Moving past the newest prompt restores your unfinished draft. Edit a recalled prompt before pressing Enter to send it. When a picker is open, the arrows move through its results.

History holds up to 100 prompts from the current conversation, including steering messages. It skips consecutive duplicates, built-in commands and local `!` commands. Reopening a saved session restores its prompts. Older sessions may omit prompts that included file excerpts or skill instructions.

### Use images

Choose a vision model with `/models`. Sadhan checks the discovered model formats, LiteLLM’s vision flag or the selected Ollama model's capabilities.

| Prompt input | Terminal UI | Plain mode and one-shot CLI |
| --- | --- | --- |
| Text | Type or paste | Type or pass a prompt |
| Project image | Type `@screen.png` | Include `@screen.png` in the prompt |
| Clipboard image | Press **Ctrl+V** | Save the image in the project and mention it with `@` |

With a vision model, send an image alone or combine images and text. For example, try **Compare @before.png with @"screens/after login.png" and explain why the button moved.** Ctrl+V accepts raw images and local image files copied together from a file manager. Files are attached as a single batch. Plain text paths stay text. Clipboard images can be attached before selecting a vision model. If vision support is unavailable or unknown, the TUI keeps the draft and offers **Choose vision model**. Unsupported project image mentions are skipped with a notice.

Click an attachment label to select it, then press **Ctrl+C** to copy the image. With no selection, Ctrl+C copies the latest attachment. You can also click an embedded image label in the transcript and press Ctrl+C. Click **×** to remove a draft image, or press **Backspace** at the start of the prompt to remove the last attachment. Press Enter to send. You can also attach images while steering.

Desktop clipboard access uses `wl-paste` and `wl-copy` from `wl-clipboard` on Wayland or `xclip` on X11. If the terminal intercepts Ctrl+V, save the image in the project and type **“Explain the layout issue in @screen.png”**. Project image mentions also work in plain mode and one-shot prompts. They use the file approval hooks and are disabled by `--no-files`.

- Attach up to four PNG, JPEG, WebP or GIF images per prompt, each up to 8 MiB and 16 megapixels. Sadhan sends the first frame as PNG, removes embedded metadata and limits the longest edge to 2,048 pixels. The resulting PNG must also fit within 8 MiB.
- When a chat model returns an image, Sadhan displays a colored terminal preview for embedded images or a link for HTTPS results. It doesn't fetch remote images automatically.
- **Privacy.** Sent images and generated images or links are stored in the project's session transcript. Resuming the conversation can send earlier input images to the selected vision model. Check screenshots for secrets before submitting.

### Web search and page reading

Open `/models` and search for **TinyFish** or press **Ctrl+T**. You can also enter `/models tinyfish` directly. Choose an existing key or paste a new one in the masked field. A saved TinyFish key is reused on startup when web tools are enabled. The change takes effect immediately without switching chat models. Choose **Disable web tools for this session** to turn both tools off.

For automatic setup, set `TINYFISH_API_KEY` in your shell before launching Sadhan. Without a key, web tools stay disabled silently. The model can then use `web_search` to find results and `web_fetch` to read a public page as Markdown. Try **“Find the official documentation for the failing API and compare it with our usage.”**

Use `--no-web` to omit both tools. Use `--no-files` to disable the built-in file tools, project file mentions and automatic `AGENTS.md` loading. Bash remains available in both cases.

## Limit a run

```bash
sadhan --max-steps 50 --max-tool-calls 80 --timeout 900 --max-cost 0.05 "Fix the failing test"
```

Each agent step receives a temporary status note with the current step, remaining steps, tool calls, and any configured tool or time budget. It includes estimated context use when available. The note stays out of saved history. As limits approach, Sadhan prompts the model to prioritize verification and leave time to answer.

Limits reset when you start a new run. Steering shares the current run's remaining limits. One step is one agent iteration, including a retry. A step can request several tools. The default is 100 steps. The other limits are optional.

| Flag | Limit per run |
|---|---|
| `--max-steps` or `--max-iterations` | Agent iterations, separate from any summarization requests |
| `--max-tool-calls` | Individual tool attempts, including blocked calls |
| `--timeout` | Elapsed seconds during the agent run, including tools, approvals and retry delays |
| `--max-cost` | USD threshold per run, including summarization |
| `--max-session-cost` | USD threshold per conversation including saved charges |

In `/config`, set **Run budget** to `0.05` and **Session budget** to `0.20` to allow up to $0.05 per prompt within a $0.20 conversation budget. The smaller remaining allowance applies before each request. Switching models keeps the same total. Opening another conversation uses its own total. Sadhan saves individual charges alongside messages in the project’s session transcript. Resuming or continuing a session restores its spending, including estimated charges, and applies the current session limit. Each new prompt starts with a fresh run budget.

Older transcripts lack pricing history. If the total is unknown or partial, a session budget blocks further requests. Start a fresh session for a new budget, or clear the session limit in `/config` to continue with only a run limit.

Sadhan tracks cost per run, including summarization and response corrections, even without a spending limit. The model receives the running total and any remaining budget each step. The terminal displays updated totals after requests. A `~` marks totals that include LiteLLM estimates. If pricing is unavailable, uncapped runs continue with an unknown or partial total. With either budget enabled, missing pricing stops the run. A request can exceed the threshold before its cost is known. Failed or interrupted requests can also incur charges without reporting usage. Set a separate spending limit on your provider key for billing protection.

### Recovering from tool failures

For bug fixes, Sadhan is prompted to trace the failure to its source, check which callers are affected and make the smallest change that covers those paths. When an existing test fails after an edit, the agent is asked to investigate the edit first and explain any independent evidence for changing the test. These instructions guide the model. Review the final diff and test results before accepting a change.

Sadhan includes the available tool names after an unknown call, identifies invalid arguments, and suggests checking for partial effects after a timeout. A nonzero shell exit is evidence for the model to interpret. It does not automatically count against the tool error limit.

When a recent action repeats with the same output or nonzero exit code, Sadhan prompts the model to reuse the result or change its approach. A successful file edit or new user direction clears the recent action list. These hints never block a tool call.

### When a model reply fails

Sadhan discards an invalid response before running any of its tools. It can request **up to three consecutive corrections** within the remaining run limits. A valid reply resets that count. Each retry consumes a step and can incur provider charges.

| What happened | How Sadhan responds |
| --- | --- |
| The provider reports a length cutoff | Requests one smaller tool call or a short answer. A cutoff takes precedence over incomplete JSON. |
| Tool arguments are malformed | Requests one JSON object matching the tool schema, with quoted keys and escaped strings. |
| A tool name is missing | Reports the missing name and requests a structured call. |

If replies repeatedly end early, check **F2** or `--max-output-tokens`. A larger output allowance can help when the model supports it. Sadhan keeps your chosen cap during retries.

## Execution and trust

**Run Sadhan in a workspace you trust.** Bash runs with your operating-system permissions. The project directory is its starting directory, and the shell can access files elsewhere that your account can access. Disabling the file or web tools leaves Bash available.

- **Shell state.** The agent’s Bash shell keeps its working directory and exported variables between tool calls. A timeout or interruption restarts it. Sadhan filters environment variables that look like credentials before starting the shell.
- **Approvals.** A built-in hook checks specific command patterns, including privilege escalation and file deletion such as `rm file`, `rmdir`, `unlink` and `find -delete`. Press **Y** to allow a flagged command once, or **N** or **Enter** to deny it. Review changes even when no prompt appears.
- **Project data.** Prompts, file contents, images and tool output can reach the selected provider and appear in local transcripts. Review session files before sharing them.

## Extend Sadhan

### Markdown skills

To create a project command named `/review`, save the following instructions in `.sadhan/skills/review/SKILL.md`.

```markdown
---
description: Review the working-tree diff for regressions.
---
Read the diff. For each finding, identify the affected file and explain how a user would encounter the problem.
```

Run `/review Focus on error handling` to apply the instructions with a specific request. Use `/skills` to browse the project’s other procedures.

Use 1–64 lowercase letters, digits, or hyphens for the skill name, beginning with a letter or digit. Built-in command names are reserved. Skill files support up to 16 KiB of UTF-8 text. A single-line description of up to 200 printable characters lets Sadhan advertise the skill to the model. At startup it advertises up to 32 described skills in alphabetical order.

### Python plugins

Plugins extend the runtime through `register(host)`. A plugin can register a tool with `host.add_tool(...)` or intercept tool calls with `host.before_tool(...)`. Personal plugins in `~/.sadhan/plugins/` load at startup. To load trusted project plugins from `.sadhan/plugins/`, launch with `--allow-project-plugins`. Python executes at import time with your account’s permissions.

[Plugin host](src/sadhan/plugins.py) · [Built-in approval hook](src/sadhan/hooks/bash_approval.py)

## Benchmarks

The [SWE-bench Lite guide](benchmarks/swebench/README.md) covers Docker setup, running one issue, collecting a patch and grading it with the official harness. Once the task checkout and image are ready, verify the environment without calling a model.

```bash
uv run --locked benchmarks/swebench/runner.py --instance-id sympy__sympy-20590 --dry-run
```

A generated patch still needs evaluation. Check `metrics.json` for `evaluation_ready` and inspect `agent.log` if a run stops early. A `partial_patch` means edits were captured before the agent finished. Only the grader can tell you whether the issue was resolved.

## Issues and contributions

Found a bug or have a feature in mind? Search existing issues first. For a bug, include a minimal reproduction and the model route. For a feature, describe the task you want to complete and what success would look like. Remove credentials and private project data from examples. [Search issues](https://github.com/GaureshArt/sadhan/issues) · [Open an issue](https://github.com/GaureshArt/sadhan/issues/new/choose) · [Contributor guide](CONTRIBUTING.md)

Sadhan is distributed under the [MIT License](LICENSE).
