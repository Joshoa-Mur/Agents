"""Проверки перед черновиком: сумма берётся из расчёта, согласование не пропускается."""
from decimal import Decimal, InvalidOperation
import re


class ResultChecks:
    def __init__(self):
        self.refunds = {}
        self.escalated = set()

    def before(self, name, args):
        """Проверяет черновик; дополняет order_id только из единственного расчёта."""
        if name != 'draft_reply':
            return None
        order_id = args.get('order_id')
        amount = args.get('refund_amount')
        if amount is not None or args.get('reply_type') == 'refund':
            if order_id is None:
                if len(self.refunds) == 1:
                    # Берём ID из контекста расчёта, а не угадываем его по сумме.
                    order_id = next(iter(self.refunds))
                    args['order_id'] = order_id
                elif self.refunds:
                    return ('В draft_reply не указан order_id. Есть несколько расчётов: '
                            + ', '.join(sorted(self.refunds))
                            + '. Укажите нужный заказ в черновике; повторный calc_refund не нужен.')
                else:
                    return ('В draft_reply не указан order_id и нет проверенного расчёта. '
                            'Выполните calc_refund для заказа, затем подготовьте черновик.')
            calculation = self.refunds.get(order_id)
            if calculation is None:
                return 'Сначала выполните calc_refund для этого заказа; сумму нельзя придумывать.'
            expected, status = calculation
            try:
                if amount is not None and Decimal(str(amount)) != expected:
                    return f'Сумма не совпадает с calc_refund. Подтверждённая сумма: {expected:.2f} BRL.'
            except InvalidOperation:
                return 'Некорректная сумма возврата.'
            if args.get('reply_type') == 'refund' and args.get('refund_status') != status:
                return f'Передайте подтверждённый статус расчёта: {status}.'
            if status in ('needs_approval', 'needs_escalation') and order_id not in self.escalated:
                return 'Сначала подготовьте escalate по этому заказу. Согласование выполняет человек.'
        for key in ('explanation', 'clarification_question'):
            text = str(args.get(key) or '')
            # Отсекаем явные утверждения об исполнении. Отправки в проекте вообще нет.
            if re.search(r'(?<!не )(?<!не были )\b(деньги перечислены|письмо отправлено|возврат одобрен)\b', text, re.I):
                return 'Нельзя утверждать отправку, перечисление или одобрение: доступны только черновики.'
            if re.search(r'(?<!не )\b(?:оформлено и передано|передан в поддержку|мы подали обращение)', text, re.I):
                return 'Обращение только подготовлено; сотруднику оно ещё не отправлено. Исправьте пояснение.'
        return None

    def after(self, name, args, content):
        if name == 'calc_refund':
            self.refunds.pop(args.get('order_id'), None)
            self.escalated.discard(args.get('order_id'))
            amount = re.search(r'Итого по рассчитанным компонентам: ([0-9]+\.[0-9]{2}) BRL', content)
            status = re.search(r'Статус расчёта: (\w+)\.', content)
            if amount and status:
                self.refunds[args.get('order_id')] = (Decimal(amount[1]), status[1])
        elif name == 'escalate' and 'Статус: prepared.' in content:
            order_id = args.get('order_id')
            calculation = self.refunds.get(order_id)
            if not calculation or calculation[1] != 'needs_approval' or args.get('reason') == 'refund_approval':
                self.escalated.add(order_id)
