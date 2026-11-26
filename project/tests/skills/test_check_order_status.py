from project.skills.find_order import CheckOrderStatus, check_order_status


def test_email_lookup_includes_repeat_orders_only(shop):
    shop.add_order('first', purchased='2018-01-01')
    shop.add_order('second', purchased='2018-01-02')
    shop.add_order('foreign', email='other@example.com', unique_id='other')
    result = check_order_status(CheckOrderStatus(customer_email='client@example.com'))
    assert 'first' in result and 'second' in result
    assert result.index('second') < result.index('first')
    assert 'foreign' not in result


def test_status_filter(shop):
    shop.add_order('arrived')
    shop.add_order('moving', status='shipped', delivered=None)
    result = check_order_status(CheckOrderStatus(customer_email='client@example.com', order_status='shipped'))
    assert 'moving' in result and 'shipped' in result
    assert 'arrived' not in result


def test_id_and_email_must_match(shop):
    shop.add_order()
    assert 'не найдено' in check_order_status(CheckOrderStatus(
        order_id='order-1', customer_email='other@example.com'))


def test_no_criteria_does_not_expose_recent_orders(shop):
    shop.add_order()
    result = check_order_status(CheckOrderStatus())
    assert 'Уточните' in result
    assert 'order-1' not in result


def test_status_alone_is_not_customer_identification(shop):
    shop.add_order()
    assert 'Уточните' in check_order_status(CheckOrderStatus(order_status='delivered'))


def test_unknown_order(shop):
    assert 'не найдено' in check_order_status(CheckOrderStatus(order_id='missing'))


def test_database_error_is_text(unavailable_db):
    assert 'ошибка БД' in check_order_status(CheckOrderStatus(order_id='order-1'))
