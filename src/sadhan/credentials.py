import os
import re
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urlsplit

import secretstorage
from pydantic import SecretStr

LABEL = re.compile(r"[\w][\w .-]{0,47}")
ALIASES = {
    "openrouter": ("OR_API_KEY",),
    "together_ai": ("TOGETHER_API_KEY", "TOGETHER_AI_TOKEN"),
    "perplexity": ("PERPLEXITYAI_API_KEY",),
    "gemini": ("GOOGLE_API_KEY",),
    "cohere_chat": ("COHERE_API_KEY",),
    "github": ("GITHUB_TOKEN",),
    "huggingface": ("HF_TOKEN",),
}


def environment_keys(provider):
    prefix = provider.upper()
    names = (f"{prefix}_API_KEY", f"{prefix.replace('_', '')}_API_KEY", *ALIASES.get(provider, ()))
    return [name for name in dict.fromkeys(names) if os.environ.get(name)]


@dataclass(frozen=True)
class Credential:
    key: SecretStr | None = None


@contextmanager
def collection(*, create=False):
    try:
        with closing(secretstorage.dbus_init()) as connection:
            if create:
                vault = secretstorage.get_default_collection(connection)
            else:
                try:
                    vault = secretstorage.get_collection_by_alias(connection, "default")
                except secretstorage.ItemNotFoundException:
                    vault = None
            yield vault
    except Exception:
        raise ValueError("Desktop keyring unavailable. Unlock it or use a session-only key.") from None


class ProviderKeys:
    def __init__(self, provider, base, session):
        self.provider = provider
        endpoint = base or os.getenv(f"{provider.upper()}_API_BASE") or os.getenv(f"{provider.upper()}_BASE_URL")
        if provider == "tinyfish":
            # The SDK routes search and fetch independently of model endpoints.
            endpoint = None
        self.destination = urlsplit(endpoint).hostname if endpoint else "provider default"
        self.attrs = {"application": "sadhan", "provider": provider, "endpoint": sha256((endpoint or "").encode()).hexdigest()}
        self.session = session.setdefault((provider, endpoint), {})

    def choices(self):
        warning = ""
        try:
            saved = self.saved_names()
        except ValueError as exc:
            warning = str(exc)
            saved = []
        choices = [("Environment", name) for name in environment_keys(self.provider)]
        choices.extend(("Saved", name) for name in saved)
        choices.extend(("Session", name) for name in self.session)
        if self.provider != "tinyfish":
            choices.append(("default", "Use provider default credentials"))
        choices.append(("new", "Paste a new API key"))
        if self.provider == "tinyfish":
            choices.append(("default", "Disable web tools for this session"))
        return choices, warning

    def select(self, kind, name):
        if kind == "Saved":
            return Credential(self.load(name))
        if kind == "Session":
            return Credential(self.session[name])
        if kind == "Environment":
            value = os.environ.get(name)
            if not value:
                raise ValueError("That environment key is no longer set.")
            return Credential(SecretStr(value))
        return Credential()

    def add(self, name, value, persist):
        if not LABEL.fullmatch(name):
            raise ValueError("Use a key name of 1–48 letters, numbers, spaces, dots, underscores or hyphens.")
        if not value or not value.isprintable() or value.startswith("os.environ/"):
            raise ValueError("Paste the API key value.")
        key = SecretStr(value)
        if persist:
            self.save(name, key)
        else:
            self.session[name] = key
        return Credential(key)

    def saved_names(self):
        with collection() as vault:
            if vault is None:
                return []
            names = (item.get_attributes().get("name", "") for item in vault.search_items(self.attrs))
            return sorted({name for name in names if LABEL.fullmatch(name)})

    def load(self, name):
        with collection() as vault:
            item = next(vault.search_items({**self.attrs, "name": name}))
            if item.is_locked():
                item.unlock()
            return SecretStr(item.get_secret().decode())

    def save(self, name, key):
        with collection(create=True) as vault:
            if vault.is_locked():
                vault.unlock()
            label = f"Sadhan · {self.attrs['provider']} · {name}"
            vault.create_item(label, {**self.attrs, "name": name}, key.get_secret_value().encode(), replace=True)
