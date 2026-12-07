"""Простой цикл агента. Импорт не вызывает API и не читает ключ."""

import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

from project.usage import Ledger, ledger
from project.tools import TOOLS, run_tool
from project.budget import BudgetExceeded, CURRENT_BUDGET
from project.context import compact_messages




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
        budget = CURRENT_BUDGET.get()
        reserved = budget.reserve(body) if budget else None
        try:
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                json=body, headers=headers, timeout=120,
            )
        except (requests.Timeout, requests.ConnectionError):
            if budget:
                budget.settle(reserved)
            if attempt == attempts - 1:
                raise ModelAPIError("Не удалось подключиться к API модели.") from None
        else:
            if response.status_code == 200:
                data = response.json()
                if budget:
                    budget.settle(reserved, data.get('usage'))
                return data
            if budget:
                budget.settle(reserved, rejected=True)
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


def chat(messages, model, tools=None, tag="chat", temperature=None, cache=True):
    from copy import deepcopy
    prepared = deepcopy(messages)
    # Стабильный system идёт первым; данные клиента не смешиваются с ним.
    if cache and model.startswith('anthropic/') and prepared and prepared[0].get('role') == 'system':
        text = prepared[0].get('content')
        if isinstance(text, str):
            prepared[0]['content'] = [{'type': 'text', 'text': text,
                                      'cache_control': {'type': 'ephemeral'}}]
    body = {"model": model, "messages": prepared, "usage": {"include": True},
            "max_tokens": int(os.getenv('MAX_OUTPUT_TOKENS', '1200'))}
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
               *, tool_executor=None, compact: bool = True, require_draft: bool = False) -> str:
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
    if 'knowledge_base' in names and os.getenv('KNOWLEDGE_TRANSPORT') == 'mcp':
        try:
            from project.mcp_client import get_agent_tool_schemas, schema_token_tax
            remote = get_agent_tool_schemas()
        except Exception:
            return 'Не удалось проверить MCP-сервер и описания инструментов. Обработка не завершена.'
        schemas = [s for s in schemas if s['function']['name'] != 'knowledge_base'] + remote
        budget = CURRENT_BUDGET.get()
        if budget:
            budget.record('mcp_schema', tools=['knowledge_base'],
                          schema_tokens=schema_token_tax(remote))
    execute_tool = run_tool if tool_executor is None else tool_executor
    allowed = set(names)
    cached_results = {}
    context_version = 0
    stalled_steps = 0

    for step in range(1, max_steps + 1):
        try:
            context = compact_messages(messages) if compact else messages
            msg = chat(context, model, tools=schemas or None, tag="agent")
        except BudgetExceeded as error:
            return f"{error} Требуется проверка сотрудником."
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
            if require_draft:
                from project.skills.draft_reply import DRAFT_PREFIXES
                drafted = any(m.get('role') == 'tool' and m.get('content', '').startswith(DRAFT_PREFIXES)
                              for m in messages)
                if not drafted:
                    messages.append({'role': 'user', 'content':
                        'Проверка результата: готового черновика draft_reply нет. '
                        'Вызовите draft_reply с подтверждёнными фактами. '
                        'Если фактов не хватает, подготовьте уточняющий вопрос; '
                        'не подменяйте результат инструментов своим ответом.'})
                    continue
            return msg.get("content") or "Модель не предоставила итоговый ответ."

        executed = False
        for call in calls:
            name = call["function"]["name"]
            key = _call_key(call)
            cache_key = (key, context_version)
            if name not in allowed:
                result = {"role": "tool", "tool_call_id": call["id"],
                          "content": f"Инструмент {name} недоступен в этом запуске."}
            elif cache_key in cached_results:
                # При неизменном контексте возвращаем результат, а не ошибку повтора.
                previous_result, previous_function = cached_results[cache_key]
                call['function'] = dict(previous_function)
                result = {**previous_result, 'tool_call_id': call['id']}
            else:
                result = execute_tool(call)
                executed = True
                # Другой вызов мог добавить расчёт, источник или решение о доступе.
                # Старый отказ draft_reply после этого нужно проверить заново.
                context_version += 1
                cached_results[(key, context_version)] = (dict(result), dict(call['function']))
            messages.append(result)
            budget = CURRENT_BUDGET.get()
            if budget:
                budget.record('tool', name=name,
                              result_bytes=len(result.get('content', '').encode('utf-8')))

        stalled_steps = 0 if executed else stalled_steps + 1
        if stalled_steps >= 2:
            return 'Обработка остановлена: модель повторяет одинаковые вызовы инструментов без новых данных.'

    return "Достигнут лимит шагов. Итоговый ответ не подготовлен; нужна проверка сотрудником."
