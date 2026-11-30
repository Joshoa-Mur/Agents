from project.agent_loop import agent_loop, ledger
from project.prompts import SUPPORT_SYSTEM_PROMPT

messages = [
    {
        "role": "system",
        "content": SUPPORT_SYSTEM_PROMPT,
    },
    {
        "role": "user",
        "content": (
            "Дата обращения: 2017-10-11. "
            "Хочу вернуть заказ e481f51cbdc54678b7cc49136f2d6af7: "
            "товар не подошёл. Вернуть хочу единственный товар. "
            "Компенсацию доставки не запрашиваю."
        ),
    },
]

ledger.calls.clear()

answer = agent_loop(
    messages,
    model="openai/gpt-4o-mini",
    max_steps=8,
)

print(answer)
print("\nВызовов модели:", len(ledger.calls))
print("Стоимость:", ledger.total)

print("\nВызванные инструменты:")
for message in messages:
    for call in message.get("tool_calls") or []:
        print(call["function"]["name"])
