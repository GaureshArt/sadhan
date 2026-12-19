import asyncio

from textual import on
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, OptionList, Static

from .credentials import Credential, ProviderKeys


class SecretInput(Input):
    """Keep the key out of Textual change, submit, and blur messages."""

    def post_message(self, message):
        if isinstance(message, (Input.Changed, Input.Submitted, Input.Blurred)):
            message.value = ""
        return super().post_message(message)

    def action_copy(self):
        pass

    def action_cut(self):
        self.delete_selection()


class KeyringCheckbox(Checkbox):
    BINDINGS = [("enter", "screen.apply_key", "Apply")]
    BUTTON_INNER = " "

    def watch_value(self):
        self.BUTTON_INNER = "✓" if self.value else " "
        super().watch_value()


class KeyPicker(ModalScreen[Credential | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, model, provider, base, session):
        super().__init__()
        self.model = model
        self.provider = provider
        self.keys = ProviderKeys(provider, base, session)
        self.choices = []

    def compose(self) -> ComposeResult:
        yield Static(self.model, markup=False, classes="heading")
        yield Static(f"Credentials for {self.provider} · {self.keys.destination}", markup=False)
        yield OptionList(id="key-options", markup=False)
        with VerticalScroll(id="key-form"):
            yield Input(placeholder="Key name, e.g. Work", id="key-name", max_length=48, compact=True)
            yield SecretInput(placeholder="Paste API key", password=True, id="api-key", compact=True)
            yield KeyringCheckbox("Save in desktop keyring", id="persist", compact=True)
            yield Button("Use for this session", id="apply-key", variant="primary", compact=True)
            yield Static("Tab move   ·   Space toggle   ·   Enter apply   ·   Esc cancel", classes="hint")
            yield Static("Reusing a name replaces that key in the selected store.", classes="hint")
        yield Static("", markup=False, id="key-status")

    async def on_mount(self):
        self.query_one("#key-form").display = False
        self.choices, warning = await asyncio.to_thread(self.keys.choices)
        if warning:
            self.query_one("#key-status", Static).update(warning)
            checkbox = self.query_one(Checkbox)
            checkbox.disabled = True
            checkbox.label = "Desktop keyring unavailable"
        options = self.query_one(OptionList)
        options.set_options([name if kind in ("default", "new") else f"{kind} · {name}" for kind, name in self.choices])
        options.highlighted = 0
        options.focus()

    @on(OptionList.OptionSelected)
    async def choose(self, event):
        kind, name = self.choices[event.option_index]
        if kind == "new":
            self.query_one(OptionList).display = False
            self.query_one("#key-form").display = True
            self.query_one("#key-name").focus()
            return
        try:
            credential = await asyncio.to_thread(self.keys.select, kind, name)
        except ValueError as exc:
            self.query_one("#key-status", Static).update(str(exc))
            return
        self.dismiss(credential)

    @on(Input.Submitted, "#key-name")
    def enter_key(self):
        self.query_one("#api-key").focus()

    @on(Checkbox.Changed)
    def update_storage(self, event):
        self.query_one("#apply-key", Button).label = "Save and use key" if event.value else "Use for this session"

    @on(Button.Pressed, "#apply-key")
    @on(Input.Submitted, "#api-key")
    async def action_apply_key(self):
        name = self.query_one("#key-name", Input).value.strip()
        value = self.query_one("#api-key", Input).value.strip()
        try:
            credential = await asyncio.to_thread(self.keys.add, name, value, self.query_one(Checkbox).value)
        except ValueError as exc:
            self.query_one("#key-status", Static).update(str(exc))
            return
        self.query_one("#api-key", Input).value = ""
        self.dismiss(credential)

    def action_cancel(self):
        self.query_one("#api-key", Input).value = ""
        self.dismiss(None)
