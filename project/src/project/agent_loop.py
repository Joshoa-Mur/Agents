"""Простой цикл агента. Импорт не вызывает API и не читает ключ."""

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests
from dotenv import load_dotenv

from project.tools import TOOLS, run_tool


@dataclass
class Ledger:
    calls: list = field(default_factory=list)

    def add(self, tag, model, usage, seconds=0.0):
        cost = usage.get("cost")
        self.calls.append({
            "tag": tag, "model": model,
            "prompt": usage.get("prompt_tokens", 0),
            "completion": usage.get("completion_tokens", 0),
            "cost": cost, "seconds": round(seconds, 2),
        })
        return cost

    @property
    def total(self):
        if any(call["cost"] is None for call in self.calls):
            return None
        return sum(call["cost"] for call in self.calls)

    def table(self):
        """Сводные строки по модели и метке; не требует pandas."""
        groups = {}
        for call in self.calls:
            key = (call["tag"], call["model"])
            row = groups.setdefault(key, {
                "tag": key[0], "model": key[1], "calls": 0,
                "prompt": 0, "completion": 0, "cost": 0.0, "seconds": 0.0,
            })
            row["calls"] += 1
            for name in ("prompt", "completion", "seconds"):
                row[name] += call[name]
            if row["cost"] is None or call["cost"] is None:
                row["cost"] = None
            else:
                row["cost"] += call["cost"]
        return list(groups.values())


ledger = Ledger()


class ModelAPIError(RuntimeError):
    """Безопасная диагностика API без ключей и тела HTTP-ответа."""


def post_with_retry(body, attempts=3):
    """Запрос к OpenRouter; ключ берётся из окружения или .env проекта."""
    if attempts < 1:
        raise ValueError("attempts должен быть положительным")
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise ModelAPIError("Не задан OPENROUTER_API_KEY.")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    for attempt in range(attempts):
        try:
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                json=body, headers=headers, timeout=120,
            )
        except (requests.Timeout, requests.ConnectionError):
            if attempt == attempts - 1:
                raise ModelAPIError("Не удалось подключиться к API модели.") from None
        else:
            if response.status_code == 200:
                return response.json()
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                hints = {
                    400: "Проверьте идентификатор модели и параметры запроса.",
                    401: "Проверьте OPENROUTER_API_KEY.",
                    402: "Недостаточно средств или превышен лимит расходов.",
                    403: "Нет доступа к модели или запрос запрещён провайдером.",
                    404: "Модель или подходящий провайдер не найдены.",
                    429: "Превышен лимит запросов; попробуйте позже.",
                }
                hint = hints.get(response.status_code, "Ошибка сервиса модели; попробуйте позже.")
                raise ModelAPIError(f"API модели вернул HTTP {response.status_code}. {hint}")
        time.sleep(1.5 * (attempt + 1))


def chat(messages, model, tools=None, tag="chat", temperature=None):
    body = {"model": model, "messages": messages, "usage": {"include": True}}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    if temperature is not None:
        body["temperature"] = temperature
    started = time.perf_counter()
    data = post_with_retry(body)
    ledger.add(tag, model, data.get("usage") or {}, time.perf_counter() - started)
    return data["choices"][0]["message"]


def _call_key(call):
    """ID вызова меняется, поэтому повтор определяем по имени и аргументам."""
    function = call["function"]
    arguments = function["arguments"]
    try:
        arguments = json.loads(arguments)
    except (ValueError, TypeError):
        pass
    return function["name"], json.dumps(arguments, sort_keys=True, ensure_ascii=False)


def agent_loop(messages: list[dict], model: str, tool_names=None, max_steps: int = 8,
               *, tool_executor=None) -> str:
    """Обрабатывает историю, дополняет её на месте и возвращает итоговый текст.

    Передавай свежую историю с system-инструкцией, датой письма и сообщением
    клиента. tool_names=None разрешает все инструменты, [] — ни одного.
    ledger общий: для отдельного замера перед запуском очисти ledger.calls.
    """
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages должен быть непустым списком сообщений")
    if not isinstance(max_steps, int) or max_steps < 1:
        raise ValueError("max_steps должен быть положительным целым числом")
    names = list(TOOLS) if tool_names is None else list(tool_names)
    unknown = set(names) - TOOLS.keys()
    if unknown:
        raise ValueError(f"Неизвестные инструменты: {sorted(unknown)}")
    schemas = [TOOLS[name]["schema"] for name in names]
    execute_tool = run_tool if tool_executor is None else tool_executor
    allowed = set(names)
    seen = set()

    for step in range(1, max_steps + 1):
        try:
            msg = chat(messages, model, tools=schemas or None, tag="agent")
        except ModelAPIError as error:
            return f"Не удалось получить ответ модели: {error} Обработка не завершена."
        except (requests.RequestException, RuntimeError, KeyError, ValueError, TypeError):
            return "Не удалось получить ответ модели. Обработка не завершена."
        if not isinstance(msg, dict) or msg.get("role") != "assistant":
            return "Модель вернула некорректное сообщение. Обработка не завершена."
        calls = msg.get("tool_calls") or []
        if not isinstance(calls, list) or any(
            not isinstance(call, dict)
            or not isinstance(call.get("id"), str) or not call["id"]
            or not isinstance(call.get("function"), dict)
            or not isinstance(call["function"].get("name"), str)
            or not isinstance(call["function"].get("arguments"), str)
            for call in calls
        ) or len({call["id"] for call in calls}) != len(calls):
            return "Модель вернула некорректный вызов инструмента. Обработка не завершена."

        messages.append(msg)
        if not calls:
            return msg.get("content") or "Модель не предоставила итоговый ответ."

        repeated = False
        for call in calls:
            name = call["function"]["name"]
            key = _call_key(call)
            if key in seen:
                repeated = True
                result = {"role": "tool", "tool_call_id": call["id"],
                          "content": "Повторный вызов пропущен: те же имя и аргументы."}
            elif name not in allowed:
                result = {"role": "tool", "tool_call_id": call["id"],
                          "content": f"Инструмент {name} недоступен в этом запуске."}
            else:
                result = execute_tool(call)
            seen.add(key)
            messages.append(result)

        if repeated:
            return "Обработка остановлена: модель повторяет одинаковые вызовы инструментов."

    return "Достигнут лимит шагов. Итоговый ответ не подготовлен; нужна проверка сотрудником."
