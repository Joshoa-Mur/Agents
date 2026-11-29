from datetime import date, datetime, timezone
from pathlib import Path
import json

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



# if __name__ == "__main__":
#     append_episode(
#         customer_unique_id="client-123",
#         session_id="session-001",
#         request_date=date(2018, 1, 18),
#         order_id="order-001",
#         summary="Клиент хочет вернуть товар, который не подошёл.",
#         outcome=(
#             "Отказ по R1: после доставки прошло 8 дней. "
#             "Подготовлен черновик ответа."
#         ),
#     )

#     append_episode(
#         customer_unique_id="client-123",
#         session_id="session-002",
#         request_date=date(2018, 1, 20),
#         order_id="order-002",
#         summary="Клиент просит компенсацию за опоздание доставки.",
#         outcome=(
#             "Рассчитана компенсация доставки: 15.00 BRL. "
#             "Подготовлен черновик ответа."
#         ),
#     )