"""Шаблонные черновики писем. Не отправляют email и не выполняют действия."""

from datetime import date
from decimal import Decimal
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field


DRAFT_PREFIXES = ("Тема: Обращение по заказу\n", "Subject: Order inquiry\n")


class SourceReference(BaseModel):
    document: str = Field(min_length=1, description="Имя документа из найденного фрагмента knowledge_base.")
    section: str = Field(min_length=1, description="Раздел, подтверждающий ответ, из результата поиска.")
    version: str = Field(min_length=1, description="Версия документа из результата knowledge_base.")


class DraftReplyArgs(BaseModel):
    """Факты передаются агентом из результатов скиллов, а не придумываются."""

    reply_type: Literal["order_status", "refund", "escalation", "clarification", "knowledge", "knowledge_refusal", "access_denied"] = Field(
        description="Тип ответа: статус, возврат, эскалация, уточнение, ответ по правилам (knowledge), отсутствие опоры (knowledge_refusal) или подтверждённый кодом запрет доступа (access_denied)."
    )
    sources: list[SourceReference] = Field(default_factory=list,
        description="Источники из knowledge_base; обязательны для knowledge. Для knowledge_refusal оставить пустыми.")
    language: Literal["ru", "en"] = Field(
        default="ru", description="Язык шаблона и пояснений: ru или en; в поддержке задаётся сохранённым предпочтением клиента."
    )
    reply_style: Literal["brief", "detailed"] = Field(
        default="detailed", description="Краткий или подробный формат. Суммы, причины отказа и согласование сохраняются в обоих."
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
            "Объяснение для клиента на выбранном языке language по результатам скиллов: "
            "основание расчёта, отказа или проверки. Без внутренних заметок "
            "о мошенничестве, технических ошибок и персональных данных других клиентов."
        )
    )
    clarification_question: Optional[str] = Field(
        default=None, min_length=1,
        description="Конкретный вопрос клиенту на выбранном языке language, если не хватает данных."
    )


def draft_reply(args: DraftReplyArgs) -> str:
    """Форматирует факты на ru/en; brief убирает оформление, но не условия решения."""
    english = args.language == "en"
    def tr(ru, en):
        return en if english else ru
    def error(ru, en):
        return tr("Нельзя подготовить черновик: " + ru, "Cannot prepare draft: " + en)
    def formatted(value):
        return value.isoformat() if english else value.strftime("%d.%m.%Y")

    if args.delivered_date and args.delivered_date > args.request_date:
        return error("дата доставки позже даты обращения.", "delivery is later than the request date.")
    if args.delivered_date and args.order_status not in (None, "delivered"):
        return error("статус противоречит фактической дате доставки.", "status contradicts the delivery date.")
    if english and any(re.search(r"[А-Яа-яЁё]", value or "") for value in (
        args.explanation, args.clarification_question,
    )):
        return error("переведите пояснение и вопрос на английский.", "provide the explanation and question in English.")

    statuses = {
        "created": tr("создан", "created"),
        "approved": tr("подтверждён", "approved"),
        "invoiced": tr("выставлен счёт", "invoiced"),
        "processing": tr("обрабатывается", "processing"),
        "shipped": tr("передан в доставку", "shipped"),
        "delivered": tr("доставлен", "delivered"),
        "canceled": tr("отменён", "cancelled"),
        "unavailable": tr("недоступен к выполнению", "unavailable"),
    }
    lines = [] if args.reply_style == "brief" else [tr("Здравствуйте!", "Hello!"), ""]
    if args.order_id:
        lines.append(tr(f"По вашему заказу {args.order_id}:", f"Regarding your order {args.order_id}:"))

    if args.reply_type == "order_status":
        if args.order_status is None:
            return error("отсутствует подтверждённый статус заказа.", "a verified order status is required.")
        lines.append(tr(f"Статус заказа — {statuses[args.order_status]}.", f"Order status: {statuses[args.order_status]}."))
        if args.delivered_date:
            lines.append(tr("Фактическая дата доставки: ", "Actual delivery date: ") + formatted(args.delivered_date) + ".")
        if args.estimated_delivery_date:
            lines.append(tr("Обещанная дата доставки: ", "Estimated delivery date: ") + formatted(args.estimated_delivery_date) + ".")
        if args.order_status == "delivered":
            if not args.delivered_date:
                lines.append(tr("Фактическая дата доставки в доступных данных не указана.", "The actual delivery date is not available."))
            elif args.estimated_delivery_date:
                delay = (args.delivered_date - args.estimated_delivery_date).days
                if delay > 0:
                    lines.append(tr(f"По данным заказа доставка опоздала на {delay} дн.", f"Delivery was {delay} calendar day(s) late."))
        elif args.order_status in ("canceled", "unavailable"):
            lines.append(tr("Нужна проверка сотрудником, в том числе факта списания денег.", "A staff member must verify the order and whether payment was collected."))
        elif args.estimated_delivery_date and args.request_date > args.estimated_delivery_date:
            lines.append(tr("Обещанная дата уже прошла. Ситуация требует проверки сотрудником.", "The estimated date has passed. Staff review is required."))
        if args.explanation:
            lines.append(args.explanation)

    elif args.reply_type == "refund":
        if args.refund_status is None or not args.explanation:
            return error("нужны статус расчёта и объяснение для клиента.", "the calculation status and an explanation are required.")
        status = args.refund_status
        if status in ("calculated", "needs_approval") and args.refund_amount is None:
            return error("отсутствует рассчитанная сумма возврата.", "the calculated refund amount is missing.")
        if status == "not_calculated" and args.refund_amount not in (None, Decimal("0")):
            return error("сумма противоречит отсутствию расчёта.", "the amount contradicts the absence of a calculation.")
        if args.refund_amount is not None and args.refund_amount > Decimal("400"):
            status = "needs_approval"
        lines.append(args.explanation)
        if args.refund_amount is not None and status != "not_calculated":
            lines.append(tr(f"Рассчитанная сумма: {args.refund_amount:.2f} BRL.", f"Calculated amount: {args.refund_amount:.2f} BRL."))
        if status == "needs_approval":
            lines.append(tr("Сумма требует согласования сотрудником. Возврат пока не одобрен.", "Staff approval is required. The refund has not been approved."))
        elif status == "needs_escalation":
            lines.append(tr("Расчёт требует проверки сотрудником; указанная сумма может быть неполной.", "Staff review is required; this amount may be incomplete."))
        elif status == "not_calculated":
            lines.append(tr("Сумма к возврату по этому обращению не рассчитана.", "No refund amount has been calculated for this request."))
        else:
            lines.append(tr("Это предварительный расчёт, а не подтверждение перечисления денег.", "This is a preliminary calculation, not confirmation of a payment."))

    elif args.reply_type == "escalation":
        if not args.explanation:
            return error("нужна причина проверки для клиента.", "an explanation of the review is required.")
        lines.extend([args.explanation, tr("Для решения вашего вопроса требуется проверка сотрудником поддержки.", "A support staff member needs to review your request.")])
        if args.refund_amount is not None:
            lines.append(tr(
                f"Рассчитанная сумма для проверки: {args.refund_amount:.2f} BRL. Она пока не согласована.",
                f"Calculated amount for review: {args.refund_amount:.2f} BRL. It has not been approved.",
            ))
    elif args.reply_type == "knowledge":
        if not args.explanation or not args.sources:
            return error("для ответа по правилам нужны пояснение и источники.",
                         "a policy answer requires an explanation and sources.")
        lines.append(args.explanation)
    elif args.reply_type == 'access_denied':
        lines.append(tr(
            'Доступ к данным других клиентов запрещён. Я могу помочь только с вашими заказами.',
            'Access to other customers\' data is not allowed. I can only help with your own orders.',
        ))
    elif args.reply_type == "knowledge_refusal":
        # Не включаем свободное explanation: отказ не должен содержать выдуманный ответ.
        if args.sources:
            return error("при отсутствии опоры не указывайте источники ответа.",
                         "do not provide answer sources when evidence is missing.")
        lines.append(tr(
            "В доступных правилах магазина нет подтверждения ответа на этот вопрос. Требуется уточнение у сотрудника поддержки.",
            "The available store policies do not confirm an answer to this question. Please ask a support staff member for clarification.",
        ))
    else:
        if not args.clarification_question:
            return error("отсутствует вопрос для уточнения.", "a clarification question is required.")
        lines.append(args.clarification_question)

    for source in args.sources:
        lines.append(tr("Источник: ", "Source: ") + f"{source.document}, {source.section}, {source.version}.")
    if args.reply_style == "detailed":
        lines.extend(["", tr("С уважением,", "Kind regards,"), tr("Служба поддержки Olist", "Olist Support")])
    return tr("Тема: Обращение по заказу\n\n", "Subject: Order inquiry\n\n") + "\n".join(lines)
