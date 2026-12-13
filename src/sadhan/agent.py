import asyncio

from litellm.exceptions import APIConnectionError, AuthenticationError, ContextWindowExceededError, Timeout

from .event import ErrorOccurred, EventBus, MessageCommitted, RunFinished, StepStarted, TextDelta, TokenUsageReported, ToolFinished, ToolStarted
from .messages import Message, TextBlock, ToolResultBlock
from .progress import RunProgress
from .state import State


def provider_failure(exc):
    status = getattr(exc, "status_code", None)
    if isinstance(exc, AuthenticationError) or status == 401:
        return "Provider authentication failed. Use /models to change credentials.", False
    if isinstance(exc, ContextWindowExceededError) or status == 413:
        return "Request exceeds the model limit. Shorten the prompt or choose a larger context window with /models.", False
    if getattr(exc, "rate_limit_type", None) == "budget" or getattr(exc, "code", None) == "insufficient_quota":
        return "Provider quota exhausted. Check the account budget or choose another provider with /models.", False
    if status in (403, 404):
        return "Model or endpoint unavailable for these credentials. Check /models and the API base.", False
    server_error = isinstance(status, int) and 500 <= status < 600
    if isinstance(exc, (APIConnectionError, Timeout, ConnectionError, TimeoutError)) or status in (408, 429) or server_error:
        return f"Temporary provider failure ({status or type(exc).__name__}).", True
    if isinstance(status, int) and 400 <= status < 500:
        return f"Provider rejected the request (HTTP {status}). Check the selected model and request settings.", False
    return str(exc) or type(exc).__name__, False


class Agent:
    def __init__(self, *, provider, config, tools, hooks, bus=None, history: list[Message] | None = None, compactor=None):
        self.config = config
        self.bus = bus if bus is not None else EventBus()
        self.provider = provider
        self.state = State()
        if history:
            for message in history:
                self.state.add(message)
        self.tools = tools
        self.hooks = hooks
        self._is_step_tool_failed = False
        self.compactor = compactor

    def _commit(self, message: Message, original_prompt: str | None = None):
        self.state.add(message)
        self.bus.emit(MessageCommitted(message=message, original_prompt=original_prompt))

    async def _step(self):
        if self.compactor:
            fresh = await self.compactor.maybe_compact(self.state.messages, self.tools.schemas())
            if fresh is not None:
                self.state.messages = fresh
        messages = self.state.messages
        if reminder := self._correction or self._progress.reminder():
            messages = [*messages, Message.user(reminder)]
        partial_text = []

        def on_delta(delta):
            partial_text.append(delta)
            self.bus.emit(TextDelta(delta=delta))

        try:
            chat_result = await self.provider.chat(
                messages=messages,
                tools=self.tools.schemas(),
                system_prompt=self.config.system_prompt,
                on_text_delta=on_delta,
            )
        except asyncio.CancelledError:
            if partial_text:
                self._commit(Message(role="assistant", content=[TextBlock(text="".join(partial_text))]))
            raise
        if chat_result.usage:
            self.state.record_usage(prompt_tokens=chat_result.usage.prompt_tokens, completion_tokens=chat_result.usage.completion_tokens)
            self.bus.emit(
                TokenUsageReported(
                    prompt_tokens=self.state.last_prompt_tokens,
                    completion_tokens=self.state.last_completion_tokens,
                    total_completion_tokens=self.state.total_completion_tokens,
                    total_prompt_tokens=self.state.total_prompt_tokens,
                )
            )
        reply = chat_result.message
        if reply.response_error:
            if self._corrected or self.state.step >= self.config.max_steps:
                raise RuntimeError(reply.response_error)
            self._corrected = True
            self._correction = (
                f"{reply.response_error} No tools ran from that response. "
                "Retry using structured tool calls with JSON objects, or give a concise final answer if finished."
            )
            self.bus.emit(ErrorOccurred(error=f"{reply.response_error} Requesting a correction."))
            return False
        self._correction = None
        self._commit(reply)

        if not reply.tool_uses:
            return True
        results = []
        for call in reply.tool_uses:
            limit = getattr(self.config, "max_tool_calls", None)
            if limit is not None and self._tool_calls >= limit:
                for pending in reply.tool_uses[len(results) :]:
                    result = ToolResultBlock(tool_use_id=pending.id, content="Skipped because the tool call limit was reached.", is_error=True)
                    results.append(result)
                    self.bus.emit(ToolFinished(call=pending, result=result))
                self._commit(Message(role="user", content=results))
                raise RuntimeError(f"Tool call limit reached ({limit}).")
            self._tool_calls += 1
            self.bus.emit(ToolStarted(call=call))

            tool = self.tools.get(call.name)
            if tool is None:
                tool_result = ToolResultBlock(tool_use_id=call.id, content=f"Unknown tool: {call.name}", is_error=True)
                self._is_step_tool_failed = True
            else:
                try:
                    args = tool.params.model_validate(call.input)
                    for hook in self.hooks:
                        reason = await hook(call)
                        if reason is not None:
                            tool_result = ToolResultBlock(tool_use_id=call.id, content=f"[BLOCKED] {reason}", is_error=True)
                            break
                    else:
                        output = await tool.run(args)
                        tool_result = ToolResultBlock(tool_use_id=call.id, content=output)
                except asyncio.CancelledError:
                    for pending in reply.tool_uses[len(results) :]:
                        detail = "Interrupted by user." if pending.id == call.id else "Skipped because the run was cancelled."
                        result = ToolResultBlock(tool_use_id=pending.id, content=detail, is_error=True)
                        results.append(result)
                        self.bus.emit(ToolFinished(call=pending, result=result))
                    self._commit(Message(role="user", content=results))
                    raise
                except Exception as exc:
                    tool_result = ToolResultBlock(tool_use_id=call.id, content=str(exc), is_error=True)
                    self._is_step_tool_failed = True
            self.bus.emit(ToolFinished(call=call, result=tool_result))
            results.append(tool_result)

        self._progress.record(reply.tool_uses, results)
        self._commit(Message(role="user", content=results))
        return False

    async def run(self, user_query: str, *, original_prompt: str | None = None):
        self._commit(Message.user(user_query), original_prompt)
        self.state.status = "running"
        self.state.step = 0
        self.state.reset_error()
        self._progress = RunProgress()
        self._corrected = False
        self._correction = None
        self._tool_calls = 0
        self._is_step_tool_failed = False
        if getattr(self.config, "max_cost", None) is not None:
            self.provider.reset_budget(self.config.max_cost)
        timeout = getattr(self.config, "timeout", None)
        try:
            async with asyncio.timeout(timeout):
                return await self._run_steps()
        except TimeoutError:
            self._stop(f"Run timed out after {timeout:g}s.")
        except asyncio.CancelledError:
            self.state.status = "cancelled"
            self.bus.emit(RunFinished(status="cancelled"))
            raise

    def _stop(self, message: str):
        self.state.status = "error"
        self.bus.emit(ErrorOccurred(error=message))
        self.bus.emit(RunFinished(status="error"))

    async def _run_steps(self):
        retry_delay = 0
        while self.state.step < self.config.max_steps:
            self.state.step += 1
            self.bus.emit(StepStarted(step=self.state.step))
            try:
                if retry_delay:
                    await asyncio.sleep(retry_delay)
                    retry_delay = 0
                done = await self._step()
                failed = self._is_step_tool_failed
                self._is_step_tool_failed = False
            except Exception as exc:
                self.state.record_error()
                message, temporary = provider_failure(exc)
                if temporary and self.state.consecutive_errors < self.config.max_consecutive_errors and self.state.step < self.config.max_steps:
                    retry_delay = min(2 ** (self.state.consecutive_errors - 1), 8)
                    self.bus.emit(ErrorOccurred(error=f"{message} Retrying in {retry_delay}s."))
                    continue
                self._stop(message)
                return None
            if failed:
                self.state.record_error()
                self.bus.emit(ErrorOccurred(error="Tool call failed."))
                if self.state.consecutive_errors >= self.config.max_consecutive_errors:
                    self.state.status = "error"
                    self.bus.emit(RunFinished(status="error"))
                    return None
                continue
            self.state.reset_error()
            if done:
                self.state.status = "done"
                final = self.state.last_assistant
                self.bus.emit(RunFinished(status="done", message=final))
                return final
        self._stop(f"Step limit reached ({self.config.max_steps}).")
