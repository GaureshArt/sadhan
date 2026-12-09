from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static

from .event import ModelsListed


class ModelPicker(ModalScreen[tuple[str, str] | None]):
    BINDINGS = [
        Binding("tab", "cycle_effort", priority=True),
        Binding("down", "move(1)", priority=True),
        Binding("up", "move(-1)", priority=True),
        ("escape", "close", "Close"),
    ]

    def __init__(self, catalog: ModelsListed):
        super().__init__()
        self.catalog = catalog
        self.efforts = {catalog.active: catalog.effort}
        self.names = []

    def compose(self) -> ComposeResult:
        yield Input(placeholder="/models   Search models", id="model-search")
        yield OptionList(markup=False)
        yield Static("", id="effort", markup=False)
        hint = "↑ ↓ select   ·   tab effort   ·   enter choose credentials   ·   esc close"
        yield Static(f"{self.catalog.source}   ·   {hint}", classes="hint", markup=False)

    def on_mount(self):
        self.filter_models("")
        self.query_one(Input).focus()

    def filter_models(self, query):
        models = self.catalog.models
        self.names = [name for name in models if query.casefold() in name.casefold()]
        options = self.query_one(OptionList)
        options.set_options([("● " if name == self.catalog.active else "  ") + name for name in self.names])
        if self.names:
            options.highlighted = self.names.index(self.catalog.active) if self.catalog.active in self.names else 0
        self.show_effort()

    @on(Input.Changed)
    def search(self, event):
        self.filter_models(event.value)

    def selected(self):
        index = self.query_one(OptionList).highlighted
        return self.names[index] if index is not None and index < len(self.names) else None

    @on(OptionList.OptionHighlighted)
    def show_effort(self):
        name = self.selected()
        value = "No matching models"
        if name:
            current = self.efforts.get(name, "default")
            levels = "   ".join(f"[{level}]" if level == current else level for level in self.catalog.models[name])
            value = f"Effort   {levels}"
        self.query_one("#effort", Static).update(value)

    def action_move(self, offset):
        options = self.query_one(OptionList)
        if self.names:
            options.highlighted = max(0, min(len(self.names) - 1, (options.highlighted or 0) + offset))

    def action_cycle_effort(self):
        name = self.selected()
        if name:
            levels = self.catalog.models[name]
            self.efforts[name] = levels[(levels.index(self.efforts.get(name, "default")) + 1) % len(levels)]
            self.show_effort()

    @on(Input.Submitted)
    @on(OptionList.OptionSelected)
    def apply_selection(self):
        name = self.selected()
        if name:
            self.dismiss((name, self.efforts.get(name, "default")))

    def action_close(self):
        self.dismiss(None)
