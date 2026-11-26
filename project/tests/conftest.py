"""Изолированная DuckDB: реальные запросы, никаких сетевых API и olist.db."""
from decimal import Decimal

import duckdb
import pytest

import project.skills.calc_refund as refunds
import project.skills.escalate as escalations
import project.skills.find_order as orders


@pytest.fixture
def shop(tmp_path, monkeypatch):
    db_path = tmp_path / 'shop.db'
    with duckdb.connect(str(db_path)) as con:
        con.execute('''CREATE TABLE olist_customers (
            customer_id VARCHAR, customer_unique_id VARCHAR,
            customer_email VARCHAR, customer_city VARCHAR)''')
        con.execute('''CREATE TABLE olist_orders (
            order_id VARCHAR, customer_id VARCHAR, order_status VARCHAR,
            order_purchase_timestamp TIMESTAMP,
            order_delivered_customer_date TIMESTAMP,
            order_estimated_delivery_date TIMESTAMP)''')
        con.execute('''CREATE TABLE olist_order_items (
            order_id VARCHAR, order_item_id INTEGER, product_id VARCHAR,
            price DECIMAL(18,2), freight_value DECIMAL(18,2))''')
    for module in (refunds, escalations, orders):
        monkeypatch.setattr(module, 'DB_PATH', db_path)

    class Shop:
        path = db_path

        def add_order(self, order_id='order-1', *, customer_id=None,
                      unique_id='person-1', email='client@example.com',
                      status='delivered', delivered='2018-01-10 23:30:00',
                      estimated='2018-01-05', purchased='2018-01-01',
                      items=((100, 15),)):
            customer_id = customer_id or f'customer-{order_id}'
            with duckdb.connect(str(self.path)) as con:
                con.execute('INSERT INTO olist_customers VALUES (?, ?, ?, ?)',
                            [customer_id, unique_id, email, 'sao paulo'])
                con.execute('INSERT INTO olist_orders VALUES (?, ?, ?, ?, ?, ?)',
                            [order_id, customer_id, status, purchased, delivered, estimated])
                for number, (price, freight) in enumerate(items, 1):
                    con.execute('INSERT INTO olist_order_items VALUES (?, ?, ?, ?, ?)',
                                [order_id, number, f'product-{order_id}-{number}',
                                 None if price is None else Decimal(str(price)),
                                 None if freight is None else Decimal(str(freight))])
            return order_id

        def order_facts(self, order_id):
            with duckdb.connect(str(self.path), read_only=True) as con:
                status, delivered, estimated = con.execute('''
                    SELECT order_status, order_delivered_customer_date,
                           order_estimated_delivery_date
                    FROM olist_orders WHERE order_id = ?''', [order_id]).fetchone()
            return dict(order_status=status,
                        delivered_date=delivered.date() if delivered else None,
                        estimated_delivery_date=estimated.date() if estimated else None)

    return Shop()


@pytest.fixture
def unavailable_db(tmp_path, monkeypatch):
    path = tmp_path / 'missing.db'
    for module in (refunds, escalations, orders):
        monkeypatch.setattr(module, 'DB_PATH', path)
    return path
