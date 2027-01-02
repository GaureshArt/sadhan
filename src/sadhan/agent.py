import asyncio
import re
from collections import deque
from math import isclose
from time import monotonic

import httpx
from litellm.exceptions import APIConnectionError, AuthenticationError, ContextWindowExceededError, Timeout
from pydantic import ValidationError

from .compaction import request_messages
from .event import (
    CostReported,
    ErrorOccurred,
    EventBus,
    MessageCommitted,
    RunFinished,
    StepStarted,
    TextDelta,
    TokenUsageReported,
    ToolFinished,
    ToolStarted,
)
from .images import MAX_IMAGES, ImageBlock
from .mentions import file_context, filter_images, image_paths, project_context
from .messages import INVALID_TOOL_ARGUMENTS, TRUNCATED_RESPONSE, Message, TextBlock, ToolResultBlock
from .progress import RunProgress
from .provider import LiteLLMProvider
from .state import State
from .tools.bash import ManagedBash
from .tools.files import ReadFile
from .tools.search import Glob, Grep

PLAN_TOOLS = {"read_file": ReadFile, "grep": Grep, "glob": Glob}
SHELL_SEARCH = re.compile(
    r"(?:^|[;&|\n(])\s*(?:command\s+)?(?:/[\w/-]+/)?"
    r"(?:(?:[ef]?grep|rg|find|fd|glob|git\s+grep)(?=\s|$|[;&|])|ls\s+[^;&|\n]*[*?])"
)
MAX_PENDING = 8
MAX_PENDING_CHARS = 16_000
MAX_RESPONSE_CORRECTIONS = 3
STEERING_SKIP = "Skipped because the user provided new instructions."


def payment_details(exc):
    # LiteLLM can wrap the original HTTP response several exceptions deep.
    for _ in range(8):
        if exc is None:
            break
        response = getattr(exc, "response", None)
        try:
            error = response.json()["error"]
            metadata = error.get("metadata") or {}
            source = metadata.get("limit_source")
            message = str(error.get("message", "")).lower()
            token_limit = metadata.get("reason") == "weight_exceeds_budget" or "fewer max_tokens" in message
            delay = str(getattr(response, "headers", {}).get("retry-after", ""))
            seconds = int(delay) if delay.isdecimal() and len(delay) <= 2 else 0
            return source, seconds if seconds <= 60 else 0, token_limit
        except (AttributeError, KeyError, TypeError, ValueError, httpx.StreamError):
            exc = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
    return None, 0, False


def provider_failure(exc, backoff=1):
    """Return a safe message and seconds to wait before retrying, or zero to stop."""
    status = getattr(exc, "status_code", None)
    if isinstance(exc, AuthenticationError) or status == 401:
        return "Provider authentication failed. Use /models to change credentials.", 0
    if status == 402:
        source, delay, token_limit = payment_details(exc)
        hints = {
            "openrouter_key_limit": "Check the API key's spending limit.",
            "openrouter_credits": "Account credits cannot cover this request.",
            "openrouter_in_flight_budget": "Wait for pending OpenRouter charges to settle before retrying.",
            "openrouter_workspace_budget": "Check the workspace budget.",
            "openrouter_guardrail_budget": "Check the guardrail budget.",
        }
        hint = hints.get(source) if isinstance(source, str) else None
        if token_limit:
            hint = "Token allowance exceeds the budget. Lower max_tokens via /config or --max-output-tokens."
        elif source == "openrouter_in_flight_budget" and delay:
            return "Provider budget error (HTTP 402). OpenRouter has pending charges.", delay
        return "Provider budget error (HTTP 402). " + (hint or "Check account credits and API key limits."), 0
    if isinstance(exc, ContextWindowExceededError) or status == 413:
        return "Request exceeds the model limit. Shorten the prompt or choose a larger context window with /models.", 0
    if getattr(exc, "rate_limit_type", None) == "budget" or getattr(exc, "code", None) == "insufficient_quota":
        return "Provider quota exhausted. Check the account budget or choose another provider with /models.", 0
    if status in (403, 404):
        return "Model or endpoint unavailable for these credentials. Check /models and the API base.", 0
    server_error = isinstance(status, int) and 500 <= status < 600
    if isinstance(exc, (APIConnectionError, Timeout, ConnectionError, TimeoutError)) or status in (408, 429) or server_error:
        return f"Temporary provider failure ({status or type(exc).__name__}).", backoff
    if isinstance(status, int) and 400 <= status < 500:
        return f"Provider rejected the request (HTTP {status}). Check /models and /config for output token and temperature settings.", 0
    return str(exc) or type(exc).__name__, 0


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
        self.planning = False
        self.retryable = False
        self.project_chars = 0
        self._session_costs: dict[str, CostReported] = {}
        self._steering: deque[Message] | None = None
        self._project: Message | None = None

    def schemas(self):
        if not self.planning:
            return self.tools.schemas()
        return [tool.to_schema() for name, cls in PLAN_TOOLS.items() if type(tool := self.tools.get(name)) is cls]

    def system_prompt(self):
        prompt = self.config.system_prompt
        if self.planning:
            return (prompt or "") + (
                "\nPlan mode. Only inspect files. Return a proposed checklist of changes, risks and verification steps. "
                "Wait for the user to exit plan mode before implementation."
            )
        return prompt

    def steer(self, query: str, *, images: tuple[ImageBlock, ...] = ()) -> bool:
        """Queue input synchronously on the running agent's event loop."""
        if self._steering is None or self.state.status != "running":
            raise ValueError("No active run. Submit again when ready.")
        if "\n" not in query:
            query = query.strip()
        if (not query.strip() and not images) or query.lstrip().startswith(("/", "!")):
            raise ValueError("Enter a message. Commands and skills are available after the run.")
        query, images = filter_images(self, query, images)
        if not query and not images:
            return False
        if len(self._steering) >= MAX_PENDING or sum(len(m.text) for m in self._steering) + len(query) > MAX_PENDING_CHARS:
            raise ValueError(f"Queue limit reached ({MAX_PENDING} messages or {MAX_PENDING_CHARS:,} characters).")
        queued_images = sum(len(m.images) + len(image_paths(m.text)) for m in self._steering)
        if len(images) + len(image_paths(query)) + queued_images > MAX_IMAGES:
            raise ValueError("Too many queued images. Wait for the current batch.")
        self._steering.append(Message.user(query, images))
        return True

    def _commit(self, message: Message, original_prompt: str | None = None, *, steering: bool = False):
        if original_prompt is not None and original_prompt != message.text:
            message.original_prompt = original_prompt
        self.state.add(message)
        self.bus.emit(MessageCommitted(message=message, original_prompt=original_prompt, steering=steering))

    async def _prepare_step(self):
        # Only the run loop writes history. Keep the whole batch pending through
        # file reads and compaction so a failure leaves the original drafts intact.
        prepared = []
        while True:
            while len(prepared) < len(self._steering):
                pending = self._steering[len(prepared)]
                images = pending.images
                try:
                    context = await file_context(self, pending.text, images=images)
                except Exception as exc:
                    raise ValueError(f"File mention: {exc}") from exc
                prepared.append(Message.user(pending.text + context, tuple(images)))
            if self.compactor:
                messages = self.state.messages
                fresh = await self.compactor.maybe_compact(
                    [*messages, *prepared] if prepared else messages, self.schemas(), project=self._project
                )
                if fresh is not None:
                    # Compaction preserves the suffix from the last assistant onward.
                    self.state.messages = fresh[: -len(prepared)] if prepared else fresh
            if len(prepared) == len(self._steering):
                break

        if prepared:
            if self.config.max_cost is not None or self.config.max_session_cost is not None:
                self.provider.check_budget()
            if isinstance(self.provider, LiteLLMProvider):
                self.provider.clear_continuation()
            self.progress.redirect()
            self._correction_count = 0
            self._correction = None
            for message in prepared:
                self._commit(message, self._steering.popleft().text, steering=True)

    @property
    def _session_id(self) -> str:
        return getattr(getattr(self, "recorder", None), "name", "")

    def restore_session_cost(self, cost: CostReported) -> None:
        # Preserve charges still in memory if writing the transcript failed.
        previous = self._session_costs.get(self._session_id)
        if previous:
            cost = CostReported(
                spent=max(cost.spent, previous.spent), limit=None,
                incomplete=cost.incomplete or previous.incomplete,
                estimated=cost.estimated or previous.estimated,
            )
        self._session_costs[self._session_id] = cost

    def session_cost(self, run: CostReported | None = None) -> CostReported:
        previous = self._session_costs.get(self._session_id)
        costs = [cost for cost in (previous, run) if cost is not None]
        return CostReported(
            spent=sum(cost.spent for cost in costs),
            limit=self.config.max_session_cost,
            estimated=any(cost.estimated for cost in costs),
            incomplete=any(cost.incomplete for cost in costs),
        )

    def _cost_status(self) -> CostReported | None:
        return getattr(self.provider, "cost_status", None)

    async def _step(self):
        await self._prepare_step()
        seconds_left = self._deadline - asyncio.get_running_loop().time() if self._deadline is not None else None
        reminder = self.progress.reminder(
            self.config,
            self.state.step,
            seconds_left=seconds_left,
            context=getattr(self.compactor, "context_usage", None),
            cost=self._cost_status(),
            correction=self._correction,
        )
        recover = self.progress.truncations >= 2 and (self._correction or "").startswith(TRUNCATED_RESPONSE)
        messages = request_messages(self.state.messages, recover=recover)
        if self._project:
            messages.insert(0, self._project)
        messages.append(Message.user(reminder))
        partial_text = []

        def on_delta(delta):
            partial_text.append(delta)
            self.bus.emit(TextDelta(delta=delta))

        started = monotonic()
        try:
            chat_result = await self.provider.chat(
                messages=messages,
                tools=self.schemas(),
                system_prompt=self.system_prompt(),
                on_text_delta=on_delta,
            )
        except asyncio.CancelledError:
            if partial_text:
                self._commit(Message(role="assistant", content=[TextBlock(text="".join(partial_text))]))
            raise
        finally:
            self.progress.model_seconds += monotonic() - started
            if cost := self._cost_status():
                self.bus.emit(cost)
        if chat_result.usage:
            if chat_result.usage.reasoning_tokens is not None:
                self.progress.reasoning_tokens = (self.progress.reasoning_tokens or 0) + chat_result.usage.reasoning_tokens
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
        if error := reply.response_error:
            retry = (
                "Choose an exact name from the available tools and use a structured call with a JSON object. "
                "Do not print tool markup. If finished, give the user a concise answer."
            )
            if error == TRUNCATED_RESPONSE:
                self.progress.truncations += 1
                if limit := self.config.max_output_tokens:
                    error += f" Configured --max-output-tokens is {limit}."
                retry = (
                    "Keep reasoning brief. Send one small structured tool call with JSON arguments. "
                    "Split large edits across turns, or give a short final answer if finished."
                )
                if self.progress.truncations >= 2:
                    retry = (
                        "Repeated cutoff. Use the latest evidence. Skip the recap and send only the smallest next "
                        "structured action. Prefer a narrow replacement over rewriting a whole file."
                    )
                if self._correction_count == MAX_RESPONSE_CORRECTIONS - 1:
                    retry += " Last retry. If a safe action cannot fit, briefly report progress and the remaining blocker."
            elif error == INVALID_TOOL_ARGUMENTS:
                retry = (
                    "Resend the structured tool call with a single JSON object matching the tool schema. "
                    "Use double quotes for keys and strings, escape embedded quotes and newlines, and omit trailing commas."
                )
            if self._correction_count >= MAX_RESPONSE_CORRECTIONS or self.state.step >= self.config.max_steps:
                self.progress.stop_reason = "response_truncation" if reply.response_error == TRUNCATED_RESPONSE else "invalid_response"
                raise RuntimeError(error)
            self.progress.corrections += 1
            self._correction_count += 1
            self._correction = f"{error} No tools ran from that response. {retry}"
            if self._correction_count > 1 and error != TRUNCATED_RESPONSE:
                self._correction += " Simplify to one action with only required fields. If blocked, report what remains."
            self.bus.emit(ErrorOccurred(error=f"{error} Requesting correction {self._correction_count}/{MAX_RESPONSE_CORRECTIONS}."))
            return False
        self._correction = None
        self._correction_count = 0
        self._commit(reply)

        calls = reply.tool_uses
        if not calls:
            return not self._steering
        results = []
        for call in calls:
            if self._steering:
                self._skip_remaining(calls, results, STEERING_SKIP)
                break
            limit = getattr(self.config, "max_tool_calls", None)
            if limit is not None and self.progress.tool_calls >= limit:
                self._skip_remaining(calls, results, "Skipped because the tool call limit was reached.")
                self._commit(Message(role="user", content=results))
                self.progress.stop_reason = "tool_limit"
                raise RuntimeError(f"Tool call limit reached ({limit}).")
            self.progress.tool_calls += 1
            self.bus.emit(ToolStarted(call=call))

            tool = self.tools.get(call.name)
            if self.planning and type(tool) is not PLAN_TOOLS.get(call.name):
                tool_result = ToolResultBlock(tool_use_id=call.id, content="[BLOCKED] Plan mode allows read_file, grep and glob.", is_error=True)
            elif (call.name == "bash" and self.tools.get("grep") and self.tools.get("glob")
                  and SHELL_SEARCH.search(str(call.input.get("command", "")))):
                tool_result = ToolResultBlock(
                    tool_use_id=call.id, content="Use native grep for literal text or glob for file discovery instead of Bash.", is_error=True
                )
            elif tool is None:
                available = ", ".join(self.tools.names()) or "none"
                tool_result = ToolResultBlock(
                    tool_use_id=call.id,
                    content=f"Unknown tool: {call.name}. Choose an exact name from the available tools: {available}.",
                    is_error=True,
                )
                self._is_step_tool_failed = True
            else:
                try:
                    args = tool.params.model_validate(call.input)
                    reason = None
                    for hook in self.hooks:
                        if self._steering:
                            break
                        reason = await hook(call)
                        if reason is not None:
                            break
                    if reason is not None:
                        tool_result = ToolResultBlock(
                            tool_use_id=call.id,
                            content=f"[BLOCKED] {reason} Respect this restriction. Use an allowed approach or explain the blocker.",
                            is_error=True,
                        )
                    elif self._steering:
                        tool_result = ToolResultBlock(tool_use_id=call.id, content=STEERING_SKIP, is_error=True)
                    else:
                        output = await tool.run(args)
                        code = getattr(tool, "exit_code", None) if call.name == "bash" else None
                        tool_result = ToolResultBlock(tool_use_id=call.id, content=output, exit_code=code)
                except asyncio.CancelledError:
                    self._skip_remaining(calls, results, "Skipped because the run was cancelled.", interrupted=True)
                    self._commit(Message(role="user", content=results))
                    raise
                except Exception as exc:
                    detail = str(exc) or type(exc).__name__
                    if isinstance(exc, ValidationError):
                        fields = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors(include_input=False)[:4]]
                        detail = f"Invalid {call.name} arguments. Check the schema and correct these fields: " + " | ".join(fields)
                    elif isinstance(exc, TimeoutError):
                        detail += " Check for partial effects first. Narrow the operation or report what could not be verified."
                    tool_result = ToolResultBlock(tool_use_id=call.id, content=detail, is_error=True)
                    self._is_step_tool_failed = True
            self.bus.emit(ToolFinished(call=call, result=tool_result))
            results.append(tool_result)

        self.progress.record(calls, results)
        if self.progress.edits and self.progress.first_edit_step is None:
            self.progress.first_edit_step = self.state.step
        self._commit(Message(role="user", content=results))
        return False

    def _skip_remaining(self, calls, results, reason, *, interrupted=False):
        for call in calls[len(results) :]:
            detail = "Interrupted by user." if interrupted else reason
            interrupted = False
            result = ToolResultBlock(tool_use_id=call.id, content=detail, is_error=True)
            results.append(result)
            self.bus.emit(ToolFinished(call=call, result=result))

    def _start_budget(self) -> str | None:
        budget = self.config.max_cost
        if self.config.max_session_cost is not None:
            session = self.session_cost()
            if session.incomplete or session.spent >= session.limit or isclose(session.spent, session.limit, rel_tol=1e-12):
                reason = "Session cost is incomplete" if session.incomplete else "Session cost limit reached"
                return f"{reason} ({session.summary}). Review the session budget in /config."
            remaining = session.limit - session.spent
            budget = remaining if budget is None else min(budget, remaining)
        if budget is not None or hasattr(self.provider, "reset_budget"):
            self.provider.reset_budget(budget)
        return None

    async def compact(self) -> bool:
        if self._steering is not None or not self.compactor:
            raise ValueError("Compaction unavailable. Wait for the current run to finish.")
        if error := self._start_budget():
            raise ValueError(error)
        try:
            async with asyncio.timeout(self.config.timeout):
                fresh = await self.compactor.maybe_compact(self.state.messages, self.schemas(), manual=True)
            if fresh is None:
                return False
            self.state.messages = fresh
            return True
        except TimeoutError:
            raise ValueError("Compaction timed out. Context unchanged.") from None
        finally:
            if cost := self._cost_status():
                self.bus.emit(cost)
                self._session_costs[self._session_id] = self.session_cost(cost)

    async def run(self, user_query: str, *, original_prompt: str | None = None, images: tuple[ImageBlock, ...] = ()):
        if self._steering is not None:
            raise RuntimeError("An agent run is already active.")
        self.retryable = False
        self.state.status = "running"
        self.state.step = 0
        self.state.reset_error()
        self.progress = RunProgress()
        self._correction = None
        self._correction_count = 0
        self._is_step_tool_failed = False
        if error := self._start_budget():
            self.progress.stop_reason = "session_budget"
            self._stop(error)
            return None
        timeout = getattr(self.config, "timeout", None)
        self._steering = deque()
        try:
            self._commit(Message.user(user_query, images), original_prompt)
            async with asyncio.timeout(timeout) as timer:
                self._deadline = timer.when()
                self._project = await project_context(self, original_prompt)
                self.project_chars = len(self._project.text) if self._project else 0
                return await self._run_steps()
        except TimeoutError:
            self.progress.stop_reason = "timeout"
            self._stop(f"Run timed out after {timeout:g}s.")
        except asyncio.CancelledError:
            self.state.status = "cancelled"
            self.bus.emit(RunFinished(status="cancelled"))
            raise
        finally:
            self.retryable = self.state.status == "error"
            self.retry_plan = self.planning
            self._steering = None
            self._project = None
            if cost := self._cost_status():
                self._session_costs[self._session_id] = self.session_cost(cost)
            if isinstance(self.provider, LiteLLMProvider):
                self.provider.clear_continuation()
            bash = self.tools.get("bash")
            if isinstance(bash, ManagedBash) and bash.jobs.jobs:
                cleanup = asyncio.create_task(bash.jobs.close())
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    await cleanup
                    raise

    async def retry(self):
        if not self.retryable or self.state.status != "error" or self.planning != self.retry_plan:
            raise ValueError("Retry requires a failed run in the same mode and session.")
        return await self.run(
            "Continue the interrupted request from the recorded results. Check for partial effects before retrying. "
            "Do not repeat completed actions or bypass denials.",
            original_prompt="/retry",
        )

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
                backoff = min(2 ** (self.state.consecutive_errors - 1), 8)
                message, retry_delay = provider_failure(exc, backoff)
                if retry_delay and self.state.consecutive_errors < self.config.max_consecutive_errors and self.state.step < self.config.max_steps:
                    self.bus.emit(ErrorOccurred(error=f"{message} Retrying in {retry_delay}s."))
                    continue
                self.progress.stop_reason = self.progress.stop_reason or type(exc).__name__
                self._stop(message)
                return None
            if failed:
                self.state.record_error()
                self.bus.emit(ErrorOccurred(error="Tool call failed."))
                if self.state.consecutive_errors >= self.config.max_consecutive_errors:
                    self.progress.stop_reason = "tool_errors"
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
        self.progress.stop_reason = "step_limit"
        self._stop(f"Step limit reached ({self.config.max_steps}).")
