from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import BaseModel, Field

from .config import Config, ModelSettings, RunLimits


class Preferences(BaseModel, extra="forbid"):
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
        path = cls.path()
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temp:
            temp.write(prefs.model_dump_json(indent=2).encode())
            temp.close()
            Path(temp.name).replace(path)
        return prefs
