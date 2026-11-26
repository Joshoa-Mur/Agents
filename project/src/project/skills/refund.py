"""Скилл calc_refund: расчёт возврата по правилам rules/refund.md.

Устройство:
- compute_refund — чистая функция: на входе данные заказа, на выходе RefundResult.
  БД не трогает, поэтому тестируется таблицей примеров из rules/refund.md.
- calc_refund — обёртка-скилл: достаёт заказ из DuckDB, вызывает compute_refund
  и превращает результат в текст для модели.
"""
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field

REFUND_WINDOW_DAYS = 7      # R1
APPROVAL_LIMIT = 400.0      # R3, BRL

@dataclass
class OrderItem:
    order_item_id: int
    price: float
    freight_value: float


@dataclass
class OrderFacts:
    order_id: str
    status: str
    delivered_date: Optional[date]
    estimated_date: Optional[date]
    items: list[OrderItem]


@dataclass
class RefundResult:
    eligible: bool
    amount: float = 0.0
    breakdown: dict[str, float] = field(default_factory=dict)  # {"items": 100.0, "freight": 15.0}
    rules: list[str] = field(default_factory=list)             # ["R1", "R2"]
    needs_approval: bool = False                               # R3
    reason: str = ""                                           # человеку понятная причина / отказ


def compute_refund(
    order: OrderFacts,
    reason: Literal["changed_mind", "late_delivery"],
    request_date: date,
    item_ids: Optional[list[int]] = None,
    return_items: bool = True,
) -> RefundResult:
    """Считает возврат по правилам R1–R4, R6.

    reason="changed_mind"  → R1 (return_items игнорируется, товар всегда возвращается)
    reason="late_delivery" → R2; если return_items=True, ещё и R1 по позициям
    item_ids=None и в заказе 1 позиция → берём её; больше одной позиции → R6, отказ с причиной.
    """
    raise NotImplementedError


# ---------- скилл ----------

class CalcRefundArgs(BaseModel):
    """Рассчитать сумму возврата или компенсации по правилам магазина.
    Звать ТОЛЬКО для причин «передумал/не подошёл» и «опоздание доставки».
    Брак, повреждение, не тот товар, не пришёл → не звать, использовать escalate.
    """
    order_id: str = Field(description="Идентификатор заказа (order_id), найденный через find_order.")
    reason: Literal["changed_mind", "late_delivery"] = Field(
        description="changed_mind — клиент передумал или товар не подошёл; "
                    "late_delivery — клиент жалуется, что заказ доставили позже обещанного."
    )
    request_date: date = Field(description="Дата письма клиента (YYYY-MM-DD), от неё считаются сроки.")
    item_ids: Optional[list[int]] = Field(
        default=None,
        description="Номера позиций (order_item_id), которые клиент возвращает. "
                    "Не указывать, если в заказе одна позиция.",
    )
    return_items: bool = Field(
        default=False,
        description="Только для late_delivery: True, если клиент кроме компенсации хочет вернуть товар.",
    )


def load_order_facts(order_id: str, db_path=None) -> Optional[OrderFacts]:
    """Достаёт заказ и его позиции из DuckDB. None, если заказа нет."""
    raise NotImplementedError


def calc_refund(args: CalcRefundArgs, db_path=None) -> str:
    """Скилл: загрузить заказ → compute_refund → текст для модели.
    Заказ не найден / ошибка БД → вернуть текст ошибки, не падать.
    """
    raise NotImplementedError
