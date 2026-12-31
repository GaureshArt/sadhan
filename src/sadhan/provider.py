import json
import math
import os
import re
from collections.abc import Callable
from contextlib import aclosing, contextmanager
from functools import lru_cache
from logging import getLogger
from time import monotonic
from typing import Any
from urllib.request import Request, urlopen
from uuid import uuid4

import litellm
from litellm import acompletion, stream_chunk_builder, token_counter
from pydantic import BaseModel, SecretStr, ValidationError

from .event import CostReported
from .images import MAX_IMAGES, ImageBlock
from .messages import INVALID_TOOL_ARGUMENTS, TRUNCATED_RESPONSE, Block, Message, TextBlock, ToolResultBlock, ToolUseBlock
from .modalities import ModelIO
from .preferences import Preferences

litellm.suppress_debug_info = True

litellm.drop_params = True
logger = getLogger(__name__)

TextCallback = Callable[[str], None]


@lru_cache(maxsize=128)
def vision_supported(model: str, api_base: str | None = None) -> bool:
    try:
        route, _, name = model.partition("/")
        if route in {"ollama", "ollama_chat"}:
            base = api_base or os.getenv("OLLAMA_API_BASE") or "http://localhost:11434"
            if not base.startswith(("http://", "https://")):
                return False
            request = Request(base.rstrip("/") + "/api/show", json.dumps({"model": name}).encode(), {"Content-Type": "application/json"})
            with urlopen(request, timeout=3) as response:
                capabilities = json.loads(response.read(2_000_000)).get("capabilities")
            return isinstance(capabilities, list) and "vision" in capabilities
        return litellm.supports_vision(model=model) is True
    except Exception:
        return False


def response_blocks(msg) -> list[Block]:
    blocks: list[Block] = []
    content = getattr(msg, "content", None)
    if isinstance(content, str) and content:
        blocks.append(TextBlock(text=content))
    images = list(getattr(msg, "images", None) or [])
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                blocks.append(TextBlock(text=part["text"]))
            elif isinstance(part, dict) and part.get("type") in ("image", "image_url", "output_image"):
                images.append(part)
    for i, item in enumerate(images[:MAX_IMAGES], 1):
        if hasattr(item, "model_dump"):
            item = item.model_dump()
        url = item.get("image_url", item) if isinstance(item, dict) else item
        if isinstance(url, dict):
            url = url.get("url")
        try:
            blocks.append(ImageBlock(name=f"Generated image {i}", url=url))
        except ValidationError:
            blocks.append(TextBlock(text="[Unsupported image output omitted]"))
    return blocks


@contextmanager
def redact_key_errors(key):
    try:
        yield
    except litellm.AuthenticationError:
        raise  # The agent reports authentication failures without their details.
    except Exception as exc:
        if "data:image/" in str(exc):
            raise RuntimeError("The provider could not process the image. Check the model and image size.") from None
        if key and key.get_secret_value() in str(exc):
            raise RuntimeError("The provider rejected the request. Check the model and credentials in /models.") from None
        raise


class CostLimitError(RuntimeError):
    pass


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int | None = None
    cached_tokens: int | None = None


class ChatResult(BaseModel):
    usage: Usage | None = None
    message: Message


class Provider:
    async def chat(
        self, messages: list[Message], tools: list[dict], system_prompt: str | None, on_text_delta: TextCallback | None = None
    ) -> ChatResult:
        raise NotImplementedError


class LiteLLMProvider(Provider):
    def __init__(self, model: str, api_base: str | None = None) -> None:
        self.reset_budget(None)
        self.preferences = Preferences()
        self.temperature: float | None = None
        self.max_output_tokens: int | None = None
        self.token_defaults: tuple[int | None, int | None] | None = None
        self.model: str = model
        self.initial_model = model
        self.initial_base = api_base
        self.api_key: SecretStr | None = None
        self.credential_error: str | None = None
        self.choose_key = None
        self.catalog = None
        self.modalities: dict[str, ModelIO] = {}
        self.effort = "default"
        self.on_charge: Callable[[float | None, bool, Usage | None, float], None] | None = None
        self.on_reasoning: TextCallback | None = None
        self._continuation: tuple[Message, str, str | None, dict] | None = None
        self.api_base: str | None = api_base or None

    @property
    def supports_vision(self) -> bool:
        info = self.modalities.get(self.model)
        if info and info.inputs and "unknown" not in info.inputs:
            return "image" in info.inputs
        return vision_supported(self.model, self.api_base)

    def _assistant_to_wire(self, message: Message) -> dict:
        wire: dict = {"role": "assistant", "content": message.text or ("[Generated image]" if message.images else "")}
        if message.tool_uses:
            wire["tool_calls"] = [
                {
                    "id": t.id,
                    "type": "function",
                    "function": {"name": t.name, "arguments": json.dumps(t.input)},
                }
                for t in message.tool_uses
            ]
            if self._continuation:
                previous, model, base, fields = self._continuation
                if message is previous and model == self.model and base == self.api_base:
                    wire.update(fields)
        return wire

    def _user_to_wire(self, message: Message) -> list[dict]:
        wire = []
        for block in message.content:
            if isinstance(block, ToolResultBlock):
                wire.append({"role": "tool", "tool_call_id": block.tool_use_id, "content": block.content})
        images = [b for b in message.images if b.url.startswith("data:")]
        if images and self.supports_vision:
            parts = [{"type": "text", "text": message.text}] if message.text else []
            parts.extend({"type": "image_url", "image_url": {"url": b.url}} for b in images)
            wire.append({"role": "user", "content": parts})
        elif message.text:
            wire.append({"role": "user", "content": message.text})

        return wire

    def _to_wire(self, messages: list[Message], system_prompt: str | None) -> list[dict]:
        wire: list[dict] = []
        if system_prompt:
            wire.append({"role": "system", "content": system_prompt})
        for message in messages:
            if message.role == "assistant":
                wire.append(self._assistant_to_wire(message))
            else:
                wire.extend(self._user_to_wire(message))
        return wire

    def _from_response(self, response: Any) -> Message:
        choice = response.choices[0]
        msg = choice.message
        reason = getattr(choice, "finish_reason", None)
        if reason == "length":
            # A cut-off tool call may also contain invalid JSON. Preserve the cause.
            return Message(role="assistant", content=[], response_error=TRUNCATED_RESPONSE)
        blocks = response_blocks(msg)
        calls = getattr(msg, "tool_calls", None) or []
        error = None
        if not calls:
            text = "".join(b.text for b in blocks if isinstance(b, TextBlock)).strip()
            if reason == "tool_calls" or re.match(r"<(?:[｜|]DSML[｜|]\s*(?:calls|invoke)|tool_call)\b", text):
                error = "The previous tool invocation was not a structured call."
            elif not text and not any(isinstance(b, ImageBlock) for b in blocks):
                error = "The previous response was empty."
        for call in calls:
            function = getattr(call, "function", None)
            name = getattr(function, "name", None)
            arguments = self._parse_arguments(getattr(function, "arguments", None))
            if not name:
                error = "A tool call was missing its tool name."
            elif arguments is None:
                error = INVALID_TOOL_ARGUMENTS
            blocks.append(
                ToolUseBlock(
                    id=call.id or uuid4().hex,
                    name=name or "",
                    input=arguments or {},
                )
            )
        reply = Message(role="assistant", content=blocks, response_error=error)
        if calls and not error:
            # Keep the last tool turn in memory only, separate from persisted messages.
            self.clear_continuation()
            details = getattr(msg, "reasoning_details", None)
            reasoning = getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None)
            if self.model.startswith("openrouter/") and isinstance(details, list) and details:
                self._continuation = (reply, self.model, self.api_base, {"reasoning_details": details})
            elif self.model.startswith(("openrouter/deepseek/", "deepseek/")) and isinstance(reasoning, str) and reasoning:
                key = "reasoning" if self.model.startswith("openrouter/") else "reasoning_content"
                self._continuation = (reply, self.model, self.api_base, {key: reasoning})
        return reply

    def clear_continuation(self) -> None:
        self._continuation = None

    def _parse_arguments(self, raw: str | None) -> dict[str, Any] | None:
        if not isinstance(raw, str) or not raw:
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.warning("Invalid tool arguments from model at character %d (length %d)", exc.pos, len(raw))
            return None
        return parsed if isinstance(parsed, dict) else None

    def reset_budget(self, max_cost: float | None) -> None:
        self.max_cost = max_cost
        self.spent = 0.0
        self._estimated = False
        self._incomplete = False

    @property
    def cost_status(self) -> CostReported:
        return CostReported(spent=self.spent, limit=self.max_cost, estimated=self._estimated, incomplete=self._incomplete)

    def check_budget(self) -> None:
        if self.max_cost is not None and (self.spent >= self.max_cost or math.isclose(self.spent, self.max_cost, rel_tol=1e-12)):
            raise CostLimitError(f"Cost limit reached (${self.spent:.6f} spent, ${self.max_cost:g} limit).")

    def _charge(self, response, chunks, seconds=0.0) -> Usage | None:
        usage = self._collect_usage(response)
        try:
            cost = getattr(getattr(response, "usage", None), "cost", None)
            if cost is None:
                for chunk in reversed(chunks):
                    cost = getattr(getattr(chunk, "usage", None), "cost", None)
                    if cost is not None:
                        break
            estimated = cost is None
            if estimated:
                if usage is None:
                    raise ValueError
                cost = litellm.completion_cost(completion_response=response, model=self.model)
            cost = float(cost)
            if not math.isfinite(cost) or cost < 0:
                raise ValueError
        except Exception:
            self._incomplete = True
            if self.on_charge:
                self.on_charge(None, False, usage, seconds)
            if self.max_cost is not None:
                raise CostLimitError("Cannot determine request cost. Stopping because a spending limit is set.") from None
            return usage
        self._estimated |= estimated
        self.spent += cost
        if self.on_charge:
            self.on_charge(cost, estimated, usage, seconds)
        return usage

    def _collect_usage(self, response: Any) -> Usage | None:
        raw = getattr(response, "usage", None)
        if raw is None:
            return None
        prompt = getattr(raw, "prompt_tokens", None)
        completion = getattr(raw, "completion_tokens", None)
        if prompt is None and completion is None:
            return None
        details = getattr(raw, "completion_tokens_details", None)
        reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else getattr(details, "reasoning_tokens", None)
        inputs = getattr(raw, "prompt_tokens_details", None)
        cached = inputs.get("cached_tokens") if isinstance(inputs, dict) else getattr(inputs, "cached_tokens", None)
        return Usage(prompt_tokens=prompt or 0, completion_tokens=completion or 0, reasoning_tokens=reasoning, cached_tokens=cached)

    async def chat(
        self, messages: list[Message], tools: list[dict], system_prompt: str | None, on_text_delta: TextCallback | None = None
    ) -> ChatResult:
        if self.credential_error:
            raise RuntimeError(self.credential_error)
        self.check_budget()
        wire = self._to_wire(messages=messages, system_prompt=system_prompt)
        kwargs: dict[str, Any] = {"model": self.model, "messages": wire, "stream": True, "max_retries": 0}
        if self.max_output_tokens is not None:
            kwargs["max_tokens"] = self.max_output_tokens
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        kwargs["stream_options"] = {"include_usage": True}
        chunks = []
        if self.api_key:
            kwargs["api_key"] = self.api_key.get_secret_value()
        if self.api_base:
            kwargs["api_base"] = self.api_base
        if tools:
            kwargs["tools"] = tools
        if self.effort != "default":
            if self.model.startswith("openrouter/"):
                kwargs["extra_body"] = {"reasoning": {"effort": self.effort}}
            else:
                kwargs["reasoning_effort"] = self.effort
        started = monotonic()
        with redact_key_errors(self.api_key):
            async with aclosing(await acompletion(**kwargs)) as stream:
                async for chunk in stream:
                    chunks.append(chunk)
                    if on_text_delta and chunk.choices:
                        part = chunk.choices[0].delta
                        reasoning = getattr(part, "reasoning_content", None)
                        if self.on_reasoning and isinstance(reasoning, str) and reasoning:
                            self.on_reasoning(reasoning)
                        delta = part.content
                        if delta:
                            on_text_delta(delta)
            response = stream_chunk_builder(chunks, messages=wire)

        if response is None:
            raise RuntimeError("Model returned an empty stream")
        usage = self._charge(response, chunks, monotonic() - started)
        return ChatResult(message=self._from_response(response), usage=usage)

    def estimate_tokens(self, messages: list[Message], tools: list[dict], system_prompt: str | None) -> int:
        wire = self._to_wire(messages, system_prompt)
        try:
            count = token_counter(model=self.model, messages=wire) or 0
        except Exception:
            count = 0
        if wire and count <= 0:
            for item in wire:
                if isinstance(item["content"], list):
                    count += sum(1024 for part in item["content"] if part["type"] == "image_url")
                    item["content"] = [part for part in item["content"] if part["type"] == "text"]
            payload = json.dumps(wire, ensure_ascii=False, separators=(",", ":"))
            count += (len(payload) + 3) // 4
        count += len(json.dumps(tools or [])) // 4
        return count
