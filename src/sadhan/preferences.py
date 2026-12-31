from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import BaseModel, Field

from .config import Config, ModelSettings, RunLimits


class Preferences(BaseModel, extra="forbid"):
    key_refs: dict[str, str] = Field(default_factory=dict)
    last_model: str | None = None
    last_effort: str = "default"
    limits: RunLimits = Field(default_factory=RunLimits)
    models: dict[str, ModelSettings] = Field(default_factory=dict)

    @staticmethod
    def path() -> Path:
        return Path.home() / ".sadhan" / "config.json"

    @classmethod
    def load(cls):
        try:
            return cls.model_validate_json(cls.path().read_bytes(), strict=True)
        except FileNotFoundError:
            return cls()

    def for_model(self, model, output_override=None):
        settings = self.models.get(model, ModelSettings()).model_dump()
        if output_override is not None:
            settings["max_output_tokens"] = output_override
        return settings

    @classmethod
    def save(cls, config: Config):
        prefs = cls.load()
        prefs.limits = RunLimits.model_validate(config, from_attributes=True)
        if config.model:
            prefs.models[config.model] = ModelSettings.model_validate(config, from_attributes=True)
        prefs._write()
        return prefs

    @classmethod
    def save_selection(cls, model: str, effort: str):
        prefs = cls.load()
        prefs.last_model = model
        prefs.last_effort = effort
        prefs._write()
        return prefs

    @classmethod
    def save_key_reference(cls, scope: str, reference: str | None):
        prefs = cls.load()
        if prefs.key_refs.get(scope) == reference:
            return
        if reference is None:
            del prefs.key_refs[scope]
        else:
            prefs.key_refs[scope] = reference
        prefs._write()

    def _write(self):
        path = self.path()
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temp:
            temp.write(self.model_dump_json(indent=2).encode())
            temp.close()
            Path(temp.name).replace(path)
