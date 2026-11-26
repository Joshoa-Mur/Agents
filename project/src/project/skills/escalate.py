from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal, Optional

import duckdb
from pydantic import BaseModel, Field

def get_project_root() -> Path:
    """Возвращает корень проекта независимо от текущей папки запуска."""
    return Path(__file__).resolve().parents[3]


DB_PATH = get_project_root() / "olist.db"

class EscalateArgs(BaseModel):

    order_id: Optional[str] = Field(
        default=None,
        description="Идентификатор заказа, если известен."
    )

    reason: Literal[
        "damaged_product",
        "wrong_product",
        "refund_approval",
        "unclear_items",
        "delivery_issue",
        "payment_uncertain",
    ] = Field(
        description=(
            "Причина передачи сотруднику: damaged_product — брак или повреждение; "
            "wrong_product — не тот товар; refund_approval — согласование суммы; "
            "unclear_items — неясны возвращаемые позиции; delivery_issue — проблема "
            "с доставкой; payment_uncertain — неизвестно, списаны ли деньги."
        )
    )

    description : str = Field(
        description = "Краткое описание обращения"
    )

    request_date : date = Field(
        description = "Дата обращения"
    )

    order_item_ids: Optional[list[int]] = Field(
        default=None,
        description="Номера позиций заказа, которых касается обращение, если известны."
    )

    refund_amount: Optional[Decimal] = Field(
        default=None,
        ge=0,
        description="Рассчитанная сумма возврата в BRL, если известна."
    )


def escalate(args: EscalateArgs) -> str:
    """Готовит обращение с фактами из БД; не отправляет его сотруднику."""
    reasons = {
        "damaged_product": "Брак или повреждение товара",
        "wrong_product": "Клиент получил не тот товар",
        "refund_approval": "Согласование суммы возврата свыше 400 BRL",
        "unclear_items": "Не указано, какие позиции заказа нужно вернуть",
        "delivery_issue": "Проблема с доставкой или спор о получении заказа",
        "payment_uncertain": "Неизвестно, были ли списаны деньги",
    }
    lines = [
        "Обращение подготовлено для сотрудника поддержки.",
        f"Причина: {reasons[args.reason]}",
        f"Описание клиента / агента: {args.description}",
        f"Дата обращения: {args.request_date:%d.%m.%Y}",
    ]

    if args.order_item_ids is not None:
        item_ids = ", ".join(str(item_id) for item_id in args.order_item_ids)
        lines.append(f"Заявленные позиции: {item_ids or 'пустой список'}")

    if args.refund_amount is not None:
        lines.append(
            f"Переданная рассчитанная сумма: {args.refund_amount:.2f} BRL "
            "(в этом скилле не пересчитывается)."
        )
    if args.reason == "refund_approval" and (
        args.refund_amount is None or args.refund_amount <= Decimal("400.00")
    ):
        lines.append(
            "Требует проверки: для R3 нужна рассчитанная сумма больше 400 BRL."
        )

    if not args.order_id:
        lines.append("Номер заказа не указан; факты из БД не получены.")
    else:
        lines.append(f"Заказ: {args.order_id}")
        con = None
        try:
            con = duckdb.connect(str(DB_PATH), read_only=True)
            order = con.execute(
                """
                SELECT order_status, order_purchase_timestamp,
                       order_delivered_customer_date, order_estimated_delivery_date
                FROM olist_orders
                WHERE order_id = ?
                """,
                [args.order_id],
            ).fetchone()
            if order is None:
                lines.append("Заказ не найден в БД; требуется уточнить номер.")
            else:
                status, purchased, delivered, estimated = order
                lines.append("Факты из БД:")
                lines.append(f"Статус заказа: {status}")
                for label, value in (
                    ("Дата покупки", purchased),
                    ("Фактическая доставка", delivered),
                    ("Обещанная доставка", estimated),
                ):
                    formatted = value.strftime("%d.%m.%Y") if value else "нет данных"
                    lines.append(f"{label}: {formatted}")

                items = con.execute(
                    """
                    SELECT order_item_id, product_id,
                           CAST(price AS DECIMAL(18, 2)),
                           CAST(freight_value AS DECIMAL(18, 2))
                    FROM olist_order_items
                    WHERE order_id = ?
                    ORDER BY order_item_id
                    """,
                    [args.order_id],
                ).fetchall()
                lines.append("Все позиции заказа:")
                if not items:
                    lines.append("Позиции в БД не найдены.")
                for item_id, product_id, price, freight in items:
                    price_text = f"{price:.2f} BRL" if price is not None else "нет данных"
                    freight_text = f"{freight:.2f} BRL" if freight is not None else "нет данных"
                    lines.append(
                        f"Позиция {item_id}: product_id={product_id}, "
                        f"цена {price_text}, доставка {freight_text}."
                    )

                if args.order_item_ids:
                    available_ids = {item[0] for item in items}
                    missing_ids = set(args.order_item_ids) - available_ids
                    if missing_ids:
                        lines.append(
                            f"Требует проверки: позиции {sorted(missing_ids)} "
                            "отсутствуют в этом заказе."
                        )

                if args.reason == "delivery_issue":
                    if status == "delivered":
                        lines.append(
                            "Если клиент сообщает о неполучении: возможный спор "
                            "доставки / мошенничество — гипотеза для проверки, не факт."
                        )
                    elif estimated and args.request_date > estimated.date():
                        lines.append("На дату обращения обещанная дата доставки прошла.")
                if status in ("canceled", "unavailable"):
                    lines.append("Списание денег неизвестно; требуется проверка сотрудником.")
        except (duckdb.Error, OSError) as error:
            lines.append(
                f"Не удалось получить факты из БД ({type(error).__name__}); "
                "обращение подготовлено по переданным данным."
            )
        finally:
            if con is not None:
                con.close()

    lines.append("Статус: prepared. Обращение не отправлено, деньги не перечислены.")
    return "\n".join(lines)
