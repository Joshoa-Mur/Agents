import pytest
from project.skills.calc_refund import CalcRefundArgs, calc_refund


def calculate(order_id='order-1', **changes):
    args = dict(order_id=order_id, request_date='2018-01-13',
                return_product=True, return_freight=False)
    return calc_refund(CalcRefundArgs(**(args | changes)))


@pytest.mark.parametrize('day,allowed', [(10, True), (13, True), (17, True), (18, False)])
def test_seven_calendar_day_window(shop, day, allowed):
    shop.add_order()
    result = calculate(request_date=f'2018-01-{day}')
    if allowed:
        assert 'Итого по рассчитанным компонентам: 100.00 BRL.' in result
        assert 'Статус расчёта: calculated.' in result
    else:
        assert 'прошло 8 дней из 7' in result
        assert 'Итого по рассчитанным компонентам: 0.00 BRL.' in result


@pytest.mark.parametrize('estimated,amount', [('2018-01-09', '15.00'),
                                              ('2018-01-10', '0.00'),
                                              ('2018-01-11', '0.00')])
def test_freight_depends_on_calendar_day_delay(shop, estimated, amount):
    shop.add_order(estimated=estimated)
    result = calculate(return_product=False, return_freight=True)
    assert f'Итого по рассчитанным компонентам: {amount} BRL.' in result
    if amount == '0.00':
        assert 'доставлен в срок' in result


def test_combined_refund(shop):
    shop.add_order()
    assert 'Итого по рассчитанным компонентам: 115.00 BRL.' in calculate(return_freight=True)


def test_expired_product_window_does_not_cancel_freight(shop):
    shop.add_order()
    result = calculate(request_date='2018-01-20', return_freight=True)
    assert 'прошло 10 дней из 7' in result
    assert 'Итого по рассчитанным компонентам: 15.00 BRL.' in result


@pytest.mark.parametrize('price,status', [('400.00', 'calculated'), ('400.01', 'needs_approval')])
def test_approval_threshold(shop, price, status):
    shop.add_order(items=((price, 15),))
    assert f'Статус расчёта: {status}.' in calculate()


def test_limit_applies_to_combined_amount(shop):
    shop.add_order(items=((390, 15),))
    result = calculate(return_freight=True)
    assert '405.00 BRL' in result
    assert 'needs_approval' in result


def test_partial_return_includes_all_freight_only_when_requested(shop):
    shop.add_order(items=((60, 10), (40, 5)))
    assert 'Итого по рассчитанным компонентам: 60.00 BRL.' in calculate(order_item_ids=[1])
    assert 'Итого по рассчитанным компонентам: 75.00 BRL.' in calculate(
        order_item_ids=[1], return_freight=True)


@pytest.mark.parametrize('ids,message', [(None, 'нужна эскалация'),
                                         ([], 'список возвращаемых позиций пуст'),
                                         ([1, 99], 'не найдены в этом заказе')])
def test_ambiguous_or_invalid_items_are_not_guessed(shop, ids, message):
    shop.add_order(items=((60, 10), (40, 5)))
    result = calculate(order_item_ids=ids)
    assert message in result
    assert 'Итого по рассчитанным компонентам: 0.00 BRL.' in result


def test_duplicate_ids_do_not_double_refund(shop):
    shop.add_order()
    assert 'Итого по рассчитанным компонентам: 100.00 BRL.' in calculate(order_item_ids=[1, 1])


def test_freight_does_not_require_item_selection(shop):
    shop.add_order(items=((60, 10), (40, 5)))
    assert 'Итого по рассчитанным компонентам: 15.00 BRL.' in calculate(
        return_product=False, return_freight=True)


@pytest.mark.parametrize('status', ['created', 'approved', 'invoiced', 'processing',
                                    'shipped', 'canceled', 'unavailable'])
def test_undelivered_order_has_no_refund(shop, status):
    shop.add_order(status=status, delivered=None)
    result = calculate()
    assert status in result
    assert 'расчёт невозможен' in result
    assert 'эскалация' in result


@pytest.mark.parametrize('changes,message', [
    ({'delivered': None}, 'отсутствует фактическая дата'),
    ({'estimated': None}, 'отсутствует обещанная дата'),
    ({'items': ()}, 'позиции заказа не найдены'),
    ({'items': ((None, 15),)}, 'некорректные цены'),
    ({'items': ((100, None),)}, 'некорректная стоимость доставки'),
    ({'items': ((-1, 15),)}, 'некорректные цены'),
])
def test_missing_or_corrupt_facts_need_human(shop, changes, message):
    shop.add_order(**changes)
    assert message in calculate(return_freight=True)


def test_request_before_delivery_is_invalid(shop):
    shop.add_order()
    assert 'раньше фактической доставки' in calculate(request_date='2018-01-09')


def test_unknown_order(shop):
    assert 'Заказ не найден' in calculate()


def test_sql_input_is_not_executed(shop):
    shop.add_order()
    assert 'Заказ не найден' in calculate("' OR 1=1 --")
    assert '100.00 BRL' in calculate()


def test_database_error_is_text(unavailable_db):
    assert 'ошибка БД' in calculate()
    assert not unavailable_db.exists()


def test_no_requested_action(shop):
    assert 'Укажите' in calculate(return_product=False)


@pytest.mark.parametrize('ids', [[], [1, 99]])
def test_invalid_product_selection_keeps_freight_but_marks_incomplete_calculation(shop, ids):
    shop.add_order()
    result = calculate(order_item_ids=ids, return_freight=True)
    assert 'Итого по рассчитанным компонентам: 15.00 BRL.' in result
    assert 'Статус расчёта: needs_escalation.' in result
