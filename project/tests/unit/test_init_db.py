"""Сборка базы на маленьких CSV, без скачивания и рабочей olist.db."""
import importlib.util
from pathlib import Path

import duckdb
import pytest

spec = importlib.util.spec_from_file_location('init_db', Path(__file__).resolve().parents[2] / 'scripts/init_db.py')
init_db = importlib.util.module_from_spec(spec)
spec.loader.exec_module(init_db)


def test_missing_csv_does_not_create_database(tmp_path):
    destination = tmp_path / 'shop.db'
    with pytest.raises(ValueError, match='CSV'):
        init_db.build_database(tmp_path, destination)
    assert not destination.exists()


def test_email_generation_and_explicit_rebuild(tmp_path):
    (tmp_path/'olist_customers_dataset.csv').write_text(
        'customer_id,customer_unique_id\nc1,290c77bc529b7ac935b93aa66c333dc3\nc2,290c77bc529b7ac935b93aa66c333dc3\n')
    (tmp_path/'olist_orders_dataset.csv').write_text('order_id,customer_id\no1,c1\n')
    (tmp_path/'olist_order_items_dataset.csv').write_text('order_id,order_item_id,price\no1,1,100\n')
    destination = tmp_path/'shop.db'
    assert init_db.build_database(tmp_path,destination) == 0
    with duckdb.connect(str(destination), read_only=True) as con:
        assert con.execute('SELECT DISTINCT customer_email FROM olist_customers').fetchall() == [('user_290c77bc52@olist-mail.com',)]
    with pytest.raises(ValueError, match='уже существует'):
        init_db.build_database(tmp_path,destination)
    assert init_db.build_database(tmp_path,destination,force=True) == 0
