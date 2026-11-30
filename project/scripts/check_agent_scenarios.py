"""Два платных проверочных прогона на реальных заказах Olist.

Запуск из корня: PYTHONPATH=src python scripts/check_agent_scenarios.py
"""
import argparse
import json

from project.agent_loop import agent_loop, ledger

from project.prompts import SUPPORT_SYSTEM_PROMPT

SYSTEM = SUPPORT_SYSTEM_PROMPT
SCENARIOS = [
    (
        "Возврат через 8 дней",
        "Дата обращения: 2017-10-18. Хочу вернуть заказ "
        "e481f51cbdc54678b7cc49136f2d6af7: товар не подошёл. "
        "Возвращаю единственный товар. Компенсацию доставки не запрашиваю.",
        "not_calculated",
    ),
    (
        "Возврат свыше 400 BRL",
        "Дата обращения: 2017-09-03. Хочу вернуть заказ "
        "85ca024d3c6ecdf9471558f7cb719c4b: товар не подошёл. "
        "Возвращаю единственный товар. Компенсацию доставки не запрашиваю.",
        "needs_approval",
    ),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=int, choices=(1, 2))
    selected = parser.parse_args().scenario
    failed = False
    for index, (title, letter, expected_status) in enumerate(SCENARIOS, 1):
        if selected is not None and index != selected:
            continue
        ledger.calls.clear()
        history = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": letter}]
        answer = agent_loop(history, model="openai/gpt-4o-mini", max_steps=8)
        names = []
        results = {}
        for message in history:
            for call in message.get("tool_calls") or []:
                names.append(call["function"]["name"])
                results[call["id"]] = call["function"]["name"]
        tool_results = {}
        for message in history:
            if message.get("role") == "tool":
                tool_results.setdefault(results[message["tool_call_id"]], []).append(message["content"])
        calculation = "\n".join(tool_results.get("calc_refund", []))
        checks = {
            "calc_refund вызван": "calc_refund" in names,
            "статус расчёта верный": f"Статус расчёта: {expected_status}." in calculation,
            "draft_reply вызван": "draft_reply" in names,
            "финал содержит готовое письмо": bool(tool_results.get("draft_reply")) and " ".join(answer.split()) == " ".join(tool_results["draft_reply"][-1].split()),
        }
        if expected_status == "needs_approval":
            checks["сумма 401.34 BRL"] = "Итого по рассчитанным компонентам: 401.34 BRL." in calculation
            checks["escalate вызван"] = "escalate" in names
            checks["эскалация подготовлена"] = any(
                "Статус: prepared." in result and "401.34 BRL" in result
                for result in tool_results.get("escalate", [])
            )
        else:
            checks["отказ через 8 дней"] = "прошло 8 дней из 7" in calculation
        print(f"\n=== {title} ===", flush=True)
        print(answer, flush=True)
        if tool_results.get("draft_reply") and not checks["финал содержит готовое письмо"]:
            print("Исходный черновик для сравнения:", tool_results["draft_reply"][-1], flush=True)
        print("Инструменты:", names, flush=True)
        print("Вызовов модели:", len(ledger.calls), "Стоимость:", ledger.total, flush=True)
        print("Проверки:", json.dumps(checks, ensure_ascii=False), flush=True)
        failed |= not all(checks.values())
        if not ledger.calls:
            break
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
