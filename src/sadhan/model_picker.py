from collections import Counter

import litellm
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static

from .event import ModelsListed
from .modalities import UNKNOWN, badges, model_line
from .models import POPULAR_ROUTES, token_setting


def provider_name(name):
    prefix, slash, _ = name.partition("/")
    return prefix if slash else litellm.model_cost.get(name, {}).get("litellm_provider", "")


def model_labels(provider, names, catalog, width):
    # Keep namespaces when two publishers or regions share the same model ID.
    counts = Counter(name.rsplit("/", 1)[-1] for name in names)
    for name in names:
        label = name.rsplit("/", 1)[-1]
        if counts[label] > 1:
            label = name.removeprefix(f"{provider}/")
        yield model_line(label, catalog.modalities.get(name, UNKNOWN), width, marker="●" if name == catalog.active else " ")


class TokenSettings(ModalScreen[tuple[str, str] | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, model, context, output):
        super().__init__()
        self.model = model
        self.context = context
        self.output = output

    def compose(self) -> ComposeResult:
        yield Static(self.model, classes="heading", markup=False)
        yield Static("Context window for compaction")
        yield Input(self.context, placeholder="Detect automatically", id="context-tokens")
        yield Static("Maximum output tokens per response")
        yield Input(self.output, placeholder="Provider default", id="output-tokens")
        yield Static("Leave blank for automatic settings. Enter to continue, Esc to cancel.", id="token-hint")

    @on(Input.Submitted, "#context-tokens")
    def next_field(self):
        self.query_one("#output-tokens").focus()

    @on(Input.Submitted, "#output-tokens")
    def apply_settings(self):
        context, output = (field.value.strip() or "auto" for field in self.query(Input))
        try:
            token_setting(context)
            token_setting(output)
        except ValueError as exc:
            self.query_one("#token-hint", Static).update(str(exc))
            return
        self.dismiss((context, output))

    def action_cancel(self):
        self.dismiss(None)


class ModelPicker(ModalScreen[tuple[str, ...] | None]):
    BINDINGS = [
        ("f2", "tokens", "Token settings"),
        Binding("ctrl+t", "tinyfish", "TinyFish web key", priority=True),
        Binding("tab", "cycle_effort", priority=True),
        Binding("down", "move('models', 1)", priority=True),
        Binding("up", "move('models', -1)", priority=True),
        Binding("shift+down", "move('providers', 1)", priority=True),
        Binding("shift+up", "move('providers', -1)", priority=True),
        ("escape", "close", "Close"),
    ]

    def __init__(self, catalog: ModelsListed):
        super().__init__()
        self.catalog = catalog
        self.efforts = {}
        if catalog.effort in catalog.models.get(catalog.active, ()):
            self.efforts[catalog.active] = catalog.effort
        self.settings = {}
        self.defaults = tuple(str(value or "auto") for value in catalog.defaults)
        if catalog.defaults[1] is None:
            self.settings.update({name: (self.defaults[0], str(output)) for name, output in catalog.saved_outputs.items()})
        if catalog.active in self.settings or catalog.context_window or catalog.max_output_tokens or any(catalog.defaults):
            self.settings[catalog.active] = (str(catalog.context_window or "auto"), str(catalog.max_output_tokens or "auto"))
        self.groups: dict[str, list[str]] = {}
        self.names: list[str] = []
        self.providers = OptionList(id="providers", markup=False)
        self.models = OptionList(id="models", markup=False)
        self.heading = Static("", classes="column-title", id="model-heading", markup=False)
        self.row_width = 0

    def compose(self) -> ComposeResult:
        yield Input(placeholder="Search models and tools · try vision or out:image", id="model-search")
        with Horizontal():
            with Vertical(id="provider-column"):
                yield Static("Provider", classes="column-title")
                yield self.providers
            with Vertical():
                yield self.heading
                yield self.models
        yield Static("", id="effort", markup=False)
        web = "   Ctrl+T TinyFish" if self.catalog.web_enabled else ""
        yield Static(f"↑↓ model  ⇧↑↓ provider  Tab effort  F2 tokens{web}  Enter select  Esc close", classes="hint")
        yield Static(self.catalog.source, classes="hint", markup=False)

    def on_mount(self):
        self.filter_models("")
        self.query_one(Input).focus()

    def filter_models(self, query):
        terms = query.casefold().split()
        self.groups = {}
        exact = set()
        inputs = {term[3:] for term in terms if term.startswith("in:")}
        outputs = {term[4:] for term in terms if term.startswith("out:")}
        if "vision" in terms:
            inputs.add("image")
        words = [term for term in terms if term != "vision" and not term.startswith(("in:", "out:"))]
        for name in self.catalog.models:
            io = self.catalog.modalities.get(name, UNKNOWN)
            if not inputs.issubset(io.inputs) or not outputs.issubset(io.outputs):
                continue
            provider = provider_name(name)
            text = (name if "/" in name else f"{provider}/{name}").casefold()
            if all(term in text for term in words):
                self.groups.setdefault(provider, []).append(name)
                if text in terms or name.casefold() in terms or text.removeprefix("openrouter/") in terms:
                    exact.add(provider)

        if self.catalog.web_enabled and all(term in "tinyfish web search fetch api key" for term in terms):
            self.groups["TinyFish"] = []
            if "tinyfish" in terms:
                exact.add("TinyFish")

        active = provider_name(self.catalog.active)
        self.routes = sorted(self.groups, key=lambda p: (p not in terms, p not in exact, p != active, p))
        with self.providers.prevent(OptionList.OptionHighlighted):
            self.providers.set_options([
                "TinyFish  ·  Web" if provider == "TinyFish" else f"{provider or 'Custom'}  ·  {len(self.groups[provider])}"
                for provider in self.routes
            ])
            self.providers.highlighted = 0
        self.show_models()

    @on(Input.Changed)
    def search(self, event):
        self.filter_models(event.value)

    @on(OptionList.OptionSelected, "#providers")
    def focus_search(self):
        self.query_one(Input).focus()

    @on(OptionList.OptionHighlighted, "#providers")
    def show_models(self):
        index = self.providers.highlighted
        provider = self.routes[index] if index is not None else ""
        terms = self.query_one(Input).value.casefold().split()

        def rank(name):
            short = name.rsplit("/", 1)[-1].casefold()
            route = name.removeprefix("openrouter/").casefold()
            exact = short in terms or name.casefold() in terms or route in terms
            popular = POPULAR_ROUTES.index(name) if name in POPULAR_ROUTES else len(POPULAR_ROUTES)
            return (not exact, name != self.catalog.active, popular, short)

        self.names = sorted(self.groups.get(provider, []), key=rank)
        self.render_models(provider)

    @property
    def available_width(self):
        # Reserve a scrollbar cell so filtering doesn't move the columns.
        return max(1, min(76, self.models.size.width - 1))

    def render_models(self, provider, highlighted=0):
        self.row_width = self.available_width
        if provider == "TinyFish":
            self.heading.update("  Web tools")
            self.models.set_options(["TinyFish API key · Web search and fetch"])
        else:
            self.heading.update(model_line("Model", UNKNOWN, self.row_width, header=True))
            self.models.set_options(model_labels(provider, self.names, self.catalog, self.row_width))
        self.models.highlighted = highlighted
        self.show_effort()

    def on_resize(self):
        self.call_after_refresh(self.resize_models)

    def resize_models(self):
        if self.row_width != self.available_width:
            index = self.providers.highlighted
            provider = self.routes[index] if index is not None else ""
            self.render_models(provider, self.models.highlighted)

    def web_selected(self):
        index = self.providers.highlighted
        return index is not None and self.routes[index] == "TinyFish"

    def selected(self):
        index = self.models.highlighted
        return self.names[index] if index is not None and self.names else None

    @on(OptionList.OptionHighlighted, "#models")
    def show_effort(self):
        name = self.selected()
        value = "Enter to configure TinyFish without switching models" if self.web_selected() else "No matching models"
        if name:
            current = self.efforts.get(name, "default")
            levels = "   ".join(f"[{level}]" if level == current else level for level in self.catalog.models[name])
            io = self.catalog.modalities.get(name, UNKNOWN)
            value = Text(name + "\n", style="bold #e7ecec")
            value.append(badges(io, labels=True))
            value.append(f"\nEffort   {levels}", style="#acb9bd")
            if name in self.settings or any(self.catalog.defaults):
                context, output = self.settings.get(name, self.defaults)
                value.append(f"\nContext   {context}    Output tokens   {output}", style="#acb9bd")
        self.query_one("#effort", Static).update(value)

    def action_move(self, column, offset):
        options = self.query_one(f"#{column}", OptionList)
        if options.highlighted is not None:
            options.highlighted += offset

    def action_cycle_effort(self):
        name = self.selected()
        if name:
            levels = self.catalog.models[name]
            self.efforts[name] = levels[(levels.index(self.efforts.get(name, "default")) + 1) % len(levels)]
            self.show_effort()

    def action_tinyfish(self):
        if self.catalog.web_enabled:
            self.dismiss(("tinyfish",))

    def action_tokens(self):
        name = self.selected()
        if not name:
            return
        context, output = self.settings.get(name, self.defaults)

        def update(settings):
            if settings:
                self.settings[name] = settings
                self.show_effort()

        self.app.push_screen(TokenSettings(name, context.removeprefix("auto"), output.removeprefix("auto")), update)

    @on(Input.Submitted)
    @on(OptionList.OptionSelected, "#models")
    def apply_selection(self):
        if self.web_selected():
            return self.action_tinyfish()
        name = self.selected()
        if name:
            self.dismiss((name, self.efforts.get(name, "default"), *self.settings.get(name, ())))

    def action_close(self):
        self.dismiss(None)
