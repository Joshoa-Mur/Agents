from datetime import date, datetime, timezone
from pathlib import Path
import json
import os
import tempfile

EPISODES_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "memory"
    / "episodes.jsonl"
)


def append_episode(
    customer_unique_id: str,
    session_id: str,
    request_date: date,
    order_id: str | None,
    summary: str,
    outcome: str,
):
    data = {
        "customer_unique_id": customer_unique_id,
        "session_id": session_id,
        "request_date": request_date.isoformat(),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "order_id": order_id,
        "summary": summary,
        "outcome": outcome,
    }

    EPISODES_PATH.parent.mkdir(parents=True, exist_ok=True)

    with EPISODES_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps(data, ensure_ascii=False) + "\n")



def _read_rows():
    if not EPISODES_PATH.exists():
        return []
    rows = []
    with EPISODES_PATH.open(encoding='utf-8') as file:
        for line in file:
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get('customer_unique_id'), str):
                raise ValueError('Неверный формат журнала обращений.')
            rows.append(row)
    return rows


def get_episodes(customer_unique_id: str) -> list[dict]:
    """Читает только события текущего клиента. Не добавляет их в контекст LLM."""
    return [row for row in _read_rows() if row['customer_unique_id'] == customer_unique_id]


def delete_episodes(customer_unique_id: str) -> int:
    """Атомарно переписывает журнал без событий клиента, возвращает их число."""
    rows = _read_rows()
    remaining = [row for row in rows if row['customer_unique_id'] != customer_unique_id]
    removed = len(rows) - len(remaining)
    if not removed:
        return 0
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', dir=EPISODES_PATH.parent,
            prefix='episodes-', suffix='.tmp', delete=False,
        ) as file:
            temporary_path = Path(file.name)
            for row in remaining:
                file.write(json.dumps(row, ensure_ascii=False) + '\n')
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, EPISODES_PATH)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return removed
