"""Связки реальных скиллов без LLM.

Тестовый переход между скиллами извлекает сумму и статус из текущего текстового
контракта calc_refund. Это не проверка выбора инструментов агентом или отправки.
"""
import re
from decimal import Decimal

from project.skills.calc_refund import CalcRefundArgs, calc_refund
from project.skills.draft_reply import DraftReplyArgs, draft_reply
from project.skills.escalate import EscalateArgs, escalate
from project.skills.find_order import FindOrderArgs, CheckOrderStatus, find_order, check_order_status


def calculation_fields(text):
    amount = re.search(r'^Итого по рассчитанным компонентам: ([0-9]+\.[0-9]{2}) BRL\.$', text, re.M)
    status = re.search(r'^Статус расчёта: ([a-z_]+)\.$', text, re.M)
    assert amount and status, text
    return dict(refund_amount=Decimal(amount[1]), refund_status=status[1])


def test_find_partial_refund_and_customer_reply(shop):
    shop.add_order('partial', items=((60, 10), (40, 5)))
    shop.add_order('foreign', unique_id='other', email='other@example.com')
    found = find_order(FindOrderArgs(customer_email='client@example.com'))
    # В тесте роль агента выполняет явный переход: проверяем найденный заказ.
    assert 'partial' in found and 'foreign' not in found
    result = calc_refund(CalcRefundArgs(order_id='partial', request_date='2018-01-13',
                                      return_product=True, return_freight=True, order_item_ids=[1]))
    fields = calculation_fields(result)
    assert fields == dict(refund_amount=Decimal('75.00'), refund_status='calculated')
    draft = draft_reply(DraftReplyArgs(reply_type='refund', order_id='partial',
                                      request_date='2018-01-13', **fields,
                                      explanation='Возврат первой позиции и компенсация доставки всего заказа.'))
    assert '75.00 BRL' in draft and 'partial' in draft
    assert 'предварительный расчёт' in draft
    assert 'foreign' not in draft and 'other@example.com' not in draft


def test_large_refund_escalation_and_reply(shop):
    shop.add_order('expensive', items=((450, 15),))
    result = calc_refund(CalcRefundArgs(order_id='expensive', request_date='2018-01-13',
                                      return_product=True, return_freight=False))
    fields = calculation_fields(result)
    assert fields['refund_status'] == 'needs_approval'
    ticket = escalate(EscalateArgs(order_id='expensive', reason='refund_approval',
                                  request_date='2018-01-13', description='Превышен лимит возврата.',
                                  refund_amount=fields['refund_amount']))
    assert '450.00 BRL' in ticket and 'product-expensive-1' in ticket
    assert 'prepared' in ticket
    draft = draft_reply(DraftReplyArgs(reply_type='refund', order_id='expensive',
                                      request_date='2018-01-13', **fields,
                                      explanation='Рассчитана стоимость возвращаемого товара.'))
    assert '450.00 BRL' in draft and 'пока не одобрен' in draft


def test_overdue_delivery_status_escalation_and_reply(shop):
    shop.add_order('overdue', status='shipped', delivered=None)
    status = check_order_status(CheckOrderStatus(order_id='overdue'))
    assert 'shipped' in status
    ticket = escalate(EscalateArgs(order_id='overdue', reason='delivery_issue',
                                  description='Клиент не получил заказ.', request_date='2018-01-13'))
    assert 'обещанная дата доставки прошла' in ticket
    # Текущий check_order_status не возвращает даты: берём подтверждённые факты из БД.
    facts = shop.order_facts('overdue')
    draft = draft_reply(DraftReplyArgs(reply_type='order_status', order_id='overdue',
                                      request_date='2018-01-13', **facts))
    assert 'передан в доставку' in draft and 'требует проверки' in draft
    assert 'доставлен.' not in draft
