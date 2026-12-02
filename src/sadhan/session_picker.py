from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static

from .event import SessionsListed


class SessionPicker(ModalScreen[str | None]):
    BINDINGS = [
        ("escape", "cancel", "Close"),
        ("f2", "rename", "Rename"),
        Binding("down", "move(1)", priority=True),
        Binding("up", "move(-1)", priority=True),
    ]

    def __init__(self, event: SessionsListed):
        super().__init__()
        self.names = []
        self.titles = event.titles
        self.active = event.active
        self.resume = event.resume

    def compose(self) -> ComposeResult:
        yield Static("/resume" if self.resume else "/sessions", classes="heading")
        yield Input(placeholder="Filter by title or ID", id="session-search")
        yield OptionList(markup=False)
        yield Input(placeholder="New session title", max_length=80, id="session-title")
        yield Static("↑ ↓ select   ·   enter open   ·   F2 rename   ·   esc close", classes="hint")

    def on_mount(self):
        self.query_one("#session-title").display = False
        self.filter_sessions("")
        self.query_one("#session-search").focus()

    @on(Input.Changed, "#session-search")
    def search(self, event):
        self.filter_sessions(event.value)

    def filter_sessions(self, query):
        term = query.strip().casefold()
        self.names = [name for name, title in self.titles.items() if term in name.casefold() or term in title.casefold()]
        options = self.query_one(OptionList)
        labels = []
        for name in self.names:
            title = self.titles[name]
            labels.append(("● " if name == self.active else "  ") + (f"{title}   {name}" if title else name))
        empty = "No saved sessions in this project" if self.resume and not self.titles else "No matching sessions"
        options.set_options(labels or [empty])
        options.highlighted = self.names.index(self.active) if self.active in self.names else (0 if self.names else None)

    def action_move(self, offset):
        options = self.query_one(OptionList)
        if self.names and not options.disabled:
            options.highlighted = max(0, min(len(self.names) - 1, (options.highlighted or 0) + offset))

    @on(Input.Submitted, "#session-search")
    @on(OptionList.OptionSelected)
    def open_session(self):
        index = self.query_one(OptionList).highlighted
        if self.names and index is not None:
            self.dismiss(f"/sessions open {self.names[index]}")

    def action_rename(self):
        index = self.query_one(OptionList).highlighted
        field = self.query_one("#session-title", Input)
        if not self.names or index is None or field.display:
            return
        field.value = self.titles[self.names[index]]
        field.display = True
        self.query_one("#session-search").display = False
        self.query_one(OptionList).disabled = True
        self.query_one(".hint", Static).update("enter save   ·   esc cancel")
        field.focus()

    @on(Input.Submitted, "#session-title")
    def save(self, event):
        title = event.value.strip()
        if title:
            name = self.names[self.query_one(OptionList).highlighted]
            self.dismiss(f"/sessions rename {name} {title}")

    def action_cancel(self):
        self.dismiss(None)
