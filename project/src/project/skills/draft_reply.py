"""Шаблонные черновики писем. Не отправляют email и не выполняют действия."""

from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field


class DraftReplyArgs(BaseModel):
    """Факты передаются агентом из результатов скиллов, а не придумываются."""

    reply_type: Literal["order_status", "refund", "escalation", "clarification"] = Field(
        description="Тип ответа: статус заказа, расчёт возврата, проверка человеком или уточнение."
    )
    order_id: Optional[str] = Field(
        default=None, description="Идентификатор найденного заказа, если известен."
    )
    request_date: date = Field(
        description="Дата письма клиента; используется вместо текущей даты."
    )
    order_status: Optional[Literal[
        "created", "approved", "invoiced", "processing", "shipped",
        "delivered", "canceled", "unavailable",
    ]] = Field(default=None, description="Подтверждённый статус заказа из БД.")
    delivered_date: Optional[date] = Field(
        default=None, description="Фактическая дата доставки из БД."
    )
    estimated_delivery_date: Optional[date] = Field(
        default=None, description="Обещанная дата доставки из БД."
    )
    refund_amount: Optional[Decimal] = Field(
        default=None, ge=0, max_digits=18, decimal_places=2,
        description="Итоговая рассчитанная сумма в BRL из calc_refund; не сумма платежа."
    )
    refund_status: Optional[Literal[
        "calculated", "needs_approval", "needs_escalation", "not_calculated",
    ]] = Field(default=None, description="Статус результата calc_refund.")
    explanation: Optional[str] = Field(
        default=None, min_length=1,
        description=(
            "Объяснение для клиента на русском по результатам скиллов: "
            "основание расчёта, отказа или проверки. Без внутренних заметок "
            "о мошенничестве, технических ошибок и персональных данных других клиентов."
        )
    )
    clarification_question: Optional[str] = Field(
        default=None, min_length=1,
        description="Конкретный вопрос клиенту, если для продолжения не хватает данных."
    )


def draft_reply(args: DraftReplyArgs) -> str:
    """Форматирует переданные факты; не проверяет их в БД и не вызывает LLM."""
    if args.delivered_date and args.delivered_date > args.request_date:
        return "Нельзя подготовить черновик: дата доставки позже даты обращения."
    if args.delivered_date and args.order_status not in (None, "delivered"):
        return "Нельзя подготовить черновик: статус противоречит фактической дате доставки."

    statuses = {
        "created": "создан",
        "approved": "подтверждён",
        "invoiced": "выставлен счёт",
        "processing": "обрабатывается",
        "shipped": "передан в доставку",
        "delivered": "доставлен",
        "canceled": "отменён",
        "unavailable": "недоступен к выполнению",
    }
    lines = ["Здравствуйте!", ""]
    if args.order_id:
        lines.append(f"По вашему заказу {args.order_id}:")

    if args.reply_type == "order_status":
        if args.order_status is None:
            return "Нельзя подготовить черновик: отсутствует подтверждённый статус заказа."
        lines.append(f"Статус заказа — {statuses[args.order_status]}.")
        if args.delivered_date:
            lines.append(f"Фактическая дата доставки: {args.delivered_date:%d.%m.%Y}.")
        if args.estimated_delivery_date:
            lines.append(f"Обещанная дата доставки: {args.estimated_delivery_date:%d.%m.%Y}.")
        if args.order_status == "delivered":
            if not args.delivered_date:
                lines.append("Фактическая дата доставки в доступных данных не указана.")
            elif args.estimated_delivery_date:
                delay = (args.delivered_date - args.estimated_delivery_date).days
                if delay > 0:
                    lines.append(f"По данным заказа доставка опоздала на {delay} дн.")
        elif args.order_status in ("canceled", "unavailable"):
            lines.append("Нужна проверка сотрудником, в том числе факта списания денег.")
        elif args.estimated_delivery_date and args.request_date > args.estimated_delivery_date:
            lines.append("Обещанная дата уже прошла. Ситуация требует проверки сотрудником.")
        if args.explanation:
            lines.append(args.explanation)

    elif args.reply_type == "refund":
        if args.refund_status is None or not args.explanation:
            return "Нельзя подготовить черновик: нужны статус расчёта и объяснение для клиента."
        status = args.refund_status
        if status in ("calculated", "needs_approval") and args.refund_amount is None:
            return "Нельзя подготовить черновик: отсутствует рассчитанная сумма возврата."
        if status == "not_calculated" and args.refund_amount not in (None, Decimal("0")):
            return "Нельзя подготовить черновик: сумма противоречит отсутствию расчёта."
        # Даже при ошибке агента крупную сумму нельзя представить как согласованную.
        if args.refund_amount is not None and args.refund_amount > Decimal("400"):
            status = "needs_approval"
        lines.append(args.explanation)
        if args.refund_amount is not None and status != "not_calculated":
            lines.append(f"Рассчитанная сумма: {args.refund_amount:.2f} BRL.")
        if status == "needs_approval":
            lines.append("Сумма требует согласования сотрудником. Возврат пока не одобрен.")
        elif status == "needs_escalation":
            lines.append("Расчёт требует проверки сотрудником; указанная сумма может быть неполной.")
        elif status == "not_calculated":
            lines.append("Сумма к возврату по этому обращению не рассчитана.")
        else:
            lines.append("Это предварительный расчёт, а не подтверждение перечисления денег.")

    elif args.reply_type == "escalation":
        if not args.explanation:
            return "Нельзя подготовить черновик: нужна причина проверки для клиента."
        lines.extend([
            args.explanation,
            "Для решения вашего вопроса требуется проверка сотрудником поддержки.",
        ])
        if args.refund_amount is not None:
            lines.append(
                f"Рассчитанная сумма для проверки: {args.refund_amount:.2f} BRL. "
                "Она пока не согласована."
            )

    else:
        if not args.clarification_question:
            return "Нельзя подготовить черновик: отсутствует вопрос для уточнения."
        lines.append(args.clarification_question)

    lines.extend(["", "С уважением,", "Служба поддержки Olist"])
    return "Тема: Обращение по заказу\n\n" + "\n".join(lines)
