import json
from pathlib import Path
from typing import Optional

MEMORY = {}

MEMORY_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "memory"
    / "facts.json"
)


def save_facts(customer_unique_id, key, value):
    if customer_unique_id not in MEMORY:
        MEMORY[customer_unique_id] = {}

    MEMORY[customer_unique_id][key] = value


def get_facts(customer_unique_id) -> Optional[dict]:
    facts = MEMORY.get(customer_unique_id)
    return facts.copy() if facts is not None else None


def delete_fact(customer_unique_id, key):
    if customer_unique_id not in MEMORY:
        return

    if key not in MEMORY[customer_unique_id]:
        return

    del MEMORY[customer_unique_id][key]


def delete_all(customer_unique_id):
    if customer_unique_id in MEMORY:
        del MEMORY[customer_unique_id]


def save_memory():
    MEMORY_PATH.parent.mkdir(parents=True, exist_ok=True)

    with MEMORY_PATH.open("w", encoding="utf-8") as file:
        json.dump(MEMORY, file, ensure_ascii=False, indent=2)


def load_memory():
    """Восстанавливает словарь из файла; при первом запуске файла может не быть."""
    if not MEMORY_PATH.exists():
        MEMORY.clear()
        return

    with MEMORY_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict) or any(
        not isinstance(facts, dict) for facts in data.values()
    ):
        raise ValueError("Неверный формат памяти: ожидается словарь карточек клиентов.")

    MEMORY.clear()
    MEMORY.update(data)


# if __name__ == "__main__":
#     load_memory()
#     delete_fact("client-123", "preferred_language")
#     save_memory()
#     print(get_facts("client-123"))
