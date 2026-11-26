import pytest
from project.skills.escalate import EscalateArgs, escalate


def prepare(**changes):
    args = dict(reason='wrong_product', description='Получен другой товар.', request_date='2018-01-13')
    return escalate(EscalateArgs(**(args | changes)))


def test_wrong_product_includes_all_order_items(shop):
    shop.add_order(items=((60, 10), (40, 5)))
    result = prepare(order_id='order-1', order_item_ids=[1])
    assert 'product-order-1-1' in result and 'product-order-1-2' in result
    assert 'delivered' in result and '10.01.2018' in result
    assert 'Заявленные позиции: 1' in result
    assert 'не отправлено' in result and 'prepared' in result


def test_missing_item_flagged(shop):
    shop.add_order()
    assert 'позиции [99]' in prepare(order_id='order-1', order_item_ids=[99])


def test_can_prepare_without_order():
    result = prepare(reason='damaged_product')
    assert 'Получен другой товар.' in result and 'Номер заказа не указан' in result


def test_unknown_order_preserves_description(shop):
    result = prepare(order_id='missing')
    assert 'Заказ не найден' in result and 'Получен другой товар.' in result


def test_approval_preserves_calculated_amount():
    result = prepare(reason='refund_approval', refund_amount='450.00')
    assert '450.00 BRL' in result and 'не пересчитывается' in result


@pytest.mark.parametrize('amount', [None, '0', '400'])
def test_approval_with_inconsistent_amount_is_flagged(amount):
    assert 'Требует проверки' in prepare(reason='refund_approval', refund_amount=amount)


def test_delivery_dispute_is_hypothesis_not_accusation(shop):
    shop.add_order()
    result = prepare(reason='delivery_issue', order_id='order-1')
    assert 'гипотеза для проверки, не факт' in result


def test_database_failure_preserves_escalation(unavailable_db):
    result = prepare(order_id='order-1')
    assert 'Не удалось получить факты' in result
    assert 'Получен другой товар.' in result and 'prepared' in result
