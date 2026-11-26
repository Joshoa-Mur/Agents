import pytest
from project.skills.draft_reply import DraftReplyArgs, draft_reply


def reply(**changes):
    return draft_reply(DraftReplyArgs(request_date='2018-01-13', **changes))


def test_delivery_status_and_dates():
    result = reply(reply_type='order_status', order_id='order-1', order_status='delivered',
                   delivered_date='2018-01-10', estimated_delivery_date='2018-01-05')
    assert 'order-1' in result and '10.01.2018' in result and '05.01.2018' in result
    assert 'опоздала на 5' in result


def test_overdue_undelivered_requires_human():
    result = reply(reply_type='order_status', order_status='shipped', estimated_delivery_date='2018-01-05')
    assert 'требует проверки сотрудником' in result


@pytest.mark.parametrize('amount,approval', [('400', False), ('400.01', True), ('450', True)])
def test_large_refund_is_not_presented_as_approved(amount, approval):
    result = reply(reply_type='refund', refund_status='calculated', refund_amount=amount,
                   explanation='Возврат стоимости товара.')
    assert ('требует согласования' in result) == approval
    assert 'перечислены' not in result


def test_partial_calculation_warns_customer():
    result = reply(reply_type='refund', refund_status='needs_escalation', refund_amount='15',
                   explanation='Доставка рассчитана, позиции возврата требуют уточнения.')
    assert '15.00 BRL' in result and 'может быть неполной' in result


def test_refusal_explains_why():
    result = reply(reply_type='refund', refund_status='not_calculated',
                   explanation='Прошло 8 дней из 7.')
    assert '8 дней из 7' in result and 'не рассчитана' in result


def test_escalation_does_not_claim_sent():
    result = reply(reply_type='escalation', explanation='Нужна проверка повреждения товара.')
    assert 'требуется проверка' in result
    assert 'передано' not in result and 'отправлено' not in result


def test_specific_clarification_question():
    assert 'Какую позицию' in reply(reply_type='clarification', clarification_question='Какую позицию вы возвращаете?')


@pytest.mark.parametrize('changes', [
    dict(reply_type='order_status'),
    dict(reply_type='clarification'),
    dict(reply_type='escalation'),
    dict(reply_type='refund', refund_status='calculated', explanation='Возврат.'),
    dict(reply_type='refund', refund_status='not_calculated', refund_amount='100', explanation='Отказ.'),
    dict(reply_type='order_status', order_status='delivered', delivered_date='2018-02-01'),
    dict(reply_type='order_status', order_status='shipped', delivered_date='2018-01-10'),
])
def test_missing_or_contradictory_facts_do_not_produce_email(changes):
    assert reply(**changes).startswith('Нельзя подготовить черновик:')
