import json
import os
import tempfile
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
    """Пишет во временный файл и заменяет старый только после успешной записи."""
    MEMORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=MEMORY_PATH.parent,
            prefix="facts-", suffix=".tmp", delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(MEMORY, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, MEMORY_PATH)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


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

    

