# Sadhan

Sadhan is a terminal coding agent for Linux. Describe a task in text, attach screenshots with a vision model, or combine both in one prompt. Follow the conversation as the model reads files, proposes edits, runs Bash commands, and uses their output to decide what to do next. You can inspect tool results as they arrive and resume the conversation later.

**Status:** Alpha · **Runtime:** Python 3.12+ · **License:** MIT

[Quick start](#quick-start) · [Images](#use-images) · [Steering](#steer-a-running-task) · [Commands](#commands) · [Models and keys](#models-and-keys) · [Architecture](#architecture) · [Contributing](CONTRIBUTING.md)

## Quick start

You need Linux, Bash, Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and access to a model that supports tool calls. From a terminal, install Sadhan from source and open it in its own checkout for a first run.

```bash
git clone https://github.com/GaureshArt/sadhan.git
cd sadhan
uv sync --locked
source .venv/bin/activate
sadhan
```

1. Type `/models`. Search for a model your account can use, press Enter, and choose credentials. The startup model is `openrouter/deepseek/deepseek-v4.1-flash-1017`.
2. Try **“Read @pyproject.toml and explain how this project installs the sadhan command.”** Expand a tool row to inspect what the agent read.
3. Type `/exit`, start `sadhan` again in the same directory, and choose `/resume`. Search for words from your first prompt to reopen the conversation.

To work on another repository, run `sadhan --cwd /path/to/project`. To make the command available outside the activated environment, run `uv tool install --editable .` from the Sadhan checkout.

### Write or paste a multiline prompt

In the terminal UI, **Enter** sends the prompt. **Ctrl+J** inserts a new line. **Shift+Enter** also works in terminals that report it separately from Enter.

Use your terminal's paste shortcut (often Ctrl+Shift+V on Linux). With bracketed paste, Sadhan inserts the entire block at the cursor or replaces the selection, keeping indentation and line breaks. Review it before pressing Enter. The editor grows to eight visible lines, then scrolls. These controls also work while steering.

### Use images

Choose a vision model with `/models`. Sadhan checks LiteLLM's vision flag or the selected Ollama model's capabilities.

| Prompt input | Terminal UI | Plain mode and one-shot CLI |
| --- | --- | --- |
| Text | Type or paste | Type or pass a prompt |
| Project image | Type `@screen.png` | Include `@screen.png` in the prompt |
| Clipboard image | Press **Ctrl+V** | Save the image in the project and mention it with `@` |

With a vision model, send an image alone or combine images and text. For example, try **Compare @before.png with @"screens/after login.png" and explain why the button moved.** With a text-only model or unknown image support, Sadhan skips the images, displays a notice and sends any remaining text. An image-only prompt then makes no model request.

Click a purple label such as `[clipboard-1.png ×]` to remove that image, or press **Backspace** at the start of the prompt to remove the last attachment. Press Enter to send. You can also attach images while steering.

Clipboard images require `wl-paste` from `wl-clipboard` on Wayland or `xclip` on X11. Use your terminal's normal paste shortcut for text. If the terminal intercepts Ctrl+V, save the image in the project and type **“Explain the layout issue in @screen.png”**. Project image mentions also work in plain mode and one-shot prompts. They use the file approval hooks and are disabled by `--no-files`.

- Attach up to four PNG, JPEG, WebP or GIF images per prompt, each up to 8 MiB and 16 megapixels. Sadhan sends the first frame as PNG, removes embedded metadata and limits the longest edge to 2,048 pixels. The resulting PNG must also fit within 8 MiB.
- When a chat model returns an image, Sadhan displays a colored terminal preview for embedded images or a link for HTTPS results. It doesn't fetch remote images automatically.
- **Privacy.** Sent images and generated images or links are stored in the project's session transcript. Resuming the conversation can send earlier input images to the selected vision model. Check screenshots for secrets before submitting.

### Recall a prompt

Press ↑ on the first visible row of a prompt to recall older prompts and ↓ on the last row to move forward. Within a prompt, the arrows move between lines, including wrapped lines. Moving past the newest prompt restores your unfinished draft. Edit a recalled prompt before pressing Enter to send it. When a picker is open, the arrows move through its results.

History holds up to 100 prompts from the current conversation, including steering messages. It skips consecutive duplicates, built-in commands and local `!` commands. Reopening a saved session restores its prompts. Older sessions may omit prompts that included file excerpts or skill instructions.

### Steer a running task

While Sadhan is working in the terminal UI, type a correction and press **Enter**. For example, while tests are running, send **“Explain the failure before editing any files.”** The prompt shows how many messages are queued and previews the latest one.

Sadhan lets the current tool or model response finish, skips any tools from that response that haven't started, then sends the tool results and your messages in order on the next model request. Even if the model was writing a final answer, Sadhan continues within the same run. Steering can't undo work already performed.

- You can queue up to 8 messages totaling 16,000 characters. If a message won't fit, it stays in the prompt. You can include `@file` mentions. Wait for the run to finish before using slash commands or skills.
- **Esc** cancels the run. If the run stops with messages still queued, Sadhan returns them to the prompt for review. If you're already typing, it preserves your draft and displays the unsent messages in the transcript. Queued messages stay in memory until committed to the conversation.
- Steering is available in the terminal UI only. In a Bash approval dialog, **Enter** still denies the command.

### Limit a run

```bash
sadhan --max-steps 50 --max-tool-calls 80 --timeout 900 --max-cost 0.05 "Fix the failing test"
```

Limits reset when you start a new run. Steering shares the current run's remaining limits. One step is one agent iteration, including a retry. A step can request several tools. The default is 100 steps. The other limits are optional.

| Flag | Limit per run |
|---|---|
| `--max-steps` or `--max-iterations` | Agent iterations, separate from any summarization requests |
| `--max-tool-calls` | Individual tool attempts, including blocked calls |
| `--timeout` | Elapsed seconds during the agent run, including tools, approvals and retry delays |
| `--max-cost` | USD threshold for starting another model request, including summarization |

The cost check uses reported response costs or a LiteLLM estimate. If neither is available, the run stops. A request can exceed the threshold before its cost is known. Failed or interrupted requests can also incur charges without reporting usage. Set a separate spending limit on your provider key for billing protection.

### Use a local model with Ollama

With an Ollama server running, pull a tool-capable model and select its local route explicitly. For example:

```bash
ollama pull qwen3.5:4b
sadhan --model ollama_chat/qwen3.5:4b --no-web
```

For a remote Ollama server, add `--api-base http://HOST:11434`. To enable context compaction for Ollama, pass `--context-window` with the token limit configured on that server.

## Commands

Type `/` in the terminal UI to search built-in commands and installed skills by name or description. Use ↑/↓ to move, Enter to select, and Esc to dismiss. During a run, Esc cancels the active task.

| Command | What you can do |
| --- | --- |
| `/models` | Search the LiteLLM catalog, choose a model, cycle available reasoning effort levels with Tab, and select credentials. |
| `/sessions` | Filter sessions in this project by title or ID. Enter opens a session. F2 renames it. |
| `/continue` | Open the session with the most recently updated transcript in this project. |
| `/resume` | Pick a saved conversation from the current project and continue it. |
| `/skills` | Browse project skills, preview their instructions or description, and insert a skill into the prompt. |
| `/review Focus on error handling` | Invoke a project skill named `review` with an optional request. |
| `/exit` | Quit Sadhan. Ctrl+D also exits the terminal UI. |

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

Open `/models` and search by provider, model, or both (for example, `openrouter deepseek`). Use **Shift+↑/↓** or click a provider to browse its models. Use **↑/↓** to highlight a model, **Tab** to change reasoning effort, and **Enter** to choose credentials. A dot marks the active model.

Press **F2** on a highlighted model to set its context window for compaction and maximum output tokens per response. Press Enter after each field, then Enter in the picker to choose credentials. Leave fields blank for automatic context detection and the provider’s default response length. Sadhan does not truncate your prompt to match the context setting.

For session defaults, use `--context-window` and `--max-output-tokens` at startup. Switching models restores those defaults unless you specify new values. In plain mode, `/models MODEL default auto 4096` keeps context detection automatic and requests up to 4,096 output tokens. Use `auto auto` to clear both overrides.

Check the full ID below the list before selecting. For example, `gpt-4o` uses OpenAI and `openrouter/openai/gpt-4o` uses OpenRouter. Your account and endpoint determine which models you can call.

| Credential choice | When to use it |
| --- | --- |
| **Use provider default credentials** | Let LiteLLM use the provider’s configured authentication. For OpenRouter this commonly reads `OPENROUTER_API_KEY`. |
| **Environment** | Select a configured environment variable by name. |
| **Paste a new API key** | Enter a name such as `Work`, press Enter, then paste into the masked field. Choose **Use for this session** to keep the key until exit. |
| **Session / Saved** | Reuse a named key for the selected provider and endpoint. Reusing a name when adding a new key replaces the key in that store. |

To keep a new key after restarting, check **Save in desktop keyring** and click **Save and use key**. From the API key field, press **Tab**, **Space**, then **Enter** to do the same with the keyboard. **Esc** cancels.

If authentication fails, reopen `/models` and choose another key. The next model request checks access. Persistent key storage uses the Linux Secret Service desktop keyring. On a headless machine, use an environment variable or a session-only key.

## Files, history, and context

File-change rows show the project-relative path and line counts. Green `+` lines show additions and red `-` lines show removals. Small changes open automatically as you work. Expand larger edits or changes in a resumed conversation to inspect the preview.

- **File mentions.** Type `@src/main.py` or `@"docs/my notes.md"` to include a file in your prompt. Type `@` to browse the project, then type part of a filename to search subdirectories. Use ↑/↓ to highlight a result and Enter, Tab, → or a click to insert it. Select a directory to browse inside it. Esc dismisses the list. You can also type the full path directly. Each prompt can mention up to five files. The first page of each file becomes part of the provider request and the saved conversation.
- **Sessions.** Transcripts live in `.sadhan/sessions/` under the selected project. The first prompt supplies the default title, and manual renames take precedence. Resume restores the conversation history. A new Sadhan process starts a fresh Bash shell. If a transcript write fails, Sadhan keeps the conversation open and displays a persistent warning. Copy any unsaved messages before switching sessions or quitting.
- **Context window.** The terminal shows estimated usage and capacity when available. Sadhan checks model metadata, including OpenRouter’s catalog for missing route limits. Near the configured threshold, it attempts to summarize earlier turns while keeping recent messages. Use `--context-window 32768`, for example, to match a custom deployment or supply a missing limit.
- **Web access.** Set `TINYFISH_API_KEY` to enable the optional TinyFish search and fetch tools. Use `--no-web` to omit them. Use `--no-files` to omit the built-in read, edit, and write tools.

## Execution and trust

**Run Sadhan in a workspace you trust.** Bash runs with your operating-system permissions. The project directory is its starting directory, and the shell can access files elsewhere that your account can access. Disabling the file or web tools leaves Bash available.

The shell preserves its working directory and exported variables between tool calls. A timeout or interruption restarts it. Sadhan strips credential-looking environment variables from the child shell and asks before Bash commands matching patterns such as privilege escalation or file deletion (including plain `rm file`, `rmdir`, `unlink`, and `find -delete`). The built-in hook is active in every project. In the terminal UI, press **Y** to allow the displayed command once, or **N** or **Enter** to deny it. These checks cover specific patterns. Review proposed commands and changes, especially when working with sensitive data. Transcripts can contain file contents, prompts, and tool output.

## Extend Sadhan

**Markdown skills** package a repeatable procedure in the project. To create `/review`, save this as `.sadhan/skills/review/SKILL.md`:

```markdown
---
description: Review the working-tree diff for regressions.
---
Read the diff. For each finding, identify the affected file and explain how a user would encounter the problem.
```

Use 1–64 lowercase letters, digits, or hyphens for the skill name, beginning with a letter or digit. Built-in command names are reserved. Skill files support up to 16 KiB of UTF-8 text. A single-line description of up to 200 printable characters lets Sadhan advertise the skill to the model. At startup it advertises up to 32 described skills in alphabetical order.

**Python plugins** extend the runtime through `register(host)`. A plugin can register a tool with `host.add_tool(...)` or intercept tool calls with `host.before_tool(...)`. Personal plugins in `~/.sadhan/plugins/` load at startup. To load trusted project plugins from `.sadhan/plugins/`, launch with `--allow-project-plugins`. Python executes at import time with your account’s permissions. [Plugin host](src/sadhan/plugins.py) · [Built-in approval hook](src/sadhan/hooks/bash_approval.py)

## Architecture

| Component | Responsibility |
| --- | --- |
| [Agent loop](src/sadhan/agent.py) | Sends conversation history and tool schemas to the model, runs requested tools through hooks, and feeds results into the next step. |
| [Provider adapter](src/sadhan/provider.py) | Translates messages and tool calls to LiteLLM, streams responses, and estimates tokens. |
| [Tool registry](src/sadhan/tools/registry.py) | Publishes tool schemas and looks up registered tools by name. Bash, files, and optional web tools live alongside it. |
| [Events](src/sadhan/event.py) | Connect model output, tool activity, and committed messages to the terminal renderers and session recorder. |
| [Session recorder](src/sadhan/sessions.py) and [compactor](src/sadhan/compaction.py) | Persist messages as JSONL and manage the history that fits into subsequent model requests. |

For the reasoning behind the agent loop, see [Demystifying AI Harnesses](https://blog.gauresh.art/demystifying-ai-harnesses).

## Issues and contributions

Found a bug or have a feature in mind? Search existing issues first. For a bug, include a minimal reproduction and the model route. For a feature, describe the task you want to complete and what success would look like. Remove credentials and private project data from examples. [Search issues](https://github.com/GaureshArt/sadhan/issues) · [Open an issue](https://github.com/GaureshArt/sadhan/issues/new/choose) · [Contributor guide](CONTRIBUTING.md)

Sadhan is distributed under the [MIT License](LICENSE).
