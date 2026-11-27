import argparse
import asyncio
from contextlib import suppress
from pathlib import Path

from .agent import Agent
from .cli import CliRenderer
from .compaction import Compactor
from .config import Config
from .event import EventBus
from .messages import Message
from .plugins import PluginHost, load_plugins
from .provider import LiteLLMProvider
from .sessions import SessionRecorder, latest_session_name, load_messages
from .tools.bash import BashTool
from .tools.web import register as register_web
from .tools.files import register as register_files

MODEL = "openrouter/deepseek/deepseek-v4.1-flash-1017"
PROMPT = "sadhan> "


async def repl(agent) -> None:
    while True:
        try:
            query = await asyncio.to_thread(input, PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            return

        query = query.strip()
        if not query:
            continue

        agent.state.step = 0
        agent.state.consecutive_errors = 0

        await agent.run(query)


async def amain(
    model: str,
    api_base: str | None,
    workdir: Path,
    resume,
    cont: bool = False,
    context_window: int | None = None,
    web: bool = True,
    files: bool = True,
) -> None:
    config = Config(model=model, api_base=api_base, working_dir=workdir, context_window=context_window)
    session_dir = workdir / ".sadhan" / "sessions"

    bus = EventBus()
    host = PluginHost(config=config, bus=bus)
    BashTool.register(host)
    if files:
        register_files(host)
    if web:
        register_web(host)
    load_plugins(Path.home() / ".sadhan" / "plugins", host)
    load_plugins(workdir / ".sadhan" / "plugins", host)
    bus.subscribe(CliRenderer().handle)
    history: list[Message] = []
    name: str | None = None
    if resume:
        name = resume.removesuffix(".jsonl")
        session_path = session_dir / f"{name}.jsonl"
        if not session_path.exists():
            raise SystemExit(f"Sadhan: No such session: {session_path}")
        history = load_messages(session_path)
        print(f"Resumed {name} ({len(history)} Messages)")
    elif cont:
        try:
            name = latest_session_name(session_dir)
        except FileNotFoundError:
            raise SystemExit(f"Sadhan: No sessions in {session_dir} yet") from None
        history = load_messages(session_dir / f"{name}.jsonl")
        print(f"Continued {name} ({len(history)} Messages)")
    provider = LiteLLMProvider(config.model, config.api_base)
    compactor = Compactor(provider, config, bus)
    recorder = SessionRecorder(session_dir, name=name)
    bus.subscribe(recorder.handle)
    agent = Agent(provider=provider, config=config, tools=host.tools, bus=bus, hooks=host.before_tool_hooks, history=history, compactor=compactor)
    try:
        await repl(agent)
    finally:
        await host.tools.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="sadhan")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--api-base")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--resume")
    group.add_argument("--continue", action="store_true", dest="cont")
    parser.add_argument("--context-window", type=int)
    parser.add_argument("--no-web", action="store_true", help="disable web_search and web_fetch")
    parser.add_argument("--no-files", action="store_true", help="disable read_file, edit_file and write_file")

    args = parser.parse_args()

    if not args.cwd.is_dir():
        parser.error(f"--cwd: {args.cwd} is not a directory")
    with suppress(KeyboardInterrupt):
        asyncio.run(
            amain(
                args.model,
                args.api_base,
                args.cwd.resolve(),
                resume=args.resume,
                cont=args.cont,
                context_window=args.context_window,
                web=not args.no_web,
                files=not args.no_files,
            )
        )

if __name__ == "__main__":
    main()
