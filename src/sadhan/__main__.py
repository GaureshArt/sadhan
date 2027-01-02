import argparse
import asyncio
import math
import os
import sys
from pathlib import Path

from litellm.exceptions import BadRequestError

from .agent import Agent
from .cli import CliRenderer, choose_model_key
from .compaction import Compactor
from .config import Config
from .credentials import ProviderKeys
from .event import ErrorOccurred, EventBus, ProjectPluginsSkipped, ReasoningDelta, SkillInvoked, SkillsListed
from .hooks.bash_approval import register as register_bash_approval
from .mentions import file_context, filter_images
from .messages import Message
from .models import DEFAULT, LEVELS, model_provider, models_command
from .plugins import PluginHost, load_plugins
from .preferences import Preferences
from .provider import LiteLLMProvider, vision_supported
from .sessions import SessionRecorder, latest_session_name, load_session, sessions_command, validate_id
from .skills import list_skills, load_skill
from .terminal import BUILTIN_COMMANDS, plain
from .tools.bash import BashTool, local_bash
from .tools.checklist import UpdateTasks
from .tools.diagnose import Diagnostics
from .tools.files import register as register_files
from .tools.skills import register as register_skills
from .tools.web import register as register_web

MODEL = "openrouter/deepseek/deepseek-v4.1-flash-1017"
PROMPT = "sadhan> "


async def run_prompt(agent: Agent, query: str, *, images=()) -> int:
    is_command = query.startswith("/")
    if query.startswith("!"):
        agent.bus.emit(ErrorOccurred(error="Use ! commands in an interactive terminal."))
        return 1
    try:
        query, images = filter_images(agent, query, images)
    except ValueError as exc:
        agent.bus.emit(ErrorOccurred(error=str(exc)))
        return 1
    if not query.strip() and not images:
        return 1
    user_query = query
    if is_command:
        parts = query.split(maxsplit=1)
        name = parts[0][1:]
        request = parts[1] if len(parts) == 2 else ""
        root = agent.config.working_dir
        try:
            if name == "exit":
                if request:
                    raise ValueError("The /exit command takes no arguments.")
                return 0
            if name == "continue":
                if request:
                    raise ValueError("The /continue command takes no arguments.")
                try:
                    latest = await asyncio.to_thread(latest_session_name, agent.recorder.sessions_dir)
                except FileNotFoundError:
                    raise ValueError("No saved sessions in this project.") from None
                await sessions_command(agent, f"open {latest}")
                return 0
            if name in {"sessions", "resume"}:
                await sessions_command(agent, request, resume=name == "resume")
                return 0
            if name == "models":
                if await models_command(agent, request):
                    provider = agent.provider
                    try:
                        provider.preferences = Preferences.save_selection(provider.model, provider.effort)
                    except (OSError, ValueError):
                        raise ValueError("Model switched for this session only. Could not save ~/.sadhan/config.json.") from None
                return 0
            if name == "skills":
                if request:
                    raise ValueError("The /skills command takes no arguments.")
                names = await asyncio.to_thread(list_skills, root)
                agent.bus.emit(SkillsListed(names=tuple(names)))
                return 0
            if name in BUILTIN_COMMANDS:
                raise ValueError(f"Use /{name} without arguments in the terminal UI.")
            instructions = await asyncio.to_thread(load_skill, root, name)
        except (OSError, ValueError) as exc:
            agent.bus.emit(ErrorOccurred(error=str(exc) if name in BUILTIN_COMMANDS else f"Skill error: {exc}"))
            return 1

        agent.bus.emit(SkillInvoked(name=name))
        query = f"Invoked project skill: /{name}\n\nSkill instructions:\n{instructions}"
        if request:
            query += f"\n\nUser request:\n{request}"

    try:
        attachments = list(images)
        query += await file_context(agent, user_query, images=attachments)
    except Exception as exc:
        agent.bus.emit(ErrorOccurred(error=f"File mention: {exc}"))
        return 1

    if attachments:
        reply = await agent.run(query, original_prompt=user_query, images=tuple(attachments))
    elif query == user_query:
        reply = await agent.run(query)
    else:
        reply = await agent.run(query, original_prompt=user_query)
    return 0 if reply is not None else 1


async def repl(agent) -> None:
    while True:
        try:
            recorder = getattr(agent, "recorder", None)
            prompt = "[session isn’t saving] " + PROMPT if recorder and recorder.saving_failed else PROMPT
            query = await asyncio.to_thread(input, prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return

        query = query.strip()
        if query == "/exit":
            return
        if query.startswith("!") and sys.stdin.isatty():
            try:
                output, code = await local_bash(agent, query[1:])
                if output:
                    print(plain(output))
                print(f"[exit code: {code}]")
            except Exception as exc:
                print(plain(f"Error: {exc}"), file=sys.stderr)
        elif query:
            await run_prompt(agent, query)


async def amain(
    model: str | None,
    api_base: str | None,
    workdir: Path,
    resume,
    cont: bool = False,
    context_window: int | None = None,
    web: bool = True,
    files: bool = True,
    allow_project_plugins: bool = False,
    prompt: str | None = None,
    plain: bool = False,
    max_steps: int | None = None,
    max_tool_calls: int | None = None,
    timeout: float | None = None,
    max_cost: float | None = None,
    max_output_tokens: int | None = None,
    effort: str | None = None,
    max_session_cost: float | None = None,
) -> int:
    try:
        preferences = Preferences.load()
    except (OSError, ValueError):
        raise SystemExit("Sadhan: Cannot read ~/.sadhan/config.json. Check its format and permissions.") from None
    model = model or preferences.last_model or MODEL
    if effort is None:
        effort = preferences.last_effort if model == preferences.last_model and preferences.last_effort in LEVELS else DEFAULT
    limits = preferences.limits.model_dump()
    overrides = dict(max_steps=max_steps, max_tool_calls=max_tool_calls, timeout=timeout, max_cost=max_cost, max_session_cost=max_session_cost)
    limits.update({key: value for key, value in overrides.items() if value is not None})
    config = Config(
        model=model, api_base=api_base, working_dir=workdir, web_enabled=web, context_window=context_window,
        **limits, **preferences.for_model(model, max_output_tokens),
    )
    session_dir = workdir / ".sadhan" / "sessions"

    bus = EventBus()
    tui = None
    if prompt is None and not plain and sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        from .tui import TerminalUI

        tui = TerminalUI(workdir, model if effort == DEFAULT else f"{model} · {effort}")
    bus.subscribe((tui or CliRenderer()).handle)
    notify = tui.notice if tui else print
    host = PluginHost(config=config, bus=bus)
    BashTool.register(host)
    register_bash_approval(host, interactive=prompt is None, confirm=tui.approve if tui else None)
    register_skills(host)
    if tui:
        host.add_tool(UpdateTasks())
    if files:
        register_files(host)
        host.add_tool(Diagnostics(workdir))
    if web:
        try:
            web_keys = ProviderKeys("tinyfish", None, {})
            web_key = await asyncio.to_thread(web_keys.restore, preferences) if web_keys.scope in preferences.key_refs else None
        except ValueError:
            notify("Saved TinyFish key unavailable. Use /models tinyfish to choose another key.")
        else:
            register_web(host, web_key)
    personal_plugins = Path.home() / ".sadhan" / "plugins"
    project_plugins = workdir / ".sadhan" / "plugins"
    load_plugins(personal_plugins, host)
    if project_plugins != personal_plugins:
        if allow_project_plugins:
            load_plugins(project_plugins, host)
        elif any(path.is_file() for path in project_plugins.glob("*.py")):
            bus.emit(ProjectPluginsSkipped())
    history: list[Message] = []
    name: str | None = None
    if resume:
        try:
            name = validate_id(resume.removesuffix(".jsonl"))
        except ValueError as exc:
            raise SystemExit(f"Sadhan: {exc}") from None
        session_path = session_dir / f"{name}.jsonl"
        if not session_path.exists():
            raise SystemExit(f"Sadhan: No such session: {session_path}")
    elif cont:
        try:
            name = latest_session_name(session_dir)
        except FileNotFoundError:
            raise SystemExit(f"Sadhan: No sessions in {session_dir} yet") from None
    recorder = SessionRecorder(session_dir, name=name, bus=bus)
    if name:
        history, saved_cost = load_session(session_dir / f"{name}.jsonl", recorder.stats)
    provider = LiteLLMProvider(config.model, config.api_base)
    provider.effort = effort
    provider.preferences = preferences
    if preferences.key_refs:
        try:
            route = model_provider(model)
        except (BadRequestError, ValueError):
            route = None  # Let LiteLLM handle unknown routes without a remembered key.
        if route:
            try:
                keys = ProviderKeys(route, config.api_base, {})
                provider.api_key = await asyncio.to_thread(keys.restore, preferences)
            except ValueError:
                provider.credential_error = "Selected API key unavailable. Unlock the keyring or choose credentials in /models."
                notify(provider.credential_error)
    provider.temperature = config.temperature
    provider.token_defaults = (config.context_window, max_output_tokens)
    provider.max_output_tokens = config.max_output_tokens
    if model.startswith(("ollama/", "ollama_chat/")):
        await asyncio.to_thread(vision_supported, model, provider.api_base)
    if tui:
        provider.on_reasoning = lambda delta: bus.emit(ReasoningDelta(delta=delta))
    elif prompt is None and sys.stdin.isatty() and sys.stdout.isatty():
        session_keys = {}

        async def choose_key(model, route, base):
            return await asyncio.to_thread(choose_model_key, model, route, base, session_keys)

        provider.choose_key = choose_key
    compactor = await asyncio.to_thread(Compactor, provider, config, bus)
    bus.subscribe(recorder.handle)
    agent = Agent(provider=provider, config=config, tools=host.tools, bus=bus, hooks=host.before_tool_hooks, history=history, compactor=compactor)
    agent.recorder = recorder
    provider.on_charge = recorder.record_charge
    if name:
        agent.restore_session_cost(saved_cost)
        notify(f"{'Resumed' if resume else 'Continued'} {name} ({len(history)} messages) · Session {agent.session_cost().summary}")
    try:
        if prompt is not None:
            return await run_prompt(agent, prompt)
        if tui:
            await tui.interact(agent, run_prompt)
        else:
            await repl(agent)
        return 0
    finally:
        await host.tools.close()


def main() -> int:
    parser = argparse.ArgumentParser(prog="sadhan")
    parser.add_argument("prompt", nargs="?", help="run a single quoted prompt and exit")
    parser.add_argument("--model", help="override the last model selected in /models")
    parser.add_argument("--api-base")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--plain", action="store_true", help="use the plain interactive prompt")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--resume")
    group.add_argument("--continue", action="store_true", dest="cont")
    parser.add_argument("--context-window", type=int, help="override the context size used for compaction")
    parser.add_argument("--effort", choices=(DEFAULT, *LEVELS), help="reasoning effort for models supporting it")
    parser.add_argument("--max-output-tokens", type=int, help="maximum generated tokens per model request")
    parser.add_argument("--max-steps", "--max-iterations", type=int, help="iterations per prompt including retries (default: 100)")
    parser.add_argument("--max-tool-calls", type=int, help="maximum tool calls per prompt")
    parser.add_argument("--timeout", type=float, help="wall-clock seconds per agent run")
    parser.add_argument("--max-cost", type=float, help="stop further model requests at this USD cost per prompt")
    parser.add_argument("--max-session-cost", type=float, help="USD limit per conversation including saved charges")
    parser.add_argument("--no-web", action="store_true", help="disable web_search and web_fetch")
    parser.add_argument("--no-files", action="store_true", help="disable file tools, file mentions and automatic AGENTS.md loading")
    parser.add_argument("--allow-project-plugins", action="store_true", help="load trusted Python plugins from this project's .sadhan/plugins/")

    args = parser.parse_args()

    for name in ("max_steps", "max_tool_calls", "timeout", "max_cost", "max_session_cost", "context_window", "max_output_tokens"):
        value = getattr(args, name)
        if value is not None and (value <= 0 or (isinstance(value, float) and not math.isfinite(value))):
            parser.error(f"--{name.replace('_', '-')} must be a positive finite number")
    if not args.cwd.is_dir():
        parser.error(f"--cwd: {args.cwd} is not a directory")
    prompt = args.prompt.strip() if args.prompt is not None else None
    if prompt == "":
        parser.error("the prompt must contain text")
    try:
        return asyncio.run(
            amain(
                args.model,
                args.api_base,
                args.cwd.resolve(),
                resume=args.resume,
                cont=args.cont,
                context_window=args.context_window,
                web=not args.no_web,
                files=not args.no_files,
                allow_project_plugins=args.allow_project_plugins,
                prompt=prompt,
                plain=args.plain,
                max_steps=args.max_steps,
                max_tool_calls=args.max_tool_calls,
                timeout=args.timeout,
                max_cost=args.max_cost,
                max_session_cost=args.max_session_cost,
                max_output_tokens=args.max_output_tokens,
                effort=args.effort,
            )
        )
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
