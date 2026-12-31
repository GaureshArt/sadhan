import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest

from sadhan.agent import Agent
from sadhan.config import Config
from sadhan.event import CostReported
from sadhan.provider import CostLimitError, LiteLLMProvider
from sadhan.tools.registry import ToolRegistry


def response(cost=None, text="done"):
    return NS(usage=NS(cost=cost, prompt_tokens=20, completion_tokens=4), choices=[NS(message=NS(content=text), finish_reason="stop")])


def test_reported_and_estimated_costs_accumulate_without_a_cap(monkeypatch):
    estimate = Mock(return_value=0.01)
    monkeypatch.setattr("sadhan.provider.litellm.completion_cost", estimate)
    provider = LiteLLMProvider("test")
    provider._charge(response(0.02), [])
    provider._charge(response(), [NS(usage=NS(cost=0.03))])
    assert provider.cost_status.summary == "cost $0.05"
    estimate.assert_not_called()
    provider._charge(response(), [])
    estimate.assert_called_once()
    assert provider.cost_status.summary == "cost ~$0.06"


@pytest.mark.parametrize("price", [None, -1, float("nan"), float("inf")])
def test_unpriced_calls_continue_only_when_uncapped(monkeypatch, price):
    monkeypatch.setattr("sadhan.provider.litellm.completion_cost", Mock(side_effect=ValueError))
    provider = LiteLLMProvider("test")
    provider._charge(response(price), [])
    assert provider.cost_status.summary == "cost unknown"
    provider._charge(response(0.01), [])
    assert provider.cost_status.summary == "known cost $0.01 (partial)"
    provider.reset_budget(0.05)
    assert not provider.cost_status.incomplete
    with pytest.raises(CostLimitError, match="Cannot determine"):
        provider._charge(response(price), [])


@pytest.mark.parametrize("limit", [None, 0.05])
def test_cost_across_correction_and_new_run(monkeypatch, limit):
    async def stream():
        yield NS(choices=[])

    requests = []

    async def fake_completion(**kwargs):
        assert kwargs["stream_options"]["include_usage"]
        requests.append(kwargs["messages"][-1]["content"])
        return stream()

    monkeypatch.setattr("sadhan.provider.acompletion", fake_completion)
    monkeypatch.setattr("sadhan.provider.stream_chunk_builder", Mock(side_effect=[response(0.046, ""), response(0.01), response(0)]))
    provider = LiteLLMProvider("test")
    agent = Agent(provider=provider, config=Config(max_cost=limit), tools=ToolRegistry(), hooks=[])
    events = []
    agent.bus.subscribe(events.append)
    assert asyncio.run(agent.run("hello")).text == "done"
    assert "cost $0.046" in requests[1] and "empty" in requests[1]
    assert "cost $0.056" in [e for e in events if isinstance(e, CostReported)][-1].summary
    if limit:
        assert "$0.004 left" in requests[1] and "Prioritize" in requests[1]
        with pytest.raises(CostLimitError, match="Cost limit reached"):
            provider.check_budget()
    else:
        assert "Prioritize" not in requests[1]
    assert asyncio.run(agent.run("again")).text == "done"
    assert "cost $0.046" not in requests[2] and provider.spent == 0


def test_compaction_charges_are_visible_before_chat():
    provider = LiteLLMProvider("test")

    async def compact(messages, tools, *, project=None):
        provider._charge(response(0.025), [])

    provider.chat = AsyncMock(return_value=NS(message=provider._from_response(response()), usage=None))
    agent = Agent(provider=provider, config=Config(max_cost=0.05), tools=ToolRegistry(), hooks=[], compactor=NS(maybe_compact=compact))
    assert asyncio.run(agent.run("hello")).text == "done"
    assert "cost $0.025/$0.05 ($0.025 left)" in provider.chat.await_args.kwargs["messages"][-1].text


@pytest.mark.parametrize("effort", ["default", "low"])
def test_openrouter_effort_respects_output_cap(monkeypatch, effort):
    async def stream():
        yield NS(choices=[])

    completion = AsyncMock(return_value=stream())
    monkeypatch.setattr("sadhan.provider.acompletion", completion)
    monkeypatch.setattr("sadhan.provider.stream_chunk_builder", Mock(return_value=response(0)))
    provider = LiteLLMProvider("openrouter/test")
    provider.effort = effort
    provider.temperature = 0 if effort == "default" else None
    provider.max_output_tokens = 4096
    agent = Agent(provider=provider, config=Config(max_output_tokens=4096), tools=ToolRegistry(), hooks=[])
    assert asyncio.run(agent.run("hello")).text == "done"
    kwargs = completion.await_args.kwargs
    assert kwargs["max_tokens"] == 4096
    if effort == "default":
        assert kwargs["temperature"] == 0
    else:
        assert "temperature" not in kwargs
    assert "output cap 4096" in kwargs["messages"][-1]["content"]
    if effort == "default":
        assert "extra_body" not in kwargs
    else:
        assert kwargs["extra_body"] == {"reasoning": {"effort": effort}}


def test_session_budget_follows_conversation_and_tighter_limit(monkeypatch):
    async def stream():
        yield NS(choices=[])

    completion = AsyncMock(side_effect=lambda **kwargs: stream())
    monkeypatch.setattr("sadhan.provider.acompletion", completion)
    monkeypatch.setattr("sadhan.provider.stream_chunk_builder", Mock(side_effect=[response(0.04), response(0.01), response(0.02)]))
    provider = LiteLLMProvider("test")
    agent = Agent(provider=provider, config=Config(max_cost=0.04, max_session_cost=0.05), tools=ToolRegistry(), hooks=[])
    agent.recorder = NS(name="first")
    assert asyncio.run(agent.run("first")).text == "done"
    assert provider.max_cost == 0.04
    provider.model = "other"
    assert asyncio.run(agent.run("second")).text == "done"
    assert provider.max_cost == pytest.approx(0.01)
    agent.recorder.name = "second"
    assert asyncio.run(agent.run("third")).text == "done"
    assert agent.session_cost().spent == 0.02
    agent.recorder.name = "first"
    before = len(agent.state.messages)
    assert asyncio.run(agent.run("blocked")) is None
    assert len(agent.state.messages) == before
    assert agent.progress.stop_reason == "session_budget"
    assert completion.await_count == 3


def test_unknown_session_cost_blocks_later_prompts(monkeypatch):
    async def stream():
        yield NS(choices=[])

    completion = AsyncMock(return_value=stream())
    monkeypatch.setattr("sadhan.provider.acompletion", completion)
    monkeypatch.setattr("sadhan.provider.stream_chunk_builder", Mock(return_value=response()))
    monkeypatch.setattr("sadhan.provider.litellm.completion_cost", Mock(side_effect=ValueError))
    agent = Agent(provider=LiteLLMProvider("test"), config=Config(max_session_cost=1), tools=ToolRegistry(), hooks=[])
    assert asyncio.run(agent.run("unknown")) is None
    assert agent.session_cost().incomplete
    assert asyncio.run(agent.run("blocked")) is None
    assert completion.await_count == 1


def test_saved_budget_survives_resume_and_continue(tmp_path, monkeypatch):
    from sadhan import __main__ as cli
    from sadhan.preferences import Preferences
    from sadhan.sessions import load_session

    async def stream():
        yield NS(choices=[])

    monkeypatch.setenv("HOME", str(tmp_path))
    Preferences.save(Config(max_session_cost=0.06))
    completion = AsyncMock(side_effect=lambda **kwargs: stream())
    monkeypatch.setattr(cli, "Compactor", lambda *_: None)
    monkeypatch.setattr("sadhan.provider.acompletion", completion)
    monkeypatch.setattr("sadhan.provider.litellm.completion_cost", Mock(return_value=0.01))
    monkeypatch.setattr("sadhan.provider.stream_chunk_builder", Mock(side_effect=[response(0.02, ""), response(), response(0.03)]))

    def launch(resume=None, cont=False):
        return asyncio.run(cli.amain("test", None, tmp_path, resume, cont=cont, prompt="hello", web=False))

    assert launch() == 0
    path, = (tmp_path / ".sadhan/sessions").glob("*.jsonl")
    messages, cost = load_session(path)
    assert len(messages) == 2
    assert cost.spent == pytest.approx(0.03)
    assert cost.estimated and not cost.incomplete
    assert launch(resume=path.stem) == 0
    assert "$0.03 left" in completion.await_args.kwargs["messages"][-1]["content"]
    assert launch(cont=True) == 1
    assert completion.await_count == 3
    assert load_session(path)[1].spent == pytest.approx(0.06)


def test_open_session_restores_cost_and_flags_unpriced_history(tmp_path):
    import json

    from sadhan.sessions import SessionRecorder, load_session, sessions_command

    directory = tmp_path / ".sadhan/sessions"
    recorder = SessionRecorder(directory, "saved")
    recorder.record_charge(0.2, False)
    agent = Agent(provider=LiteLLMProvider("test"), config=Config(max_session_cost=0.3), tools=ToolRegistry(), hooks=[])
    agent.recorder = SessionRecorder(directory, "other")
    asyncio.run(sessions_command(agent, "open saved"))
    assert agent.session_cost().spent == 0.2
    recorder.record_charge(None, False)
    assert load_session(directory / "saved.jsonl")[1].incomplete
    legacy = directory / "legacy.jsonl"
    message = agent.provider._from_response(response()).model_dump(mode="json")
    legacy.write_text(json.dumps({"v": 1, "message": message}) + "\n")
    asyncio.run(sessions_command(agent, "open legacy"))
    assert agent.state.messages[0].text == "done"
    assert agent.session_cost().incomplete
    assert asyncio.run(agent.run("blocked")) is None
    assert agent.progress.stop_reason == "session_budget"


def test_stats_restore_usage_and_tool_failures(tmp_path):
    from sadhan.event import RunFinished, StepStarted, ToolFinished, ToolStarted
    from sadhan.messages import ToolResultBlock, ToolUseBlock
    from sadhan.sessions import SessionRecorder, SessionStats, load_session

    recorder = SessionRecorder(tmp_path / ".sadhan/sessions", "metrics")
    provider = LiteLLMProvider("test")
    provider.on_charge = recorder.record_charge
    recorder.handle(StepStarted(step=1))
    reply = response(0.2)
    reply.usage.prompt_tokens_details = {"cached_tokens": 12}
    reply.usage.completion_tokens_details = {"reasoning_tokens": 2}
    provider._charge(reply, [], 0.5)
    call = ToolUseBlock(id="one", name="bash", input={})
    recorder.handle(ToolStarted(call=call))
    recorder.handle(ToolFinished(call=call, result=ToolResultBlock(tool_use_id="one", content="", exit_code=1)))
    recorder.handle(RunFinished(status="error"))
    stats = SessionStats()
    messages, cost = load_session(recorder.sessions_dir / "metrics.jsonl", stats)
    assert not messages and cost.spent == 0.2 and not cost.incomplete
    assert stats == recorder.stats
    assert stats.runs == stats.steps == stats.calls == stats.failures == stats.responses == 1
    assert (stats.inputs, stats.outputs, stats.reasoning, stats.cached, stats.model_seconds) == (20, 4, 2, 12, 0.5)


def test_manual_compaction_keeps_last_turn_and_accounts_for_cost():
    from sadhan.compaction import Compactor
    from sadhan.messages import Message

    provider = LiteLLMProvider("test")
    agent = Agent(provider=provider, config=Config(context_window=100000, max_session_cost=0.05), tools=ToolRegistry(), hooks=[])
    agent.compactor = Compactor(provider, agent.config, agent.bus)
    provider.estimate_tokens = Mock(side_effect=[2000, 1000])
    history = [Message.user("previous"), provider._from_response(response()), Message.user("current"), provider._from_response(response())]
    agent.state.messages = history

    async def summarize(**kwargs):
        provider._charge(response(0.05), [])
        return NS(message=provider._from_response(response(text="short summary")))

    provider.chat = AsyncMock(side_effect=summarize)
    assert asyncio.run(agent.compact())
    assert agent.state.messages[1:] == history[2:]
    assert "short summary" in agent.state.messages[0].text
    assert agent.session_cost().spent == 0.05
    with pytest.raises(ValueError, match="Session cost limit"):
        asyncio.run(agent.compact())
    provider.chat.assert_awaited_once()


def test_manual_compaction_never_discards_history_on_failure():
    from sadhan.compaction import Compactor
    from sadhan.messages import Message

    provider = LiteLLMProvider("test")
    agent = Agent(provider=provider, config=Config(context_window=8192), tools=ToolRegistry(), hooks=[])
    agent.compactor = Compactor(provider, agent.config, agent.bus)
    provider.estimate_tokens = Mock(return_value=500)
    provider.chat = AsyncMock(side_effect=RuntimeError("offline"))
    history = [Message.user("first"), provider._from_response(response()), Message.user("second")]
    agent.state.messages = history
    with pytest.raises(ValueError, match="unchanged"):
        asyncio.run(agent.compact())
    assert agent.state.messages == history
