import asyncio
import re
from collections import deque
from difflib import unified_diff
from functools import partial
from itertools import count
from pathlib import Path
from time import monotonic

from rich.markup import escape
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.containers import Container, VerticalScroll
from textual.drivers.linux_driver import LinuxDriver
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Collapsible, Link, OptionList, Static, TextArea

from .agent import STEERING_SKIP
from .changes import TurnChanges
from .checkpoints import Checkpoints
from .clipboard import load_clipboard_images, read_clipboard, write_clipboard
from .config_picker import ConfigPicker
from .diagnostics import context_report, doctor
from .event import (
    ContextCompacted,
    CostReported,
    ErrorOccurred,
    GaugeReported,
    ImagesSkipped,
    MessageCommitted,
    ModelChanged,
    ModelsListed,
    ProjectPluginsSkipped,
    ReasoningDelta,
    RunFinished,
    SessionOpened,
    SessionRenamed,
    SessionSaveFailed,
    SessionsListed,
    SkillInvoked,
    SkillsListed,
    StepStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
    WebToolsChanged,
)
from .git_ui import commit_preview, git, git_report
from .images import IMAGE_COLOR, MAX_IMAGES, SUFFIXES, ImageBlock, data_bytes, preview
from .key_picker import KeyPicker
from .mentions import MENTION, PARTIAL_MENTION, format_mention, image_paths, matching_paths
from .messages import Message as ChatMessage
from .messages import TextBlock, ToolResultBlock, ToolUseBlock
from .model_picker import ModelPicker
from .project import create_instructions, draft_instructions
from .session_picker import SessionPicker
from .sessions import export_chat, fork_session, start_session
from .skills import list_skills, read_skill
from .terminal import BUILTIN_COMMANDS, plain
from .tools.bash import local_bash
from .tools.files import EditFile, WriteFile

WORDMARK = """                  █  █
▄▀▀▀▀   ▀▀▀▄  ▄▀▀▀█  █▀▀▀▄   ▀▀▀▄  █▀▀▀▄
 ▀▀▀▄  ▄▀▀▀█  █   █  █   █  ▄▀▀▀█  █   █
▀▀▀▀    ▀▀▀▀   ▀▀▀▀  ▀   ▀   ▀▀▀▀  ▀   ▀"""
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def command_descriptions(root):
    commands = BUILTIN_COMMANDS.copy()
    try:
        names = list_skills(root)
    except OSError:
        return commands
    for name in names:
        try:
            description, body = read_skill(root, name)
        except (OSError, ValueError):
            continue
        commands.setdefault(name, plain(description or body.strip().splitlines()[0][:240]))
    return commands


def edit_diff(call: ToolUseBlock) -> str:
    before = call.input.get("old_text")
    after = call.input.get("new_text")
    if not isinstance(before, str) or not isinstance(after, str) or before == after:
        return ""
    lines = unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="before (excerpt)", tofile="after (excerpt)")
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of excerpt\n" for line in lines)


ADDITION = "#90d6a1"
REMOVAL = "#f0a49d"
FILE_COLOR = "#92c5ef"
FILE_ICON = "▤"
IMAGE_ICON = "▧"
TOOL_ICONS = {
    "grep": ("⌕", "Search", FILE_COLOR),
    "glob": ("⌕", "Files", FILE_COLOR),
    "read_file": (FILE_ICON, "Read", FILE_COLOR),
    "edit_file": ("✎", "Edit", "#edc78b"),
    "write_file": ("⊞", "Create", ADDITION),
    "bash": ("❯_", "Bash", "#83d6c0"),
    "web_search": ("⌕", "Search", "#c2a5f5"),
    "web_fetch": ("↗", "Fetch", "#c2a5f5"),
}


def tool_heading(call):
    icon, label, color = TOOL_ICONS.get(call.name, ("◇", call.name, "#b8b8b2"))
    argument = next((call.input[k] for k in ("path", "command", "name", "query", "pattern", "url") if k in call.input), "")
    detail = " ".join(plain(str(argument)).splitlines())
    if len(detail) > 150:
        detail = detail[:149] + "…"
    return f"[bold {color}]{icon}  {escape(plain(label))}[/]  {escape(detail)}"


def file_change_view(call, result):
    title = tool_heading(call)
    creating = call.name == "write_file"
    if result.is_error:
        return title, None
    if creating:
        content = call.input.get("content")
        if not isinstance(content, str):
            return title, None
        lines = ["+" + line for line in content.splitlines()]
    else:
        # Skip the two unified diff headers when counting changes.
        lines = edit_diff(call).splitlines()[2:]
        if not lines:
            return title + "  ·  unchanged", None
    added = sum(line.startswith("+") for line in lines)
    removed = sum(line.startswith("-") for line in lines)
    title += f"   [{ADDITION}]+{added}[/]"
    if not creating:
        title += f"  [{REMOVAL}]-{removed}[/]"
    preview = Text()
    size = 0
    for line in lines:
        style = ADDITION if line.startswith("+") else REMOVAL if line.startswith("-") else "#acaca6"
        remaining = 12000 - size
        if remaining <= len(line):
            preview.append(plain(line[:remaining]), style=style)
            preview.append("\n… preview shortened", style="dim")
            break
        preview.append(plain(line) + "\n", style=style)
        size += len(line) + 1
    return title, preview


class Report(ModalScreen):
    BINDINGS = [("escape", "close", "Close")]

    def __init__(self, heading, body):
        super().__init__()
        self.heading = heading
        self.body = body

    hint = "↑↓ scroll   ·   PgUp/PgDn page   ·   Esc close"

    def compose(self) -> ComposeResult:
        yield Static(self.heading, markup=False, classes="heading")
        with VerticalScroll():
            yield Static(self.body, markup=False)
        yield Static(self.hint, classes="hint")

    def action_close(self):
        self.dismiss()


def help_text():
    text = Text()
    for name, description in BUILTIN_COMMANDS.items():
        text.append(f"/{name:<11}", style="bold #91d5c3")
        text.append(description + "\n")
    text.append("\nShortcuts\n", style="bold")
    text.append("↑↓ history or selection   ·   Shift+Enter newline   ·   Esc cancel or close\n"
                "Ctrl+C copy selection   ·   Ctrl+V paste text or images   ·   Ctrl+D quit\n"
                "In /models   Tab effort   ·   F2 tokens   ·   Ctrl+T TinyFish\n")
    text.append("\nExamples\n", style="bold")
    text.append("Explain @src/main.py    ·    !git status --short    ·    /skills")
    return text


class ConfirmReport(Report):
    BINDINGS = [("y", "confirm", "Confirm"), ("n", "close", "Cancel")]

    hint = "y confirm   ·   n or Esc cancel"

    def action_confirm(self):
        self.dismiss(True)


class Approval(ModalScreen[bool]):
    BINDINGS = [("y", "allow", "Allow"), ("n,enter", "deny", "Deny"), ("escape", "app.cancel_run", "Cancel run")]

    def __init__(self, category, command):
        super().__init__()
        self.category = category
        self.command = command

    def compose(self) -> ComposeResult:
        yield Static(f"Allow Bash · {self.category}", markup=False, classes="heading")
        with VerticalScroll():
            yield Static(ascii(self.command)[1:-1], markup=False)
        yield Static("y allow once   ·   n deny   ·   esc cancel run", classes="hint")

    def action_allow(self):
        self.dismiss(True)

    def action_deny(self):
        self.dismiss(False)


class SkillPicker(ModalScreen[str | None]):
    BINDINGS = [("escape", "close", "Close")]

    def __init__(self, root, names):
        super().__init__()
        self.root = root
        self.names = names

    def compose(self) -> ComposeResult:
        yield Static("/skills", classes="heading")
        yield OptionList(*(f"/{name}" for name in self.names), markup=False)
        yield Static("", id="preview", markup=False)
        yield Static("↑ ↓ select   ·   enter insert   ·   esc close", classes="hint")

    @on(OptionList.OptionHighlighted)
    async def preview_skill(self, event):
        name = self.names[event.option_index]
        try:
            description, body = await asyncio.to_thread(read_skill, self.root, name)
            preview = description or body.strip().splitlines()[0]
        except (OSError, ValueError) as exc:
            preview = str(exc)
        self.query_one("#preview", Static).update(plain(f".sadhan/skills/{name}/SKILL.md\n{preview[:240]}"))

    @on(OptionList.OptionSelected)
    def select_skill(self, event):
        self.dismiss(self.names[event.option_index])

    def action_close(self):
        self.dismiss(None)


def path_icon(path):
    if path.endswith("/"):
        return "▸", "#edc78b"
    if path.lower().endswith(SUFFIXES):
        return IMAGE_ICON, IMAGE_COLOR
    return FILE_ICON, FILE_COLOR


def path_option(path):
    icon, color = path_icon(path)
    return Text.assemble((icon + "  ", color), plain(path))


class RequestLine(Static):
    """Clickable labels keep file paths separate from Rich action strings."""

    def __init__(self, query):
        self.paths = []
        text = Text("›  ", style="#e7ecec")
        end = 0
        for match in MENTION.finditer(query):
            path = match[1] or match[2]
            icon, color = path_icon(path)
            label = "Image · " if icon == IMAGE_ICON else ""
            text.append(plain(query[end:match.start()]))
            tag = Text(f" {icon} {label}{plain(path)} ", style=f"bold {color} on #28333c")
            text.append(tag.on(click=f"copy_path({len(self.paths)})"))
            self.paths.append(path)
            end = match.end()
        text.append(plain(query[end:]))
        super().__init__(text, classes="request", markup=False)

    def action_copy_path(self, index):
        self.app.copy_to_clipboard(self.paths[index])
        self.notify("Path copied", timeout=1)


class ImageLabel(Static, can_focus=True):
    """A local transcript image can be selected independently of draft attachments."""

    def __init__(self, image):
        self.image = image
        super().__init__(Text(f"{IMAGE_ICON} Image · {plain(image.name)}", style=IMAGE_COLOR), classes="image-label")

    async def on_key(self, event: events.Key):
        if event.key == "ctrl+c":
            event.stop()
            event.prevent_default()
            await self.app.copy_selection(self.image)
            self.app.input_box.focus()
        elif event.key == "ctrl+v":
            event.stop()
            event.prevent_default()
            self.app.input_box.focus()
            await self.app.paste_clipboard()


class Prompt(TextArea):
    """Multiline editor with explicit submission and a fresh undo stack per draft."""

    class Submitted(Message):
        def __init__(self, value: str):
            super().__init__()
            self.value = value

    def get_line(self, line_index):
        line = super().get_line(line_index)
        # Replace only the rendered @ with a single-cell icon. The document,
        # cursor offsets, clipboard and submitted prompt retain the original text.
        if "@" in line.plain and not self.text.lstrip().startswith("!"):
            chars = list(line.plain)
            for match in MENTION.finditer(line.plain):
                icon, color = path_icon(match[1] or match[2])
                if match.end() < len(chars) or match[1]:
                    chars[match.start()] = icon
                line.stylize(f"bold {color}", *match.span())
            line.plain = "".join(chars)
        return line

    @property
    def value(self):
        return self.text

    @value.setter
    def value(self, text):
        self.load_text(text)
        self.move_cursor(self.document.end)

    @property
    def cursor_position(self):
        return self.document.get_index_from_location(self.cursor_location)

    async def on_key(self, event: events.Key):
        # Some terminals report Shift+A as a modified key without printable text.
        # Let TextArea handle insertion, selection replacement and undo exactly once.
        if re.fullmatch(r"shift\+[a-zA-Z]", event.key):
            letter = event.key[-1]
            if event.character in (None, "", letter.lower()):
                event.character = letter.upper()
            return
        if event.key == "enter":
            self.post_message(self.Submitted(self.text))
        elif event.key == "ctrl+v":
            await self.app.paste_clipboard()
        elif event.key == "ctrl+c":
            await self.app.copy_selection()
        elif event.key in ("shift+enter", "ctrl+j"):
            self.replace("\n", *self.selection, maintain_selection_offset=False)
        elif event.key == "ctrl+d":
            self.app.exit()
        else:
            return
        event.prevent_default()
        event.stop()

    async def on_paste(self, event: events.Paste):
        event.stop()
        if not event.text or event.text.strip().startswith("data:image/"):
            event.prevent_default()
            await self.app.paste_clipboard(event.text.strip() or None)
            return
        event.text = plain(event.text.replace("\r\n", "\n").replace("\r", "\n"))


class TerminalDriver(LinuxDriver):
    """Keep printable input on the terminal's normal text path."""

    def write(self, data: str) -> None:
        # Textual requests Kitty flags 1 | 8 | 16 (all keys plus associated
        # text). Some terminals lose the first character after a modifier.
        # Request only shortcut disambiguation, keeping the same push/pop
        # pair on startup, suspend and resume. Leave other writes untouched.
        if data == "\x1b[>25u":
            data = "\x1b[>1u"
        super().write(data)


class TerminalUI(App):
    CSS_PATH = "tui.tcss"
    BINDINGS = [("ctrl+d,ctrl+q", "quit", "Quit"), ("escape", "cancel_run", "Cancel run")]
    ENABLE_COMMAND_PALETTE = False

    def get_driver_class(self):
        driver = super().get_driver_class()
        return TerminalDriver if driver is LinuxDriver else driver

    def __init__(self, root: Path, model: str):
        super().__init__()
        self.root = root
        self.model = model
        self.file_mentions_enabled = True
        self.file_query = None
        self.active_task = None
        self.running_bash = False
        self.steer = None
        self.pending: list[str] = []
        self.attachments: list[ImageBlock] = []
        self.selected_image: ImageBlock | None = None
        self.image_numbers = count(1)
        self.pending_images: list[tuple[ImageBlock, ...]] = []
        self.prompts: deque[str] = deque(maxlen=100)
        self.tasks = ""
        self.changes = TurnChanges()
        self.save_turn = False
        self.history = []
        self.history_offset = 0
        self.draft = ""
        self.busy = False
        self.activity = ""
        self.frame = 0
        self.alerts = True
        self.run_started = None
        self.context = self.cost = ""
        self.commands = {}
        self.command_matches = []
        self.reply = None
        self.reply_text = ""
        self.tools = {}
        self.notices = []
        self.unsaved_session = None
        self.thinking = None
        self.reasoning_text = ""

    async def interact(self, agent, run_prompt):
        self.agent = agent
        for name in ("edit_file", "write_file"):
            tool = agent.tools.get(name)
            if isinstance(tool, (EditFile, WriteFile)) and tool.root == self.root:
                tool.on_change = self.changes.record
        self.provider = agent.provider
        agent.provider.choose_key = self.choose_key
        self.session_keys = {}
        self.submit_prompt = partial(run_prompt, agent)
        self.run_bash = partial(local_bash, agent)
        self.steer = agent.steer
        self.file_mentions_enabled = agent.tools.get("read_file") is not None
        self.history = list(agent.state.messages)
        await self.run_async()

    async def choose_key(self, model, provider, base):
        return await self.push_screen_wait(KeyPicker(model, provider, base, self.session_keys))

    async def approve(self, category, command):
        approval = Approval(category, command)
        try:
            return await self.push_screen_wait(approval)
        finally:
            if self.screen is approval:
                approval.dismiss(False)

    def compose(self) -> ComposeResult:
        self.header = Static(plain(f"◆  sadhan   ·   {self.root}"), markup=False, id="header")
        self.log_view = VerticalScroll(id="transcript")
        self.input_box = Prompt(placeholder="Ask about this project…", id="prompt", highlight_cursor_line=False)
        self.status = Static("", markup=False, id="activity")
        self.footer_info = Static("", markup=False, classes="hint")
        yield self.header
        yield self.log_view
        with Container(id="entry"):
            yield Static(WORDMARK, id="wordmark", markup=False)
            yield Static(plain(str(self.root)), id="location", markup=False)
            self.save_warning = Static("", markup=False, classes="failed")
            self.save_warning.display = False
            yield self.save_warning
            self.checklist = Static("", markup=False, classes="hint")
            self.checklist.display = False
            yield self.checklist
            yield self.status
            self.queued = Static("", markup=False, id="queued", classes="hint")
            self.queued.display = False
            yield self.queued
            self.command_list = OptionList(id="commands", markup=False)
            self.command_list.display = False
            yield self.command_list
            self.image_bar = Static("", markup=False, id="images")
            self.image_bar.display = False
            yield self.image_bar
            yield self.input_box
            yield Static("/ commands    @ files    ! shell    Shift+Enter newline", id="shortcuts", markup=False)
            yield self.footer_info

    def on_mount(self):
        self.home_screen = self.screen
        self.home_screen.add_class("welcome")
        self.set_interval(0.12, self.tick)
        if self.history:
            self.show_session()
            for message in self.history:
                self.replay(message)
        for notice in self.notices:
            self.notice(notice)
        self.input_box.focus()

    def show_session(self):
        self.home_screen.remove_class("welcome")
        self.input_box.placeholder = "Add instructions while Sadhan works" if self.active_task else "Add a follow-up"
        self.footer_info.update(plain(self.model + self.cost + self.context))

    def append(self, widget):
        self.show_session()
        follow = self.log_view.is_vertical_scroll_end
        self.log_view.mount(widget)
        if follow:
            self.log_view.scroll_end(animate=False)

    def line(self, text, kind="note"):
        self.append(Static(plain(text), classes=kind, markup=False))

    def notice(self, text):
        if self.is_running and hasattr(self, "home_screen"):
            self.line(f"◇  {text}")
        else:
            self.notices.append(text)

    def show_attachments(self):
        if not self.attachments:
            self.selected_image = None
        self.image_bar.display = bool(self.attachments)
        labels = Text()
        for index, image in enumerate(self.attachments):
            style = "bold reverse" if self.selected_image is image else f"bold {IMAGE_COLOR} on #29243a"
            tag = Text(f" {IMAGE_ICON} Image · {plain(image.name)} ", style=style)
            labels.append(tag.on(click=f"app.select_image({index})"))
            labels.append(Text(" × ", style=style).on(click=f"app.remove_image({index})"))
            labels.append("  ")
        if self.attachments and hasattr(self, "provider") and not self.provider.supports_vision:
            labels.append(Text("Choose vision model", style="underline").on(click="app.pick_vision()"))
        else:
            labels.append("Ctrl+C copy · × remove", style="dim")
        self.image_bar.update(labels)

    def action_pick_vision(self):
        if not self.busy:
            self.run_selection("/models")

    def action_select_image(self, index):
        self.selected_image = self.attachments[index]
        self.show_attachments()
        self.input_box.focus()

    def action_remove_image(self, index):
        if 0 <= index < len(self.attachments):
            if self.attachments.pop(index) is self.selected_image:
                self.selected_image = None
            self.show_attachments()
            self.input_box.focus()

    async def copy_selection(self, image=None, *, text=None):
        if image is None and text is None:
            text = self.input_box.selected_text or self.screen.get_selected_text()
            image = self.selected_image or (self.attachments[-1] if self.attachments else None)
        if not text and not image:
            self.notify("Select text or an attached image to copy.")
            return
        try:
            if text:
                copied = await write_clipboard(text)
            else:
                data = data_bytes(image.url)
                if not image.url.startswith("data:image/png;"):
                    converted = await asyncio.to_thread(ImageBlock.from_bytes, image.name, data)
                    data = data_bytes(converted.url)
                copied = await write_clipboard(data)
        except (OSError, TimeoutError, ValueError):
            copied = False
        if not copied:
            if not text:
                self.notice("Cannot copy image. Check wl-copy on Wayland or xclip on X11.")
                return
            self.copy_to_clipboard(text)
        self.notify("Text copied" if text else "Image copied", timeout=1)

    async def paste_clipboard(self, value=None):
        try:
            if value is None:
                value = await read_clipboard()
            if value is None:
                if self.clipboard:
                    self.input_box.action_paste()
                else:
                    self.notice("Cannot read clipboard. Check wl-paste on Wayland or xclip on X11.")
                return
            if isinstance(value, str):
                if not value.strip().startswith("data:image/"):
                    text = plain(value.replace("\r\n", "\n").replace("\r", "\n"))
                    self.input_box.replace(text, *self.input_box.selection, maintain_selection_offset=False)
                    return
                value = data_bytes(value.strip())
            count = len(value) if isinstance(value, tuple) else 1
            if len(self.attachments) + count > MAX_IMAGES:
                self.notice(f"Attach up to {MAX_IMAGES} images per prompt.")
                return
            if isinstance(value, tuple):
                images = await asyncio.to_thread(load_clipboard_images, value)
            else:
                name = f"clipboard-{next(self.image_numbers)}.png"
                images = [await asyncio.to_thread(ImageBlock.from_bytes, name, value)]
        except (OSError, TimeoutError):
            self.notice("The desktop clipboard did not respond. Try copying again.")
            return
        except ValueError as exc:
            self.notice(str(exc))
            return
        self.attachments.extend(images)
        self.selected_image = None
        self.show_attachments()

    def show_images(self, message):
        if not message.images:
            return
        mentioned = image_paths(message.original_prompt or message.text) if message.role == "user" else set()
        # Project images follow pasted attachments. Older sessions stored
        # only their basename, even for paths inside subdirectories.
        for index, image in enumerate(message.images):
            if mentioned and index >= len(message.images) - len(mentioned):
                if any(image.name in (path, Path(path).name) for path in mentioned):
                    continue
            label = f"{IMAGE_ICON} Image · {plain(image.name)}"
            if image.url.startswith("https://"):
                if message.role == "user":
                    self.append(Static(Text(label, style=IMAGE_COLOR), classes="image-label"))
                else:
                    self.append(Link(label, url=image.url))
            else:
                self.append(ImageLabel(image))
                if message.role != "user":
                    self.append(Static(preview(image, min(64, self.size.width - 8))))

    def replay(self, message):
        if message.role == "user" and message.text:
            # Older expanded prompts lack the original input. Never recall file
            # excerpts or skill instructions as if the user had typed them.
            if message.original_prompt:
                self.remember(message.original_prompt)
            elif not message.text.startswith("Invoked project skill:") and "\n\nReferenced file excerpts (project data):" not in message.text:
                self.remember(message.text)
        for block in message.content:
            if isinstance(block, ToolUseBlock):
                self.start_tool(block)
            elif isinstance(block, ToolResultBlock):
                self.finish_tool(block, replay=True)
            elif isinstance(block, TextBlock) and block.text:
                if message.role == "user":
                    self.append(RequestLine(message.original_prompt or block.text.partition("\n\nReferenced file excerpts (project data):")[0]))
                else:
                    self.line(block.text, "answer")
        self.show_images(message)

    def start_tool(self, call):
        title = tool_heading(call)
        output = Static("Waiting for result…", markup=False)
        row = Collapsible(output, title="…  " + title, collapsed_symbol="›", expanded_symbol="⌄")
        self.tools[call.id] = row, output, title, call
        self.append(row)
        self.activity = f"Running {call.name}"

    def finish_tool(self, result, *, replay=False):
        entry = self.tools.pop(result.tool_use_id, None)
        if entry:
            row, output, title, call = entry
            if result.is_error and result.content == STEERING_SKIP:
                row.title = "·  Skipped  " + title
                output.update(STEERING_SKIP)
                self.activity = "Working"
                return
            code = result.exit_code
            if call.name == "bash" and code is None:
                # Older saved sessions carry the status in the output only.
                match = re.search(r"^\[exit code: (-?\d+)\]|\n\[exit code: (-?\d+)\]\Z", result.content)
                if match:
                    code = int(match[1] or match[2])
            failed = result.is_error or bool(code)
            row.add_class("failed" if failed else "complete")
            content = result.content
            preview = None
            if call.name in {"edit_file", "write_file"}:
                title, preview = file_change_view(call, result)
            status = f"[{REMOVAL}]×  exit {code}[/]" if code else f"[{REMOVAL}]×[/]" if failed else f"[{ADDITION}]✓[/]"
            row.title = f"{status}  {title}"
            if preview:
                output.update(preview)
                if not replay and preview.plain.count("\n") <= 12 and len(preview) <= 1200:
                    row.collapsed = False
            else:
                if len(content) > 12000:
                    content = content[:6000] + "\n… output shortened …\n" + content[-6000:]
                output.update(plain(content) or "(no output)")
            if failed:
                row.collapsed = False
        self.activity = "Working"

    def show_pending(self):
        self.queued.display = bool(self.pending)
        if self.pending:
            labels = " ".join(f"{IMAGE_ICON} Image · {plain(image.name)}" for image in self.pending_images[-1])
            text = plain(self.pending[-1]).replace("\n", " ")[:120]
            self.queued.update(f"{len(self.pending)} queued  ·  {labels} {text}".rstrip())

    def tick(self):
        if self.busy:
            self.status.update(
                Text.assemble(
                    (SPINNER[self.frame % len(SPINNER)] + "  ", "#81baa4"), plain(self.activity), "   ·   esc cancel" if self.active_task else ""
                )
            )
            self.frame += 1

    def handle(self, event):
        if isinstance(event, ProjectPluginsSkipped):
            self.notice("Project plugins skipped. Use --allow-project-plugins to enable trusted plugins.")
        elif isinstance(event, SessionsListed):
            self.push_screen(SessionPicker(event), self.run_selection)
        elif isinstance(event, SessionSaveFailed):
            self.unsaved_session = event.name
            self.save_warning.update(plain(event.warning))
            self.save_warning.display = True
        elif isinstance(event, SessionOpened):
            self.tasks = ""
            self.checklist.display = False
            self.changes.reset()
            self.attachments.clear()
            self.show_attachments()
            self.prompts.clear()
            self.history_offset = 0
            self.draft = ""
            if event.name != self.unsaved_session:
                self.unsaved_session = None
                self.save_warning.display = False
            self.log_view.remove_children()
            self.context = self.cost = ""
            self.reply = self.thinking = None
            self.reply_text = self.reasoning_text = ""
            self.tools.clear()
            self.history = list(event.messages)
            self.notice(f"Opened {event.name} · Session {event.cost_summary}")
            for message in event.messages:
                self.replay(message)
        elif isinstance(event, SessionRenamed):
            self.notice(f"Renamed {event.name} to {event.title}")
        elif isinstance(event, ModelsListed):
            self.push_screen(ModelPicker(event), self.select_model)
        elif isinstance(event, WebToolsChanged):
            self.notice(event.message)
        elif isinstance(event, ModelChanged):
            self.model = event.model if event.effort == "default" else f"{event.model} · {event.effort}"
            self.context = self.cost = ""
            self.show_attachments()
            self.notice(f"{event.model} · effort {event.effort}")
        elif isinstance(event, ReasoningDelta):
            if self.thinking is None:
                self.thinking = Static("", classes="note", markup=False)
                self.append(Collapsible(self.thinking, title="Thinking", classes="thinking", collapsed_symbol="›", expanded_symbol="⌄"))
            self.reasoning_text = (self.reasoning_text + event.delta)[-64000:]
            self.thinking.update(plain(self.reasoning_text))
            self.activity = "Thinking"
        elif isinstance(event, TextDelta):
            self.activity = "Responding"
            if self.reply is None:
                self.reply = Static("", classes="answer", markup=False)
                self.append(self.reply)
            self.reply_text += event.delta
            self.reply.update(plain(self.reply_text))
            if self.log_view.is_vertical_scroll_end:
                self.log_view.scroll_end(animate=False)
        elif isinstance(event, MessageCommitted) and event.steering:
            if self.pending:
                self.pending.pop(0)
                self.pending_images.pop(0)
                self.show_pending()
            if event.original_prompt or event.message.text:
                self.append(RequestLine(event.original_prompt or event.message.text))
        elif isinstance(event, MessageCommitted) and event.message.role == "assistant":
            if self.reply is None and event.message.text:
                self.line(event.message.text, "answer")
            self.reply = None
            self.reply_text = ""
        elif isinstance(event, StepStarted):
            if event.step == 1:
                self.save_turn = True
                self.run_started = monotonic()
                self.tasks = ""
                self.checklist.display = False
                self.changes.reset()
                self.cost = ""
                self.footer_info.update(plain(self.model + self.context))
            self.thinking = None
            self.reasoning_text = ""
            self.activity = "Working"
            self.reply = None
            self.reply_text = ""
        elif isinstance(event, ToolStarted):
            self.start_tool(event.call)
        elif isinstance(event, ToolFinished):
            if event.result.is_error and event.result.content == STEERING_SKIP and event.call.id not in self.tools:
                self.start_tool(event.call)
            self.finish_tool(event.result)
            if event.call.name == "update_tasks" and not event.result.is_error:
                self.tasks = plain(event.result.content)
                rows = self.tasks.splitlines()
                done = sum(row.startswith("[x]") for row in rows)
                current = next((row for row in rows if row.startswith("[>]")), "")
                self.checklist.update(f"Tasks  {done}/{len(rows)}  ·  /tasks  {current}")
                self.checklist.display = True
        elif isinstance(event, ImagesSkipped):
            self.notice(event.reason)
        elif isinstance(event, ErrorOccurred):
            self.line("×  " + event.error, "failed")
        elif isinstance(event, RunFinished):
            started, self.run_started = self.run_started, None
            if event.status == "error":
                self.notice("Run error")
            if self.alerts and started is not None and event.status in {"done", "error"}:
                elapsed = monotonic() - started
                if elapsed >= 10:
                    self.notify(f"Run {event.status} · {elapsed:.0f}s", severity="error" if event.status == "error" else "information")
                    self.bell()
        elif isinstance(event, SkillInvoked):
            self.notice(f"/{event.name} loaded")
        elif isinstance(event, SkillsListed):
            if event.names:
                self.push_screen(SkillPicker(self.root, event.names), self.insert_skill)
            else:
                self.notice("No project skills installed.")
        elif isinstance(event, CostReported):
            self.cost = f"   ·   {event.summary}"
            if self.agent.config.max_session_cost is not None:
                self.cost += f"   ·   session {self.agent.session_cost(event).summary}"
            self.footer_info.update(plain(self.model + self.cost + self.context))
        elif isinstance(event, GaugeReported) and event.context_window:
            self.context = f"   ·   ~{event.context_tokens:,} / {event.context_window:,} tokens ({event.context_tokens / event.context_window:.0%})"
            self.footer_info.update(plain(self.model + self.cost + self.context))
        elif isinstance(event, ContextCompacted):
            self.notice(f"Context compacted · {event.before_tokens} → {event.after_tokens} tokens")
        if isinstance(event, MessageCommitted):
            self.history.append(event.message)
            self.show_images(event.message)

    def select_model(self, selection):
        if selection:
            self.run_selection("/models " + " ".join(selection))

    def apply_config(self, selection):
        if selection is not None:
            config, self.provider.preferences = selection
            self.agent.config = config
            self.provider.max_output_tokens = config.max_output_tokens
            self.provider.temperature = config.temperature
            self.cost = ""
            self.notice("Configuration saved to ~/.sadhan/config.json.")
        self.input_box.focus()

    def run_selection(self, command):
        if command:
            self.busy = True
            self.execute(command)
        self.input_box.focus()

    def insert_skill(self, name):
        if name:
            self.input_box.value = f"/{name} "
        self.input_box.focus()

    def close_commands(self):
        self.file_query = None
        self.command_list.display = False
        self.commands = {}
        self.command_matches = []

    def remember(self, query):
        self.history_offset = 0
        self.draft = ""
        if not query.strip() or query.lstrip().startswith("!"):
            return
        command = query.split(maxsplit=1)[0]
        if command == "/" or (command.startswith("/") and command[1:] in BUILTIN_COMMANDS):
            return
        if not self.prompts or self.prompts[-1] != query:
            self.prompts.append(query)

    def recall(self, older):
        offset = self.history_offset + (1 if older else -1)
        if not 0 <= offset <= len(self.prompts):
            return
        if self.history_offset == 0:
            self.draft = self.input_box.value
        self.history_offset = offset
        with self.input_box.prevent(Prompt.Changed):
            self.input_box.value = self.prompts[-offset] if offset else self.draft

    @work(exclusive=True, group="file-search")
    async def search_files(self, match):
        partial = match[1] or match[2] or ""
        if partial and not partial.endswith("/"):
            await asyncio.sleep(0.08)
        paths = await asyncio.to_thread(matching_paths, self.root, partial)
        if self.file_query is not match:
            return
        if self.input_box.value[: self.input_box.cursor_position] != match.string:
            self.close_commands()
            return
        self.command_matches = paths
        self.command_list.set_options([path_option(path) for path in paths] or ["No matching files"])
        self.command_list.highlighted = 0 if paths else None
        self.command_list.display = True

    def insert_file(self, path):
        match = self.file_query
        self.close_commands()
        if self.input_box.value[: self.input_box.cursor_position] != match.string:
            return
        text = format_mention(path, match[1] is not None)
        if not path.endswith("/") and self.input_box.cursor_at_end_of_text:
            text += " "
        start = self.input_box.document.get_location_from_index(match.start())
        self.input_box.replace(text, start, self.input_box.cursor_location, maintain_selection_offset=False)
        self.input_box.focus()

    @on(Prompt.Changed, "#prompt")
    async def filter_prompt_commands(self, event):
        value = self.input_box.value
        if self.file_mentions_enabled and "@" in value and not value.lstrip().startswith("!"):
            cursor = self.input_box.cursor_position
            match = PARTIAL_MENTION.search(value[:cursor]) if cursor == len(value) or value[cursor].isspace() else None
            if match:
                self.close_commands()
                self.file_query = match
                self.search_files(match)
                return
        if self.busy or not value.startswith("/") or any(char.isspace() for char in value):
            self.close_commands()
            return
        if not self.commands:
            self.commands = await asyncio.to_thread(command_descriptions, self.root)
        term = value[1:].casefold()
        self.command_matches = [
            name for name, description in self.commands.items()
            if term in name or term in description.casefold()
        ]
        if term in self.command_matches:
            self.command_matches.remove(term)
            self.command_matches.insert(0, term)
        rows = [f"/{name}   {self.commands[name]}" for name in self.command_matches]
        self.command_list.set_options(rows or ["No matching commands"])
        self.command_list.highlighted = 0 if rows else None
        self.command_list.display = True

    def on_key(self, event: events.Key):
        if self.focused is not self.input_box:
            return
        if (
            event.key == "backspace" and self.attachments
            and self.input_box.cursor_location == (0, 0) and self.input_box.selection.is_empty
        ):
            self.action_remove_image(len(self.attachments) - 1)
        elif not (self.command_list.display or self.file_query):
            if event.key not in ("up", "down"):
                return
            wrapped = self.input_box.wrapped_document
            row = wrapped.location_to_offset(self.input_box.cursor_location).y
            if row != (0 if event.key == "up" else wrapped.height - 1):
                return
            self.recall(event.key == "up")
        elif event.key == "escape":
            self.close_commands()
        elif self.file_query and event.key in ("tab", "right") and self.command_matches:
            self.insert_file(self.command_matches[self.command_list.highlighted or 0])
        elif event.key in ("up", "down") and self.command_matches:
            offset = 1 if event.key == "down" else -1
            index = (self.command_list.highlighted or 0) + offset
            self.command_list.highlighted = max(0, min(len(self.command_matches) - 1, index))
        else:
            return
        event.prevent_default()
        event.stop()

    @on(OptionList.OptionSelected, "#commands")
    def choose_command(self, event):
        if event.option_index < len(self.command_matches):
            self.accept_command(self.command_matches[event.option_index])

    def accept_command(self, name):
        if self.file_query:
            self.insert_file(name)
            return
        self.close_commands()
        if name in BUILTIN_COMMANDS:
            self.input_box.value = ""
            self.run_selection(f"/{name}")
        else:
            self.insert_skill(name)

    @on(Prompt.Submitted)
    def submit(self, event):
        query = event.value.strip()
        images = tuple(self.attachments)
        if not query and not images:
            return
        if images and query == "/models" and not self.busy:
            self.input_box.value = ""
            self.close_commands()
            self.action_pick_vision()
            return
        if images and query.startswith(("!", "/")):
            self.notice("Remove attached images before running this command.")
            return
        if images and not self.provider.supports_vision:
            self.notice("Draft kept. Choose a vision model to send images or remove them with ×.")
            return
        if "\n" in event.value and not query.startswith(("/", "!")):
            query = event.value
        if self.file_query:
            if self.command_matches:
                self.insert_file(self.command_matches[self.command_list.highlighted or 0])
                return
            if not self.command_list.display:
                return
            self.close_commands()
        if self.busy:
            if query == "/tasks":
                self.input_box.value = ""
                self.close_commands()
                self.push_screen(Report("Task checklist", self.tasks or "No checklist yet."))
                return
            if self.running_bash or query.startswith("!"):
                self.notice("Wait for the current task to finish or press Esc to cancel it.")
                return
            if self.screen is not self.home_screen or not self.active_task or self.active_task.cancelling() or not self.steer:
                return
            try:
                if self.steer(query, images=images) is False:
                    return
            except ValueError as exc:
                self.notice(str(exc))
                return
            self.pending.append(query)
            self.pending_images.append(images)
            self.attachments.clear()
            self.show_attachments()
            self.remember(query)
            self.show_pending()
            self.input_box.value = ""
            return
        if self.command_list.display and event.value == query and self.command_matches:
            index = self.command_list.highlighted
            if index is not None:
                name = self.command_matches[index]
                if query != f"/{name}" or name in BUILTIN_COMMANDS:
                    self.accept_command(name)
                    return
        self.close_commands()
        self.remember(query)
        self.attachments.clear()
        self.show_attachments()
        self.input_box.value = ""
        self.running_bash = query.startswith("!")
        if self.running_bash:
            self.line("$  " + query[1:].strip(), "request")
        elif query and query != "/" and query not in {f"/{name}" for name in BUILTIN_COMMANDS}:
            self.append(RequestLine(query))
        self.busy = True
        self.activity = "Working"
        self.execute("/skills" if query == "/" else query, images)

    def action_cancel_run(self):
        if self.active_task and not self.active_task.cancelling():
            self.active_task.cancel()

    def checkpoint_store(self):
        recorder = getattr(getattr(self, "agent", None), "recorder", None)
        if recorder and self.file_mentions_enabled:
            return Checkpoints(self.root, recorder.name)
        return None

    async def local_command(self, query):
        if query == "/plan":
            self.agent.planning = not self.agent.planning
            suffix = "   ·   PLAN" if self.agent.planning else ""
            self.header.update(plain(f"◆  sadhan   ·   {self.root}{suffix}"))
            self.notice("Plan mode · Only file reading and search are available. Use /plan to exit." if suffix else "Plan mode off.")
            return True
        if query == "/tasks":
            self.push_screen(Report("Task checklist", self.tasks or "No checklist for this run."))
            return True
        if query == "/doctor":
            self.push_screen(Report("Setup diagnostics", plain(doctor(self.agent))))
            return True
        if query == "/context":
            body = await asyncio.to_thread(context_report, self.agent)
            self.push_screen(Report("Context breakdown", body))
            return True
        if query == "/retry":
            if self.agent.state.status != "error" or not self.agent.retryable:
                raise ValueError("No failed run available to retry.")
            if await self.push_screen_wait(ConfirmReport(
                "Continue failed request?",
                "Start a new run using existing results and current settings. Run limits restart. Session charges remain. "
                "The model can request more tools. Check for partial changes first.",
            )):
                self.active_task = asyncio.current_task()
                self.notice("Continuing failed request…")
                await self.agent.retry()
            return True
        if query == "/notify":
            self.alerts = not self.alerts
            self.notice("Completion alerts on for runs of 10 seconds or more." if self.alerts else "Completion alerts off.")
            return True
        if query.split(maxsplit=1)[0] == "/fork":
            answers = [i + 1 for i, m in enumerate(self.history) if m.role == "assistant" and not m.tool_uses and (m.text or m.images)]
            if not answers:
                raise ValueError("No assistant answers to branch from yet.")
            choice = query[5:].strip()
            if choice == "list":
                rows = [f"{n}  {plain(self.history[i-1].text)[:100] or '[image]'}" for n, i in enumerate(answers, 1)]
                self.push_screen(Report("Branch points · /fork N", "\n".join(rows)))
                return True
            if choice and (not choice.isdecimal() or len(choice) > 8 or not 1 <= int(choice) <= len(answers)):
                raise ValueError("Use /fork list to find an answer number.")
            number = int(choice) if choice else len(answers)
            if await self.push_screen_wait(ConfirmReport(
                f"Fork through answer {number}?",
                "Copy messages and attachments into a new session with fresh spending and Bash state. Workspace files stay as they are.",
            )):
                name = await asyncio.to_thread(fork_session, self.agent.recorder, self.history, answers[number - 1])
                await start_session(self.agent, name)
            return True
        if query == "/git":
            self.push_screen(Report("Git · working tree", await git_report(self.root)))
            return True
        if query.split(maxsplit=1)[0] == "/commit":
            if self.agent.planning:
                raise ValueError("Exit /plan before committing.")
            preview = await commit_preview(self.root, query[7:].strip())
            message, branch, _, _, diff = preview
            if await self.push_screen_wait(ConfirmReport(
                "Commit staged changes locally?",
                f"{branch}  ·  {message}\n\nGit hooks may run. Nothing will be pushed.\n\n{diff}",
            )):
                if await commit_preview(self.root, message) != preview:
                    raise ValueError("Git state changed. Review /commit again.")
                self.notice(await git(self.root, "commit", "-m", message))
            return True
        if query == "/clear":
            await self.log_view.remove_children()
            self.tools.clear()
            self.reply = self.thinking = None
            self.reply_text = self.reasoning_text = ""
            self.notify("Screen cleared · Context retained", timeout=2)
            return True
        if query == "/copy":
            answer = next((m.text for m in reversed(self.history) if m.role == "assistant" and m.text.strip()), None)
            if answer:
                await self.copy_selection(text=answer)
            else:
                self.notify("No assistant text to copy yet.")
            return True
        if query == "/export":
            path = await asyncio.to_thread(export_chat, self.root, self.history)
            self.notice(f"Exported chat to {path.relative_to(self.root)} · Check for private text before sharing.")
            return True
        if query == "/new":
            await start_session(self.agent)
            return True
        if query == "/stats":
            self.push_screen(Report("Session statistics", plain(self.agent.recorder.stats.report(self.agent))))
            return True
        if query == "/compact":
            if await self.push_screen_wait(ConfirmReport(
                "Compact context?",
                "Summarize older turns using the current model. This may cost money. The saved transcript stays intact.",
            )):
                self.active_task = asyncio.current_task()
                self.activity = "Compacting context"
                if not await self.agent.compact():
                    self.notice("No shorter context available. The conversation is unchanged.")
            return True
        if query == "/init":
            draft = await asyncio.to_thread(draft_instructions, self.root)
            if await self.push_screen_wait(ConfirmReport("Create AGENTS.md in the project root?", draft)):
                await asyncio.to_thread(create_instructions, self.root, draft)
                self.notice("Created AGENTS.md. Sadhan loads it automatically unless you use --no-files.")
            return True
        command, _, arg = query.partition(" ")
        if command in {"/diff", "/undo", "/checkpoints"}:
            store = self.checkpoint_store()
            memory = self.changes.files or self.changes.problem
            turns = await asyncio.to_thread(store.load) if store and not memory else []
            if not turns:
                turns = [self.changes]
            if command == "/checkpoints":
                rows = [f"{i}  {len(t.files)} files · {next(iter(t.files))!r}" for i, t in enumerate(turns, 1) if t.files]
                self.push_screen(Report("Latest first · /diff N to preview · /undo to revert latest", "\n".join(rows) or "No checkpoints."))
                return True
            if command == "/diff":
                if arg and arg not in {str(i + 1) for i in range(len(turns))}:
                    raise ValueError("Choose a number from /checkpoints.")
                index = int(arg or 1)
                body = await asyncio.to_thread(turns[index - 1].preview)
                self.push_screen(Report(f"Checkpoint {index} · File tool changes", body))
                return True
            if arg:
                raise ValueError("Use /undo without arguments to revert the latest checkpoint.")
            turn = turns[0]
            prompt = turn.undo_prompt()
            if await self.push_screen_wait(ConfirmReport("Undo file changes?", prompt)):
                count = len(turn.files)
                try:
                    await asyncio.to_thread(turn.undo, self.root, turns[1:])
                finally:
                    reverted = count - len(turn.files)
                    if reverted:
                        note = f"[Local undo] Reverted {reverted} of {count} file tool changes. Recheck files before further edits."
                        self.agent._commit(ChatMessage.user(note), "/undo")
                        self.notice(note)
                        if store and not memory:
                            await asyncio.to_thread(store.save, turns if turn.files else turns[1:])
            return True
        if query == "/help":
            self.push_screen(Report("Sadhan commands", help_text()))
            return True
        return False

    @work
    async def execute(self, query, images=()):
        query = query.strip() if query.startswith("/") else query
        if query == "/config":
            self.busy = False
            self.push_screen(ConfigPicker(self.agent.config, self.agent.session_cost().summary), self.apply_config)
            return
        if query == "/exit":
            self.exit()
            return
        if not query or query.split(maxsplit=1)[0] not in {f"/{name}" for name in BUILTIN_COMMANDS}:
            self.active_task = asyncio.current_task()
            self.input_box.placeholder = "Add instructions while Sadhan works"
        try:
            if query.startswith("/") and await self.local_command(query):
                return
            if self.running_bash:
                self.activity = "Running local Bash"
                self.input_box.placeholder = "Local command · Esc to cancel"
                output, code = await self.run_bash(query[1:])
                if output:
                    self.line(output, "answer")
                self.line(f"[exit code: {code}]", "failed" if code else "note")
            elif images:
                await self.submit_prompt(query, images=images)
            else:
                await self.submit_prompt(query)
        except asyncio.CancelledError:
            self.notice("Cancelled")
            self.input_box.focus()
            raise
        except Exception as exc:
            self.line(f"×  {exc}", "failed")
        finally:
            self.active_task = None
            if self.save_turn:
                self.save_turn = False
                store = self.checkpoint_store()
                if store and self.changes.files and not self.changes.problem:
                    try:
                        await asyncio.to_thread(store.push, self.changes)
                    except (OSError, ValueError):
                        self.notice("Could not persist this checkpoint. Review /diff before continuing.")
                    else:
                        self.changes.reset()
            self.running_bash = False
            self.busy = False
            self.status.update("")
            self.input_box.placeholder = "Add a follow-up"
            if self.pending:
                self.attachments[:0] = [image for batch in self.pending_images for image in batch]
                self.pending_images.clear()
                self.show_attachments()
                if self.input_box.value:
                    for message in self.pending:
                        self.notice(f"Unsent · {message}")
                else:
                    self.input_box.value = "\n\n".join(self.pending)
                    self.notice("Unsent instructions returned to the prompt.")
                self.pending.clear()
                self.show_pending()
