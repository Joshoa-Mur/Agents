import json

from project.tools_registry import TOOLS, register, run_tool
from project.skills.calc_refund import CalcRefundArgs, calc_refund
from project.skills.find_order import (
    CheckOrderStatus,
    FindOrderArgs,
    check_order_status,
    find_order,
)
from project.skills.escalate import EscalateArgs, escalate
from project.skills.draft_reply import DraftReplyArgs, draft_reply
from project.skills.knowledge_base import KnowledgeBaseArgs, knowledge_base


register(
    knowledge_base,
    KnowledgeBaseArgs,
    "Находит правила магазина с текстом и источниками. Используй для вопросов о политике "
    "возврата, компенсации и эскалации. Верни ответ только при наличии подтверждения "
    "в тексте; близость вектора не является доказательством. Не считает деньги и не ищет заказы.",
)


register(
    find_order,
    FindOrderArgs,
    "Находит заказ по order_id или заказы клиента по email. "
    "Используй для поиска заказа и его идентификатора. "
    "Не рассчитывает возврат и не изменяет заказ.",
)

register(
    check_order_status,
    CheckOrderStatus,
    "Показывает статус и дату покупки для указанного заказа или последних "
    "пяти заказов клиента. Нужен order_id или email; можно фильтровать по статусу. "
    "Не рассчитывает опоздание и сумму возврата.",
)


register(
    calc_refund,
    CalcRefundArgs,
    "Рассчитывает возврат товара и компенсацию доставки по правилам магазина. "
    "Не перечисляет деньги. Не применяется при браке или повреждении товара.",
)


register(
    escalate,
    EscalateArgs,
    "Готовит обращение для сотрудника с причиной и фактами из БД. "
    "Используй при браке, повреждении, неверном товаре, неясных позициях возврата, "
    "споре доставки, неизвестном списании денег или сумме свыше 400 BRL. "
    "Не отправляет обращение сотруднику и не перечисляет деньги.",
)

register(
    draft_reply,
    DraftReplyArgs,
    "Формирует черновик ответа клиенту: статус заказа, результат расчёта возврата, "
    "необходимость проверки сотрудником или уточняющий вопрос. "
    "Поддерживает ru/en и brief/detailed; пояснение и вопрос должны быть на выбранном языке. "
    "Передавай подтверждённые факты и результаты предыдущих инструментов. "
    "Не ищет данные в БД, не пересчитывает возврат и не отправляет письмо. "
    "Не передавай внутренние заметки и подозрения в текст для клиента.",
)


if __name__ == "__main__":
    schemas = [tool["schema"] for tool in TOOLS.values()]
    print(json.dumps(schemas, ensure_ascii=False, indent=2))
