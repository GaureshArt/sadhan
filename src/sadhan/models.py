import asyncio
import json
import os
from urllib.error import URLError
from urllib.request import urlopen

import litellm

from .compaction import Compactor
from .event import ModelChanged, ModelsListed
from .provider import vision_supported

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


def model_provider(name):
    prefix, slash, _ = name.partition("/")
    if slash and prefix in litellm.provider_list:
        return prefix
    return litellm.get_llm_provider(model=name)[1]


def discover_models(active, api_base):
    catalog = {}
    for name, info in litellm.model_cost.items():
        if info.get("mode") != "chat" or info.get("supports_function_calling") is False:
            continue
        provider = info.get("litellm_provider", "")
        prefix, slash, tail = name.partition("/")
        if not slash:
            if provider.startswith("vertex_ai-"):
                provider = "vertex_ai"
            if provider == "bedrock_converse":
                name = f"bedrock/converse/{name}"
            elif provider in litellm.provider_list:
                # Keep the native short names LiteLLM accepts for these providers.
                if provider not in {"openai", "anthropic"}:
                    name = f"{provider}/{name}"
            else:
                continue
        elif prefix not in litellm.provider_list:
            if prefix.replace("-", "_") == provider and provider in litellm.provider_list:
                name = f"{provider}/{tail}"
            else:
                continue
        catalog[name] = efforts(info, router_reasoning=provider == "openrouter" and info.get("supports_reasoning"))
    source = "LiteLLM catalog"
    try:
        provider = active.partition("/")[0]
        if provider in ("ollama", "ollama_chat"):
            base = api_base or os.getenv("OLLAMA_API_BASE") or "http://localhost:11434"
            with urlopen(base.rstrip("/") + "/api/tags", timeout=4) as response:
                rows = json.load(response)["models"]
            catalog.update({f"{provider}/{row['name']}": [DEFAULT] for row in rows})
            source = "LiteLLM catalog and installed Ollama models"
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
    route = model_provider(name)
    base = provider.initial_base
    if base and route != model_provider(provider.initial_model):
        base = None
    key = None
    if provider.choose_key:
        selection = await provider.choose_key(name, route, base)
        if selection is None:
            return
        key = selection.key
    config = agent.config.model_copy(update={"model": name, "api_base": base})
    if route in {"ollama", "ollama_chat"}:
        await asyncio.to_thread(vision_supported, name, base)
    agent.compactor = await asyncio.to_thread(Compactor, provider, config, agent.bus)
    agent.config = config
    provider.api_key = key
    provider.api_base = base
    provider.model = name
    provider.effort = effort
    agent.bus.emit(ModelChanged(model=name, effort=effort))
