import asyncio
import json
import os
from http.client import HTTPException
from urllib.error import URLError
from urllib.request import urlopen

import litellm

from .compaction import OPENROUTER_BASE, Compactor, openrouter_rows
from .credentials import ProviderKeys
from .event import ModelChanged, ModelsListed
from .modalities import UNKNOWN, ModelIO, catalog_io, router_io
from .provider import vision_supported
from .tools.web import configure_web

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


def discover_models(active, api_base, modalities=None):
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
        if modalities is not None and provider not in {"ollama", "ollama_chat"}:
            modalities[name] = catalog_io(info)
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


# Tool-capable entries from https://openrouter.ai/rankings, week ending 2026-12-21.
# Use this order only for discovery. Live IDs and capabilities take precedence.
POPULAR_ROUTES = (
    "openrouter/deepseek/deepseek-v4.1-flash-1214",
    "openrouter/deepseek/deepseek-v4.1-flash-1017",
    "openrouter/deepseek/deepseek-v4.1-flash",
    "openrouter/anthropic/claude-opus-5.5",
    "openrouter/z-ai/glm-5.3-flash",
    "openrouter/openai/gpt-6-luna",
    "openrouter/tencent/hy4-flash",
    "openrouter/moonshotai/kimi-k3.1-pro",
    "openrouter/meta/muse-ember-1.1",
)


def router_catalog(rows, modalities=None):
    routes = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        slug = row.get("id")
        params = row.get("supported_parameters")
        endpoints = row.get("endpoints", ["/api/v1/chat/completions"])
        if not isinstance(slug, str) or not slug or not slug.isprintable() or slug.endswith(":batch"):
            continue
        if not isinstance(params, list) or "tools" not in params:
            continue
        if not isinstance(endpoints, list) or "/api/v1/chat/completions" not in endpoints:
            continue
        reasoning = row.get("reasoning")
        levels = reasoning.get("supported_efforts") if isinstance(reasoning, dict) else None
        name = f"openrouter/{slug}"
        if modalities is not None:
            modalities[name] = router_io(row, modalities.get(name, UNKNOWN))
        routes[name] = efforts({"reasoning_effort_levels": levels}, router_reasoning="reasoning_effort" in params)
    return routes


def available_models(active, api_base, modalities=None):
    catalog, source = discover_models(active, api_base, modalities)
    base = api_base or os.getenv("OPENROUTER_API_BASE") or OPENROUTER_BASE
    if active.startswith(("ollama/", "ollama_chat/")) or base.rstrip("/") != OPENROUTER_BASE:
        return catalog, source
    try:
        routes = router_catalog(openrouter_rows(), modalities)
        if not routes:
            raise ValueError("No compatible OpenRouter models")
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        for name in POPULAR_ROUTES:
            catalog.setdefault(name, [DEFAULT])
        return catalog, f"{source} · OpenRouter offline shortlist"

    # Drop stale and batch-only LiteLLM routes, but never hide the current model.
    models = {name: levels for name, levels in catalog.items() if not name.startswith("openrouter/")}
    models.update(routes)
    models.setdefault(active, catalog[active])
    return dict(sorted(models.items())), f"{source} + OpenRouter ({len(routes)} tool models)"


def token_setting(value):
    if value == "auto":
        return None
    if not value.isascii() or not value.isdecimal() or int(value) <= 0:
        raise ValueError("Use a positive token count or auto.")
    return int(value)


async def models_command(agent, request):
    if request.strip().casefold() == "tinyfish":
        return await configure_web(agent)
    provider = agent.provider
    if provider.token_defaults is None:
        provider.token_defaults = (agent.config.context_window, agent.config.max_output_tokens)
    if provider.catalog is None:
        modalities = {}
        provider.catalog = await asyncio.to_thread(available_models, provider.model, provider.api_base, modalities)
        provider.modalities = modalities
        if provider.model.startswith(("ollama/", "ollama_chat/")) and provider.supports_vision:
            provider.modalities[provider.model] = ModelIO(inputs=("text", "image"), outputs=("text",))
    models, source = provider.catalog
    if not request:
        agent.bus.emit(ModelsListed(
            saved_outputs={name: pref.max_output_tokens for name, pref in provider.preferences.models.items() if pref.max_output_tokens},
            modalities=provider.modalities,
            models=models, active=provider.model, effort=provider.effort, source=source, web_enabled=agent.config.web_enabled,
            context_window=agent.config.context_window, max_output_tokens=agent.config.max_output_tokens, defaults=provider.token_defaults,
        ))
        return
    parts = request.split()
    name = parts[0]
    effort = parts[1] if len(parts) >= 2 else DEFAULT
    if len(parts) not in (1, 2, 4) or name not in models or effort not in models[name]:
        raise ValueError("Use /models to choose a listed model and effort.")
    settings = {}
    if name != provider.model:
        settings.update(provider.preferences.for_model(name, provider.token_defaults[1]))
        settings["context_window"] = provider.token_defaults[0]
    if len(parts) == 4:
        settings.update(context_window=token_setting(parts[2]), max_output_tokens=token_setting(parts[3]))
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
    elif provider.preferences.key_refs:
        key = await asyncio.to_thread(ProviderKeys(route, base, {}).restore, provider.preferences)
    config = agent.config.model_copy(update={"model": name, "api_base": base, **settings})
    if route in {"ollama", "ollama_chat"}:
        if await asyncio.to_thread(vision_supported, name, base):
            provider.modalities[name] = ModelIO(inputs=("text", "image"), outputs=("text",))
    agent.compactor = await asyncio.to_thread(Compactor, provider, config, agent.bus)
    agent.config = config
    provider.api_key = key
    provider.credential_error = None
    provider.api_base = base
    provider.model = name
    provider.effort = effort
    provider.temperature = config.temperature
    provider.max_output_tokens = config.max_output_tokens
    agent.bus.emit(ModelChanged(model=name, effort=effort))
    return True
