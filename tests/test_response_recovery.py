import asyncio
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from sadhan.agent import Agent
from sadhan.config import Config
from sadhan.provider import ChatResult, LiteLLMProvider, Usage
from sadhan.tools.files import WriteFile
from sadhan.tools.registry import ToolRegistry


def reply(text=None, calls=None, reason="stop"):
    message = NS(content=text, tool_calls=calls)
    response = NS(choices=[NS(message=message, finish_reason=reason)])
    return ChatResult(message=LiteLLMProvider("test")._from_response(response), usage=Usage(prompt_tokens=10))


def make_agent(tmp_path, responses, steps=5):
    tools = ToolRegistry()
    tools.add(WriteFile(tmp_path))
    provider = NS(chat=AsyncMock(side_effect=responses))
    return Agent(provider=provider, config=Config(max_steps=steps), tools=tools, hooks=[])


def write(arguments):
    return NS(id="1", function=NS(name="write_file", arguments=arguments))


markup = '\n<｜DSML｜ calls>\n<｜DSML｜ invoke name="write_file">'


@pytest.mark.parametrize("invalid", [reply(markup), reply(" "), reply("cut", reason="length"), reply("text", reason="tool_calls")])
def test_correct_once_then_resume_normal_tools(tmp_path, invalid):
    valid = reply(calls=[write('{"path":"a","content":"ok"}')])
    agent = make_agent(tmp_path, [invalid, valid, reply("done")])
    assert asyncio.run(agent.run("create a")).text == "done"
    assert (tmp_path / "a").read_text() == "ok"
    assert agent.state.total_prompt_tokens == 30
    assert "structured" in agent.provider.chat.await_args_list[1].kwargs["messages"][-1].text
    assert not any(m.response_error or "structured" in m.text for m in agent.state.messages)


@pytest.mark.parametrize("steps", [1, 3, 5])
def test_invalid_batch_never_executes_and_retries_are_bounded(tmp_path, steps):
    bad = reply(calls=[write('{"path":"a","content":"ok"}'), write('{"path":')])
    agent = make_agent(tmp_path, [bad, bad, bad, bad, reply("done")], steps)
    assert asyncio.run(agent.run("create a")) is None
    assert agent.state.status == "error"
    assert agent.state.step == min(steps, 4)
    assert agent.provider.chat.await_count == agent.state.step
    assert not (tmp_path / "a").exists()


def test_quoted_markup_is_a_normal_answer():
    assert reply("Example markup: " + markup).message.response_error is None


@pytest.mark.parametrize("call", [NS(id="1", function=None), write(None), write("[]")])
def test_incomplete_calls_need_correction(call):
    assert reply(calls=[call]).message.response_error


def test_truncation_takes_precedence_over_incomplete_json(tmp_path):
    cut = reply(calls=[write('{"path":"a","content":"ok"}'), write('{"path":')], reason="length")
    agent = make_agent(tmp_path, [cut, reply("done")])
    agent.config = Config(max_output_tokens=4096)
    assert asyncio.run(agent.run("create a")).text == "done"
    reminder = agent.provider.chat.await_args_list[1].kwargs["messages"][-1].text
    assert "truncated" in reminder
    assert "--max-output-tokens is 4096" in reminder
    assert "one small structured tool call" in reminder
    assert not (tmp_path / "a").exists()
    assert agent.config.max_output_tokens == 4096


def test_valid_tool_call_restores_all_three_corrections(tmp_path):
    cut = reply("unfinished", reason="length")
    valid = reply(calls=[write('{"path":"a","content":"ok"}')])
    agent = make_agent(tmp_path, [cut, cut, cut, valid, cut, cut, cut, reply("done")], steps=8)
    assert asyncio.run(agent.run("create a")).text == "done"
    assert (tmp_path / "a").read_text() == "ok"
    assert agent.state.step == 8
    assert agent.state.total_prompt_tokens == 80
    assert all("unfinished" not in message.text for message in agent.state.messages)


def test_mixed_failures_share_limit_but_get_specific_corrections(tmp_path):
    bad = reply(calls=[write('{"path":')])
    cut = reply(calls=[write('{"path":')], reason="length")
    unnamed = reply(calls=[NS(id="1", function=None)])
    agent = make_agent(tmp_path, [bad, cut, unnamed, bad, reply("done")])
    assert asyncio.run(agent.run("create a")) is None
    assert agent.state.status == "error"
    assert agent.provider.chat.await_count == 4
    json_retry, length_retry, name_retry = [
        call.kwargs["messages"][-1].text for call in agent.provider.chat.await_args_list[1:]
    ]
    assert "single JSON object" in json_retry and "truncated" not in json_retry
    assert "truncated" in length_retry and "single JSON object" not in length_retry
    assert "missing its tool name" in name_retry
    assert len(agent.state.messages) == 1


def test_bad_schema_and_unknown_tools_give_specific_feedback(tmp_path):
    missing = NS(id="2", function=NS(name="save", arguments="{}"))
    agent = make_agent(tmp_path, [reply(calls=[write('{"content":"private data"}'), missing]), reply("done")])
    assert asyncio.run(agent.run("create a")).text == "done"
    invalid, unknown = agent.state.messages[2].content
    assert "schema" in invalid.content and "path" in invalid.content and "private data" not in invalid.content
    assert "Unknown tool: save" in unknown.content and "write_file" in unknown.content
    assert "Correct only the failed part" in agent.provider.chat.await_args.kwargs["messages"][-1].text


def test_repeated_bad_replies_simplify_then_yield_to_final_step(tmp_path):
    invalid = reply(calls=[write("{")])
    agent = make_agent(tmp_path, [invalid, invalid, invalid, reply("blocked")], steps=4)
    assert asyncio.run(agent.run("create a")).text == "blocked"
    first, second, last = [req.kwargs["messages"][-1].text for req in agent.provider.chat.await_args_list[1:]]
    assert "Simplify" not in first and "Simplify" in second
    assert "Answer now without tools" in last and "Resend" not in last


def test_denied_call_does_not_suggest_bypassing_hook(tmp_path):
    agent = make_agent(tmp_path, [reply(calls=[write('{"path":"a","content":"ok"}')]), reply("blocked")])
    agent.hooks.append(AsyncMock(return_value="user declined"))
    assert asyncio.run(agent.run("create a")).text == "blocked"
    assert "Respect this restriction" in agent.state.messages[2].content[0].content
    assert not (tmp_path / "a").exists()


def test_recurring_truncation_reduces_old_results_only_on_retry(tmp_path):
    cut = reply("unfinished", reason="length")
    agent = make_agent(tmp_path, [cut, cut, cut, reply("done")])
    from sadhan.messages import Message, ToolResultBlock

    for i in ("a", "b"):
        agent.state.add(Message(role="user", content=[ToolResultBlock(tool_use_id=i, content=i * 8000)]))
    assert asyncio.run(agent.run("continue")).text == "done"
    requests = [call.kwargs["messages"] for call in agent.provider.chat.await_args_list]
    assert len(requests[1][0].content[0].content) == 8000
    assert "omitted" in requests[2][0].content[0].content
    assert requests[2][1].content[0].content == "b" * 8000
    assert "Last retry" in requests[3][-1].text
    assert agent.state.messages[0].content[0].content == "a" * 8000


def test_failure_metrics_distinguish_corrections_from_empty_patch_recovery(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from benchmarks.swebench.metrics import Metrics

    cut = reply(reason="length")
    usage = NS(completion_tokens=100, completion_tokens_details={"reasoning_tokens": 90})
    cut.usage = LiteLLMProvider("test")._collect_usage(NS(usage=usage))
    valid = reply(calls=[write('{"path":"a","content":"ok"}')])
    agent = make_agent(tmp_path, [valid, cut, cut, cut, cut, reply("done")])
    agent.provider.spent = 0
    agent.provider.effort = "default"
    agent.retried = False
    agent.redirects = 0
    assert asyncio.run(agent.run("create a")) is None
    summary = Metrics(None, None).summary(agent)
    assert summary["termination_reason"] == "response_truncation"
    assert summary["truncated_responses"] == 4
    assert summary["response_corrections"] == 3
    assert summary["recovery_attempted"] and not summary["empty_patch_recovery_attempted"]
    assert summary["first_file_edit_step"] == 1
    assert summary["reasoning_tokens"] == 360
    assert summary["model_seconds"] >= 0
    assert asyncio.run(agent.run("again")).text == "done"
    assert agent.progress.stop_reason is None and not agent.progress.truncations
