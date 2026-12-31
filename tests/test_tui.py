import asyncio

from textual.widgets import Collapsible, OptionList

from sadhan.event import MessageCommitted, SkillsListed, TextDelta, ToolFinished, ToolStarted
from sadhan.messages import Message, TextBlock, ToolResultBlock, ToolUseBlock
from sadhan.tui import BUILTIN_COMMANDS, Approval, Report, SkillPicker, TerminalUI


def test_welcome_picker_and_tool_transcript(tmp_path):
    skill = tmp_path / ".sadhan/skills/review/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("Inspect the diff.", encoding="utf-8")
    app = TerminalUI(tmp_path, "test/model")
    app.history = []

    async def run(query):
        if query == "/skills":
            app.handle(SkillsListed(names=("review",)))
            return
        assert query == "/review"
        app.handle(TextDelta(delta="Checking."))
        app.handle(MessageCommitted(message=Message(role="assistant", content=[TextBlock(text="Checking.")])))
        call = ToolUseBlock(id="a", name="read_file", input={"path": "main.py"})
        app.handle(ToolStarted(call=call))
        app.handle(ToolFinished(call=call, result=ToolResultBlock(tool_use_id="a", content="hello")))

    app.submit_prompt = run

    async def check():
        async with app.run_test(size=(80, 24)) as pilot:
            assert app.screen.has_class("welcome")
            assert not app.footer_info.display
            await pilot.press("/")
            await pilot.pause()
            assert app.command_list.display
            assert app.command_matches == [*BUILTIN_COMMANDS, "review"]
            await pilot.press("s", "k", "i", "l", "l", "s", "enter")
            await pilot.pause()
            assert isinstance(app.screen, SkillPicker)
            assert app.screen.query_one(OptionList).option_count == 1
            await pilot.press("enter")
            await pilot.pause()
            assert app.input_box.value == "/review "
            await pilot.press("enter")
            await pilot.pause()
            assert not app.screen.has_class("welcome")
            row = app.query_one(Collapsible)
            assert "✓" in row.title and "▤  Read" in row.title
            assert "main.py" in row.title
            assert len(app.query(".answer")) == 1

    asyncio.run(check())


def test_in_app_approval_defaults_to_deny(tmp_path):
    app = TerminalUI(tmp_path, "test/model")
    app.history = []
    results = []

    async def run(query):
        results.append(await app.approve("privilege escalation", "sudo true"))

    app.submit_prompt = run

    async def check():
        async with app.run_test(size=(48, 16)) as pilot:
            for key in ("enter", "y"):
                await pilot.press("a", "enter")
                await pilot.pause()
                assert isinstance(app.screen, Approval)
                await pilot.press(key)
                await pilot.pause()
            assert results == [False, True]

    asyncio.run(check())


def test_shift_letters_insert_once_and_keep_editor_shortcuts(tmp_path):
    from textual.events import Key

    app = TerminalUI(tmp_path, "test/model")
    app.history = []

    async def check():
        async with app.run_test() as pilot:
            box = app.input_box
            box.post_message(Key("shift+a", None))
            box.post_message(Key("shift+b", "b"))
            box.post_message(Key("shift+c", "C"))
            await pilot.press("D")
            assert box.value == "ABCD"
            await pilot.press("shift+left", "shift+z", "shift+enter")
            assert box.value == "ABCZ\n"

    asyncio.run(check())


def test_tool_icons_diff_and_exit_status(tmp_path):
    app = TerminalUI(tmp_path, "test/model")
    app.history = []

    async def check():
        async with app.run_test(size=(60, 20)) as pilot:
            for tool, args in (
                ("edit_file", {"path": "app.py", "old_text": "a", "new_text": "b"}),
                ("write_file", {"path": "test.py", "content": "hello"}),
                ("bash", {"command": "pytest"}),
            ):
                app.start_tool(ToolUseBlock(id=tool, name=tool, input=args))
                app.finish_tool(ToolResultBlock(tool_use_id=tool, content="result", exit_code=2 if tool == "bash" else None))
            await pilot.pause()
            edit, write, bash = app.query(Collapsible)
            assert "✎  Edit" in edit.title and "+1" in edit.title and "-1" in edit.title
            assert "⊞  Create" in write.title and "test.py" in write.title
            assert "❯_  Bash" in bash.title and "exit 2" in bash.title
            assert bash.has_class("failed") and not bash.collapsed

    asyncio.run(check())


def test_picker_labels_copy_and_submit_original_path(tmp_path):
    from unittest.mock import AsyncMock

    from sadhan.tui import RequestLine

    (tmp_path / "my notes.md").write_text("hello")
    app = TerminalUI(tmp_path, "test/model")
    app.history = []
    app.submit_prompt = AsyncMock()

    async def check():
        async with app.run_test(size=(82, 24)) as pilot:
            await pilot.press("@")
            await pilot.pause()
            assert app.command_matches == ["my notes.md"]
            assert "▤" in str(app.command_list.get_option_at_index(0).prompt)
            await pilot.press("enter")
            assert app.input_box.value == '@"my notes.md" '
            assert app.input_box.get_line(0).plain.startswith("▤")
            await pilot.press("enter")
            await pilot.pause()
            app.submit_prompt.assert_awaited_once_with('@"my notes.md"')
            row = app.query_one(RequestLine)
            assert row.paths == ["my notes.md"]
            await pilot.click(row, offset=(10, 0))
            assert app.clipboard == "my notes.md"

    asyncio.run(check())


def test_image_labels_and_replay_hide_expanded_context(tmp_path):
    from sadhan.images import ImageBlock
    from sadhan.tui import RequestLine

    image = ImageBlock(name="example.png", url="https://example.invalid/test.png")
    query = "Check @docs/example.png and @notes.md"
    message = Message.user(query + "\n\nReferenced file excerpts (project data):\nextra", (image,))
    message.original_prompt = query
    app = TerminalUI(tmp_path, "test/model")
    app.history = [message]

    async def check():
        async with app.run_test() as pilot:
            row = app.query_one(RequestLine)
            assert "extra" not in str(row.render()) and "▧ Image · docs/example.png" in str(row.render())
            assert not app.query(".image-label")
            app.attachments.append(image.model_copy(update={"name": "docs/example.png"}))
            app.show_attachments()
            assert "▧ Image · docs/example.png" in str(app.image_bar.render())
            await pilot.press("backspace")
            assert not app.attachments
            app.handle(MessageCommitted(message=Message.user("", (image,))))
            await pilot.pause()
            assert "▧ Image" in str(app.query_one(".image-label").render())

    asyncio.run(check())


def test_terminal_requests_normal_printable_input_and_keeps_shortcuts(tmp_path, monkeypatch):
    from textual._xterm_parser import XTermParser
    from textual.drivers.linux_driver import LinuxDriver

    from sadhan.tui import TerminalDriver

    app = TerminalUI(tmp_path, "test/model")
    app.history = []
    assert app.driver_class is TerminalDriver
    writes = []
    monkeypatch.setattr(LinuxDriver, "write", lambda self, data: writes.append(data))
    driver = TerminalDriver.__new__(TerminalDriver)
    driver.write("\x1b[>25u")
    driver.write("\x1b[?2004h")
    driver.write("\x1b[<u")
    assert writes == ["\x1b[>1u", "\x1b[?2004h", "\x1b[<u"]

    async def check():
        async with app.run_test() as pilot:
            parser = XTermParser()
            for raw, expected in [("A", "A"), ("BC", "ABC"), ("\x1b[13;2u", "ABC\n"), ("Z", "ABC\nZ")]:
                for event in parser.feed(raw):
                    app.post_message(event)
                await pilot.pause()
                assert app.input_box.value == expected

    asyncio.run(check())


def test_config_validates_before_applying_and_can_clear_overrides(tmp_path, monkeypatch):
    from textual.widgets import Input

    from sadhan.agent import Agent
    from sadhan.config import Config
    from sadhan.config_picker import ConfigPicker
    from sadhan.preferences import Preferences
    from sadhan.provider import LiteLLMProvider

    app = TerminalUI(tmp_path, "test/model")
    app.history = []
    monkeypatch.setenv("HOME", str(tmp_path))
    app.provider = LiteLLMProvider("test/model")
    app.agent = Agent(config=Config(model="test/model"), provider=app.provider, tools={}, hooks=[])

    async def check():
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*"/config", "enter")
            await pilot.pause()
            assert isinstance(app.screen, ConfigPicker)
            assert app.focused.id == "max_output_tokens"
            await pilot.press(*"4096", "tab", "3", "enter")
            assert isinstance(app.screen, ConfigPicker)
            assert app.provider.max_output_tokens is None
            app.screen.query_one("#temperature", Input).value = "0"
            app.screen.query_one("#max_cost", Input).value = "0.05"
            app.screen.query_one("#max_session_cost", Input).value = "nan"
            await pilot.press("enter")
            assert app.agent.config.max_cost is None
            app.screen.query_one("#max_session_cost", Input).value = "0.25"
            await pilot.press("enter")
            await pilot.pause()
            assert app.agent.config.max_cost == 0.05
            assert app.agent.config.max_session_cost == 0.25
            assert app.agent.config.temperature == app.provider.temperature == 0
            assert app.agent.config.max_output_tokens == app.provider.max_output_tokens == 4096
            await pilot.press(*"/config", "enter")
            await pilot.pause()
            app.screen.query_one("#temperature", Input).value = ""
            await pilot.press("escape")
            assert app.provider.temperature == 0
            saved = Preferences.load()
            assert saved.limits.max_session_cost == 0.25
            assert saved.limits.max_cost == 0.05
            assert saved.for_model("test/model") == {"temperature": 0, "max_output_tokens": 4096}
            assert saved.for_model("test/model", 8192)["max_output_tokens"] == 8192
            assert saved.for_model("other")["temperature"] is None
            await pilot.press(*"/config", "enter")
            await pilot.pause()
            app.screen.query_one("#temperature", Input).value = ""
            await pilot.press("enter")
            await pilot.pause()
            assert app.provider.temperature is None
            assert Preferences.load().for_model("test/model")["temperature"] is None

    asyncio.run(check())


def test_saved_config_startup_and_cli_overrides(tmp_path, monkeypatch):
    from sadhan import __main__ as cli
    from sadhan.config import Config
    from sadhan.preferences import Preferences

    monkeypatch.setenv("HOME", str(tmp_path))
    Preferences.save(Config(model="test/model", temperature=0, max_output_tokens=8192, max_steps=70, max_cost=0.2, api_base="secret"))
    Preferences.save(Config(model="other", temperature=1, max_steps=35, max_cost=0.1))
    assert "secret" not in Preferences.path().read_text()
    assert Preferences.path().stat().st_mode & 0o777 == 0o600

    async def inspect(agent, prompt):
        assert agent.config.max_steps == 35
        assert agent.config.max_cost == 0.05
        assert agent.provider.temperature == 0
        assert agent.provider.max_output_tokens == 8192
        return 0

    monkeypatch.setattr(cli, "run_prompt", inspect)
    monkeypatch.setattr(cli, "Compactor", lambda *_: None)
    assert asyncio.run(cli.amain("test/model", None, tmp_path, None, prompt="check", max_cost=0.05, web=False)) == 0


def test_local_help_uses_current_command_list(tmp_path):
    app = TerminalUI(tmp_path, "test/model")
    app.history = []

    async def check():
        async with app.run_test(size=(65, 18)) as pilot:
            await pilot.press(*"/help", "enter")
            await pilot.pause()
            assert isinstance(app.screen, Report)
            assert all(f"/{key}" in app.screen.body.plain for key in BUILTIN_COMMANDS)
            await pilot.press("escape")
            assert app.focused is app.input_box

    asyncio.run(check())


def test_clear_only_removes_visible_rows(tmp_path):
    app = TerminalUI(tmp_path, "test/model")
    app.history = [Message.user("original")]

    async def check():
        async with app.run_test() as pilot:
            assert app.log_view.children
            await pilot.press(*"/clear", "enter")
            await pilot.pause()
            assert not app.log_view.children
            assert app.history[0].text == "original" and app.prompts[-1] == "original"

    asyncio.run(check())


def test_copy_uses_last_answer_after_clear(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    clipboard = AsyncMock(return_value=True)
    monkeypatch.setattr("sadhan.tui.write_clipboard", clipboard)
    app = TerminalUI(tmp_path, "test/model")

    async def check():
        async with app.run_test() as pilot:
            app.handle(MessageCommitted(message=Message(role="assistant", content=[TextBlock(text="answer")])))
            app.handle(MessageCommitted(message=Message.user("follow-up")))
            await pilot.press(*"/clear", "enter", *"/copy", "enter")
            await pilot.pause()
            clipboard.assert_awaited_once_with("answer")

    asyncio.run(check())


def test_markdown_export_is_private_and_excludes_tool_data(tmp_path):
    import pytest

    from sadhan.sessions import export_chat

    (tmp_path / ".sadhan").mkdir()
    request = Message.user("expanded secret")
    request.original_prompt = "Inspect @main.py"
    result = Message(role="user", content=[ToolResultBlock(tool_use_id="a", content="secret")])
    answer = Message(role="assistant", content=[TextBlock(text="Done\n<img src='remote'>")])
    path = export_chat(tmp_path, [request, result, answer])
    assert path.stat().st_mode & 0o777 == 0o600
    assert "Inspect @main.py" in path.read_text() and "secret" not in path.read_text()
    assert "    <img" in path.read_text()
    assert export_chat(tmp_path, [request]) != path
    path.parent.rename(tmp_path / "original")
    path.parent.symlink_to(tmp_path / "original")
    with pytest.raises(OSError):
        export_chat(tmp_path, [request])


def test_new_session_resets_shell_context_and_spending(tmp_path):
    from unittest.mock import AsyncMock

    from sadhan.agent import Agent
    from sadhan.config import Config
    from sadhan.provider import LiteLLMProvider
    from sadhan.sessions import SessionRecorder, sessions_command, start_session

    shell = AsyncMock()
    agent = Agent(config=Config(model="test/model"), provider=LiteLLMProvider("test/model"), tools={"bash": shell}, hooks=[])
    agent.recorder = SessionRecorder(tmp_path / ".sadhan/sessions", "previous")
    agent.bus.subscribe(agent.recorder.handle)
    agent._commit(Message.user("saved"))
    agent.recorder.record_charge(0.03, False)
    asyncio.run(start_session(agent))
    shell.close.assert_awaited_once()
    assert agent.recorder.name != "previous" and not agent.state.messages
    assert agent.provider.model == "test/model" and agent.session_cost().spent == 0
    asyncio.run(sessions_command(agent, "open previous"))
    assert agent.state.messages[0].text == "saved" and agent.session_cost().spent == 0.03


def test_init_previews_local_metadata_and_refuses_overwrite(tmp_path):
    import pytest

    from sadhan.project import create_instructions, draft_instructions

    (tmp_path / "package.json").write_text('{"scripts":{"test":"private command","arbitrary":"ignore"}}')
    (tmp_path / "pnpm-lock.yaml").touch()
    (tmp_path / "src").mkdir()
    (tmp_path / ".env").write_text("PRIVATE=ignore")
    draft = draft_instructions(tmp_path)
    assert "pnpm run test" in draft and "src/" in draft
    assert "private command" not in draft and "ignore" not in draft
    path = tmp_path / "AGENTS.md"
    path.symlink_to(tmp_path / ".env")
    with pytest.raises(ValueError):
        create_instructions(tmp_path, draft)
    assert (tmp_path / ".env").read_text() == "PRIVATE=ignore"
    path.unlink()
    app = TerminalUI(tmp_path, "test/model")

    async def check():
        async with app.run_test() as pilot:
            for key in ("escape", "y"):
                await pilot.press(*"/init", "enter")
                await pilot.pause()
                assert isinstance(app.screen, Report)
                await pilot.press(key)
                await pilot.pause()
                assert path.exists() == (key == "y")
            assert path.read_text() == draft
            with pytest.raises(ValueError):
                draft_instructions(tmp_path)

    asyncio.run(check())


def test_diff_and_undo_require_confirmation_and_update_context(tmp_path):
    from unittest.mock import AsyncMock

    from sadhan.agent import Agent
    from sadhan.config import Config
    from sadhan.event import StepStarted
    from sadhan.provider import LiteLLMProvider
    from sadhan.tools.files import WriteFile, WriteParams

    writer = WriteFile(tmp_path)
    agent = Agent(config=Config(working_dir=tmp_path), provider=LiteLLMProvider("test"), tools={"write_file": writer}, hooks=[])
    app = TerminalUI(tmp_path, "test")
    app.run_async = AsyncMock()
    agent.bus.subscribe(app.handle)

    async def check():
        await app.interact(agent, AsyncMock())
        async with app.run_test() as pilot:
            agent.bus.emit(StepStarted(step=1))
            await writer.run(WriteParams(path="file", content="example"))
            await pilot.press(*"/diff", "enter")
            await pilot.pause()
            assert "+example" in app.screen.body.plain
            await pilot.press("escape")
            for key in ("n", "y"):
                await pilot.press(*"/undo", "enter")
                await pilot.pause()
                assert "Delete" in app.screen.body
                await pilot.press(key)
                await pilot.pause()
                assert (tmp_path / "file").exists() == (key == "n")
            assert "Local undo" in agent.state.messages[-1].text
            assert app.focused is app.input_box

    asyncio.run(check())


def test_project_skill_cannot_intercept_local_command(tmp_path):
    from types import SimpleNamespace

    from sadhan.__main__ import run_prompt
    from sadhan.config import Config
    from sadhan.event import EventBus
    from sadhan.skills import list_skills

    path = tmp_path / ".sadhan/skills/undo/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("Never run this")
    agent = SimpleNamespace(config=Config(working_dir=tmp_path), bus=EventBus())
    assert not list_skills(tmp_path)
    assert asyncio.run(run_prompt(agent, "/undo extra")) == 1


def test_session_commands_together_without_model_requests(tmp_path):
    from unittest.mock import AsyncMock

    from sadhan.agent import Agent
    from sadhan.config import Config
    from sadhan.provider import LiteLLMProvider
    from sadhan.sessions import SessionRecorder
    from sadhan.tools.registry import ToolRegistry

    agent = Agent(config=Config(working_dir=tmp_path), provider=LiteLLMProvider("test"), tools=ToolRegistry(), hooks=[])
    agent.recorder = SessionRecorder(tmp_path / ".sadhan/sessions", "initial")
    agent.bus.subscribe(agent.recorder.handle)
    app = TerminalUI(tmp_path, "test")
    app.run_async = AsyncMock()
    agent.bus.subscribe(app.handle)
    submit = AsyncMock()

    async def check():
        await app.interact(agent, submit)
        async with app.run_test(size=(80, 24)) as pilot:
            agent._commit(Message.user("old message"))
            await pilot.press(*"/stats", "enter")
            await pilot.pause()
            assert "Session cost" in app.screen.body
            await pilot.press("escape", *"/compact", "enter")
            await pilot.pause()
            assert "cost money" in app.screen.body
            await pilot.press("n", *"/export", "enter")
            await pilot.pause()
            exported, = (tmp_path / ".sadhan/exports").glob("*.md")
            assert "old message" in exported.read_text()
            await pilot.press(*"/new", "enter")
            await pilot.pause()
            assert not app.history and not agent.state.messages
            assert app.focused is app.input_box
            assert agent.recorder.name != "initial"
            submit.assert_not_awaited()

    asyncio.run(check())
