from pydantic import ValidationError
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

from .config import Config
from .preferences import Preferences


class ConfigPicker(ModalScreen[tuple[Config, Preferences] | None]):
    AUTO_FOCUS = "#max_output_tokens"
    BINDINGS = [("escape", "cancel", "Cancel")]
    FIELDS = {
        "max_output_tokens": ("Max output tokens", "Provider default"),
        "temperature": ("Temperature", "Provider default · 0–2"),
        "max_steps": ("Steps per run", "100"),
        "max_tool_calls": ("Tool calls per run", "Unlimited"),
        "timeout": ("Run timeout (seconds)", "Unlimited"),
        "max_cost": ("Run budget (USD)", "Unlimited"),
        "max_session_cost": ("Session budget (USD)", "Unlimited"),
    }

    def __init__(self, config: Config, session_summary: str):
        super().__init__()
        self.config = config
        self.session_summary = session_summary

    def compose(self) -> ComposeResult:
        yield Static("Configuration", classes="heading")
        with VerticalScroll():
            for key, (label, hint) in self.FIELDS.items():
                if key == "max_output_tokens":
                    yield Static(self.config.model or "Model", markup=False, classes="section")
                if key == "max_steps":
                    yield Static("Run limits and spending", classes="section")
                value = getattr(self.config, key)
                with Horizontal():
                    yield Static(label)
                    yield Input("" if value is None else str(value), placeholder=hint, id=key, compact=True)
            yield Static(f"Session {self.session_summary} since launch", classes="hint")
            yield Static("Budgets stop the next request. A single request can exceed the limit.", classes="hint")
            yield Static("Clear a field to restore its default. Changes apply from the next prompt.", classes="hint")
            yield Button("Save and apply", variant="primary", compact=True)
        yield Static("", id="config-error", classes="failed")
        yield Static("Tab move   ·   Enter apply   ·   Esc cancel", classes="hint")

    @on(Input.Submitted)
    @on(Button.Pressed)
    def apply_settings(self):
        values = self.config.model_dump()
        for key in self.FIELDS:
            values[key] = self.query_one(f"#{key}", Input).value.strip() or Config.model_fields[key].default
        try:
            config = Config.model_validate(values)
        except ValidationError as exc:
            error = exc.errors()[0]
            key = error["loc"][0]
            self.query_one("#config-error", Static).update(f"{self.FIELDS[key][0]} · {error['msg']}")
            self.query_one(f"#{key}").focus()
            return
        try:
            preferences = Preferences.save(config)
        except (OSError, ValueError):
            self.query_one("#config-error", Static).update("Could not save ~/.sadhan/config.json. Check the file and permissions.")
            return
        self.dismiss((config, preferences))

    def action_cancel(self):
        self.dismiss(None)
