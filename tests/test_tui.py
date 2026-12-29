import asyncio

from textual.widgets import Collapsible, OptionList

from sadhan.event import MessageCommitted, SkillsListed, TextDelta, ToolFinished, ToolStarted
from sadhan.messages import Message, TextBlock, ToolResultBlock, ToolUseBlock
from sadhan.tui import Approval, SkillPicker, TerminalUI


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
            assert app.command_matches == ["models", "sessions", "resume", "continue", "skills", "exit", "review"]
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
