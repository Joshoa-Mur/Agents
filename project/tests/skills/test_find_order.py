from project.skills.find_order import FindOrderArgs, find_order


def test_find_by_id_excludes_other_orders(shop):
    shop.add_order('mine')
    shop.add_order('foreign', email='other@example.com', unique_id='other')
    result = find_order(FindOrderArgs(order_id='mine'))
    assert 'mine' in result and 'delivered' in result and 'sao paulo' in result
    assert 'foreign' not in result and 'other@example.com' not in result


def test_email_finds_multiple_customer_ids_for_same_person(shop):
    shop.add_order('first')
    shop.add_order('second')
    shop.add_order('foreign', email='other@example.com', unique_id='other')
    result = find_order(FindOrderArgs(customer_email='client@example.com'))
    assert 'first' in result and 'second' in result
    assert 'foreign' not in result


def test_unknown_order(shop):
    assert 'не найден' in find_order(FindOrderArgs(order_id='missing'))


def test_missing_search_criteria(shop):
    assert 'Уточните' in find_order(FindOrderArgs())


def test_parameterized_search(shop):
    shop.add_order()
    assert 'не найден' in find_order(FindOrderArgs(order_id="' OR 1=1 --"))


def test_database_error_is_text(unavailable_db):
    assert 'ошибка БД' in find_order(FindOrderArgs(order_id='order-1'))
    assert not unavailable_db.exists()
