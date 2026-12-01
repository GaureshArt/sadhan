import asyncio
import json
import os
from urllib.error import URLError
from urllib.request import urlopen

import litellm

from .compaction import Compactor
from .event import ModelChanged, ModelsListed

DEFAULT = "default"
LEVELS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")


def efforts(info, *, router_reasoning=False):
    explicit = info.get("reasoning_effort_levels")
    if isinstance(explicit, list):
        return [DEFAULT, *(level for level in LEVELS if level in explicit)]
    supported = {level for level in LEVELS if info.get(f"supports_{level}_reasoning_effort")}
    if router_reasoning:
        supported.update(level for level in ("low", "medium", "high") if info.get(f"supports_{level}_reasoning_effort") is not False)
    return [DEFAULT, *(level for level in LEVELS if level in supported)]


def discover_models(active, api_base):
    provider = litellm.get_llm_provider(model=active)[1]
    catalog = {}
    for name, info in litellm.model_cost.items():
        if info.get("litellm_provider") != provider or info.get("mode") != "chat" or info.get("supports_function_calling") is False:
            continue
        catalog[name] = efforts(info, router_reasoning=provider == "openrouter" and info.get("supports_reasoning"))
    source = "LiteLLM catalog"
    try:
        if provider == "openrouter":
            base = api_base or os.getenv("OPENROUTER_API_BASE") or "https://openrouter.ai/api/v1"
            with urlopen(base.rstrip("/") + "/models", timeout=4) as response:
                rows = json.load(response)["data"]
            live = {}
            for row in rows:
                params = row.get("supported_parameters") or []
                if "tools" in params:
                    name = "openrouter/" + row["id"]
                    info = {**litellm.model_cost.get(name, {}), **row}
                    live[name] = efforts(info, router_reasoning="reasoning" in params)
            catalog = live
            source = "OpenRouter tool-capable models"
        elif provider in ("ollama", "ollama_chat"):
            base = api_base or os.getenv("OLLAMA_API_BASE") or "http://localhost:11434"
            with urlopen(base.rstrip("/") + "/api/tags", timeout=4) as response:
                rows = json.load(response)["models"]
            catalog = {f"{provider}/{row['name']}": [DEFAULT] for row in rows}
            source = "Installed Ollama models"
    except (OSError, URLError, ValueError, KeyError, TypeError):
        source = "LiteLLM catalog · live provider list unavailable"
    catalog.setdefault(active, [DEFAULT])
    return dict(sorted(catalog.items())), source


async def models_command(agent, request):
    provider = agent.provider
    if provider.catalog is None:
        provider.catalog = await asyncio.to_thread(discover_models, provider.model, provider.api_base)
    models, source = provider.catalog
    if not request:
        agent.bus.emit(ModelsListed(models=models, active=provider.model, effort=provider.effort, source=source))
        return
    parts = request.split()
    name = parts[0]
    effort = parts[1] if len(parts) == 2 else DEFAULT
    if len(parts) > 2 or name not in models or effort not in models[name]:
        raise ValueError("Use /models to choose a listed model and effort.")
    config = agent.config.model_copy(update={"model": name})
    agent.compactor = Compactor(provider, config, agent.bus)
    agent.config = config
    provider.model = name
    provider.effort = effort
    agent.bus.emit(ModelChanged(model=name, effort=effort))
