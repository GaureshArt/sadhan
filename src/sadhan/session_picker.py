from textual import on
from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static

from .event import SessionsListed


class SessionPicker(ModalScreen[str | None]):
    BINDINGS = [("escape", "cancel", "Close"), ("f2", "rename", "Rename")]

    def __init__(self, event: SessionsListed):
        super().__init__()
        self.names = list(event.titles)
        self.titles = event.titles
        self.active = event.active

    def compose(self) -> ComposeResult:
        yield Static("/sessions", classes="heading")
        labels = [("● " if name == self.active else "  ") + (f"{title}   {name}" if title else name) for name, title in self.titles.items()]
        yield OptionList(*labels, markup=False)
        yield Input(placeholder="New session title", max_length=80)
        yield Static("↑ ↓ select   ·   enter open   ·   F2 rename   ·   esc close", classes="hint")

    def on_mount(self):
        self.query_one(Input).display = False
        options = self.query_one(OptionList)
        options.highlighted = self.names.index(self.active)
        options.focus()

    @on(OptionList.OptionSelected)
    def open_session(self, event):
        self.dismiss(f"/sessions open {self.names[event.option_index]}")

    def action_rename(self):
        index = self.query_one(OptionList).highlighted
        field = self.query_one(Input)
        if index is None or field.display:
            return
        field.value = self.titles[self.names[index]]
        field.display = True
        self.query_one(OptionList).disabled = True
        self.query_one(".hint", Static).update("enter save   ·   esc cancel")
        field.focus()

    @on(Input.Submitted)
    def save(self, event):
        title = event.value.strip()
        if title:
            name = self.names[self.query_one(OptionList).highlighted]
            self.dismiss(f"/sessions rename {name} {title}")

    def action_cancel(self):
        self.dismiss(None)
