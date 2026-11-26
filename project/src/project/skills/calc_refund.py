from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Optional

import duckdb
from pydantic import BaseModel, Field


def get_project_root() -> Path:
    """Возвращает корень проекта независимо от текущей папки запуска."""
    return Path(__file__).resolve().parents[3]


DB_PATH = get_project_root() / "olist.db"


class CalcRefundArgs(BaseModel):
    order_id: str = Field(
        description="Идентификатор заказа для расчёта возврата."
    )
    request_date: date = Field(
        description="Дата письма клиента, относительно которой проверяется срок возврата."
    )
    return_product: bool = Field(
        description="Запрашивает ли клиент возврат товара по причине отказа от покупки (R1)."
    )
    return_freight: bool = Field(
        description="Запрашивает ли клиент компенсацию доставки за опоздание (R2)."
    )
    order_item_ids: Optional[list[int]] = Field(
        default=None,
        description="Номера возвращаемых позиций заказа; None, если клиент их не указал."
    )


def calc_refund(args: CalcRefundArgs) -> str:
    """Рассчитывает возврат по R1–R4 и R6; деньги не перечисляет."""
    if not args.return_product and not args.return_freight:
        return "Укажите, что требуется: возврат товара, компенсация доставки или оба действия."

    con = None
    try:
        con = duckdb.connect(str(DB_PATH), read_only=True)
        result = con.execute(
            """
            SELECT order_status, order_delivered_customer_date,
                   order_estimated_delivery_date
            FROM olist_orders
            WHERE order_id = ?
            """,
            [args.order_id],
        ).fetchone()
        if result is None:
            return "Заказ не найден."

        status, delivered_time, estimated_time = result
        if status != "delivered":
            message = f"R4: расчёт невозможен, статус заказа — {status}."
            if status in ("canceled", "unavailable"):
                return message + " Нужна эскалация: неизвестно, списаны ли деньги."
            if estimated_time is not None and args.request_date > estimated_time.date():
                return (
                    message
                    + f" Обещанная дата: {estimated_time.date():%d.%m.%Y}."
                    + " Нужна эскалация: обещанная дата уже прошла."
                )
            return message

        if delivered_time is None:
            return "Нужна эскалация: отсутствует фактическая дата доставки."
        days_since_delivery = (args.request_date - delivered_time.date()).days
        if days_since_delivery < 0:
            return "Некорректная дата обращения: она раньше фактической доставки."

        # DECIMAL в SQL сохраняет денежные значения для дальнейшего расчёта.
        items = con.execute(
            """
            SELECT order_item_id,
                   CAST(freight_value AS DECIMAL(18, 2)),
                   CAST(price AS DECIMAL(18, 2))
            FROM olist_order_items
            WHERE order_id = ?
            ORDER BY order_item_id
            """,
            [args.order_id],
        ).fetchall()
        if not items:
            return "Нужна эскалация: позиции заказа не найдены."

        product_refund = Decimal("0.00")
        freight_refund = Decimal("0.00")
        messages = []
        applied_rules = []
        needs_escalation = False

        # R1 и R2 независимы: отказ по одному правилу не отменяет другое.
        if args.return_product:
            if days_since_delivery > 7:
                messages.append(
                    f"R1: отказ в возврате товара — прошло {days_since_delivery} дней из 7."
                )
            else:
                selected_items = []
                if args.order_item_ids is None:
                    if len(items) > 1:
                        needs_escalation = True
                        messages.append(
                            "R6: нужна эскалация — в заказе несколько позиций, "
                            "клиент не указал, какие возвращает."
                        )
                    else:
                        selected_items = items
                elif not args.order_item_ids:
                    needs_escalation = True
                    messages.append("R6: ошибка входа — список возвращаемых позиций пуст.")
                else:
                    available_ids = {item[0] for item in items}
                    requested_ids = set(args.order_item_ids)
                    missing_ids = requested_ids - available_ids
                    if missing_ids:
                        needs_escalation = True
                        messages.append(
                            f"R6: ошибка входа — позиции {sorted(missing_ids)} "
                            "не найдены в этом заказе. Возврат товаров не рассчитан."
                        )
                    else:
                        selected_items = [
                            item for item in items if item[0] in requested_ids
                        ]

                if selected_items:
                    if any(item[2] is None or item[2] < 0 for item in selected_items):
                        needs_escalation = True
                        messages.append("R1: нужна эскалация — некорректные цены товаров.")
                    else:
                        product_refund = sum(
                            (item[2] for item in selected_items), Decimal("0.00")
                        )
                        applied_rules.append("R1")
                        messages.append(
                            f"R1: позиции {[item[0] for item in selected_items]}, "
                            f"возврат за товары {product_refund:.2f} BRL."
                        )

        if args.return_freight:
            if estimated_time is None:
                needs_escalation = True
                messages.append("R2: нужна эскалация — отсутствует обещанная дата доставки.")
            else:
                delay_days = (delivered_time.date() - estimated_time.date()).days
                if delay_days <= 0:
                    messages.append("R2: отказ в компенсации — заказ доставлен в срок.")
                elif any(item[1] is None or item[1] < 0 for item in items):
                    needs_escalation = True
                    messages.append("R2: нужна эскалация — некорректная стоимость доставки.")
                else:
                    freight_refund = sum(
                        (item[1] for item in items), Decimal("0.00")
                    )
                    applied_rules.append("R2")
                    messages.append(
                        f"R2: опоздание {delay_days} дн., компенсация доставки "
                        f"по всему заказу {freight_refund:.2f} BRL."
                    )

        total = product_refund + freight_refund
        if total > Decimal("400.00"):
            result_status = "needs_approval"
            messages.append("R3: сумма больше 400 BRL — нужна эскалация для согласования.")
        elif needs_escalation:
            result_status = "needs_escalation"
        elif applied_rules:
            result_status = "calculated"
        else:
            result_status = "not_calculated"

        return "\n".join([
            f"Заказ: {args.order_id}",
            *messages,
            f"Итого по рассчитанным компонентам: {total:.2f} BRL.",
            f"Статус расчёта: {result_status}.",
            "Это расчёт, перечисление денег не выполнялось.",
        ])
    except (duckdb.Error, OSError) as error:
        return f"Не удалось рассчитать возврат: ошибка БД ({type(error).__name__})."
    finally:
        if con is not None:
            con.close()


if __name__ == "__main__":
    args = CalcRefundArgs(
        order_id="e481f51cbdc54678b7cc49136f2d6af7",
        request_date="2017-10-11",
        return_product=True,
        return_freight=False,
        order_item_ids=None,
    )
    print(calc_refund(args))
