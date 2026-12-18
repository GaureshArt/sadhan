import json
import math
import re
from collections.abc import Callable
from contextlib import aclosing, contextmanager
from logging import getLogger
from typing import Any
from uuid import uuid4

import litellm
from litellm import acompletion, stream_chunk_builder, token_counter
from pydantic import BaseModel, SecretStr

from .messages import Block, Message, TextBlock, ToolResultBlock, ToolUseBlock

litellm.suppress_debug_info = True

litellm.drop_params = True
logger = getLogger(__name__)

TextCallback = Callable[[str], None]


@contextmanager
def redact_key_errors(key):
    try:
        yield
    except litellm.AuthenticationError:
        raise  # The agent reports authentication failures without their details.
    except Exception as exc:
        if key and key.get_secret_value() in str(exc):
            raise RuntimeError("The provider rejected the request. Check the model and credentials in /models.") from None
        raise


class CostLimitError(RuntimeError):
    pass


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0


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
        self.max_cost: float | None = None
        self.spent = 0.0
        self.model: str = model
        self.initial_model = model
        self.initial_base = api_base
        self.api_key: SecretStr | None = None
        self.choose_key = None
        self.catalog = None
        self.effort = "default"
        self.on_reasoning: TextCallback | None = None
        self.api_base: str | None = api_base or None

    def _assistant_to_wire(self, message: Message) -> dict:
        wire: dict = {"role": "assistant", "content": message.text}
        if message.tool_uses:
            wire["tool_calls"] = [
                {
                    "id": t.id,
                    "type": "function",
                    "function": {"name": t.name, "arguments": json.dumps(t.input)},
                }
                for t in message.tool_uses
            ]
        return wire

    def _user_to_wire(self, message: Message) -> list[dict]:
        wire = []
        for block in message.content:
            if isinstance(block, ToolResultBlock):
                wire.append({"role": "tool", "tool_call_id": block.tool_use_id, "content": block.content})
        if message.text:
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
        error = None
        if reason == "length":
            error = "The previous response was truncated."
        elif not msg.tool_calls:
            text = (msg.content or "").strip()
            if reason == "tool_calls" or re.match(r"<(?:[｜|]DSML[｜|]\s*(?:calls|invoke)|tool_call)\b", text):
                error = "The previous tool invocation was not a structured call."
            elif not text:
                error = "The previous response was empty."
        blocks: list[Block] = []
        if msg.content:
            blocks.append(TextBlock(text=msg.content))
        for call in msg.tool_calls or []:
            function = getattr(call, "function", None)
            name = getattr(function, "name", None)
            arguments = self._parse_arguments(getattr(function, "arguments", None))
            if arguments is None or not name:
                error = "A tool call lacked a name or a valid JSON argument object."
            blocks.append(
                ToolUseBlock(
                    id=call.id or uuid4().hex,
                    name=name or "",
                    input=arguments or {},
                )
            )
        return Message(role="assistant", content=blocks, response_error=error)

    def _parse_arguments(self, raw: str | None) -> dict[str, Any] | None:
        if not isinstance(raw, str) or not raw:
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.warning("Invalid tool arguments from model at character %d (length %d)", exc.pos, len(raw))
            return None
        return parsed if isinstance(parsed, dict) else None

    def reset_budget(self, max_cost: float) -> None:
        self.max_cost = max_cost
        self.spent = 0.0

    def check_budget(self) -> None:
        if self.max_cost is not None and self.spent >= self.max_cost:
            raise CostLimitError(f"Cost limit reached (${self.spent:.6f} spent, ${self.max_cost:g} limit).")

    def _charge(self, response, chunks) -> None:
        try:
            cost = getattr(getattr(response, "usage", None), "cost", None)
            if cost is None:
                for chunk in reversed(chunks):
                    cost = getattr(getattr(chunk, "usage", None), "cost", None)
                    if cost is not None:
                        break
            if cost is None:
                if self._collect_usage(response) is None:
                    raise ValueError
                cost = litellm.completion_cost(completion_response=response, model=self.model)
            cost = float(cost)
            if not math.isfinite(cost) or cost < 0:
                raise ValueError
        except Exception:
            raise CostLimitError("Cannot determine request cost. Stopping because --max-cost is set.") from None
        self.spent += cost

    def _collect_usage(self, response: Any) -> Usage | None:
        raw = getattr(response, "usage", None)
        if raw is None:
            return None
        prompt = getattr(raw, "prompt_tokens", None)
        completion = getattr(raw, "completion_tokens", None)
        if prompt is None and completion is None:
            return None
        return Usage(prompt_tokens=prompt or 0, completion_tokens=completion or 0)

    async def chat(
        self, messages: list[Message], tools: list[dict], system_prompt: str | None, on_text_delta: TextCallback | None = None
    ) -> ChatResult:
        self.check_budget()
        wire = self._to_wire(messages=messages, system_prompt=system_prompt)
        kwargs: dict[str, Any] = {"model": self.model, "messages": wire, "stream": True, "max_retries": 0}
        if self.max_cost is not None:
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
        if self.max_cost is not None:
            self._charge(response, chunks)
        return ChatResult(message=self._from_response(response), usage=self._collect_usage(response))

    def estimate_tokens(self, messages: list[Message], tools: list[dict], system_prompt: str | None) -> int:
        wire = self._to_wire(messages, system_prompt)
        try:
            count = token_counter(model=self.model, messages=wire) or 0
        except Exception:
            count = 0
        if wire and count <= 0:
            payload = json.dumps(wire, ensure_ascii=False, separators=(",", ":"))
            count = (len(payload) + 3) // 4
        count += len(json.dumps(tools or [])) // 4
        return count
