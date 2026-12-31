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

    async def compact(messages, tools):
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
