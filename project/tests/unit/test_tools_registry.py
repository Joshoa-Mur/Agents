import json
from datetime import date

import pytest
from pydantic import BaseModel, Field

from project import tools_registry as registry


class ExampleArgs(BaseModel):
    day: date = Field(description="Дата обращения.")


@pytest.fixture
def registered(monkeypatch):
    monkeypatch.setattr(registry, "TOOLS", {})
    received = []

    def example(args):
        received.append(args)
        return f"Дата: {args.day:%d.%m.%Y}"

    registry.register(example, ExampleArgs, "Проверка даты.")
    return received


def call(arguments='{"day": "2018-01-13"}', name="example"):
    return {"id": "call_1", "type": "function",
            "function": {"name": name, "arguments": arguments}}


def test_executes_with_validated_model_and_preserves_id(registered):
    result = registry.run_tool(call())
    assert result == {"role": "tool", "tool_call_id": "call_1",
                      "content": "Дата: 13.01.2018"}
    assert isinstance(registered[0], ExampleArgs)
    assert registered[0].day == date(2018, 1, 13)


@pytest.mark.parametrize("arguments", ['{', '{}', '{"day":"invalid"}'])
def test_invalid_arguments_do_not_execute_skill(registered, arguments):
    result = registry.run_tool(call(arguments))
    assert "неверный JSON или аргументы" in result["content"]
    assert result["tool_call_id"] == "call_1"
    assert registered == []


def test_unknown_tool_is_text(registered):
    assert "Неизвестный инструмент" in registry.run_tool(call(name="missing"))["content"]
    assert registered == []


def test_unexpected_skill_error_is_text(registered):
    def broken(args):
        raise RuntimeError("internal details")

    registry.register(broken, ExampleArgs, "Ошибка.")
    result = registry.run_tool(call(name="broken"))
    assert "ошибка выполнения (RuntimeError)" in result["content"]
    assert "internal details" not in result["content"]


@pytest.mark.parametrize("invalid", [None, {}, {"id": "call_1"}])
def test_malformed_call_returns_diagnostic(registered, invalid):
    assert "неверный формат вызова" in registry.run_tool(invalid)["content"]
    assert registered == []


def test_result_is_not_truncated(registered):
    def long_result(args):
        return "x" * 3000 + " needs_approval"

    registry.register(long_result, ExampleArgs, "Длинный ответ.")
    assert registry.run_tool(call(name="long_result"))["content"].endswith("needs_approval")


def test_real_registered_tool_without_llm():
    from project.tools import run_tool, TOOLS

    assert set(TOOLS) == {"find_order", "check_order_status", "calc_refund",
                          "escalate", "draft_reply", "knowledge_base"}
    result = run_tool(call(name="draft_reply", arguments=json.dumps({
        "reply_type": "clarification", "request_date": "2018-01-13",
        "clarification_question": "Какие позиции вы хотите вернуть?",
    })))
    assert "Какие позиции" in result["content"]
    assert result["role"] == "tool"
