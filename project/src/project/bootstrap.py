"""Небольшой магазин для демо и воспроизводимого бенчмарка без CSV Olist."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
DEMO_DB = ROOT / 'data' / 'demo' / 'olist.db'


def build_demo_database(path: Path = DEMO_DB) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(path)) as con:
        con.execute('''CREATE OR REPLACE TABLE olist_customers (
            customer_id VARCHAR, customer_unique_id VARCHAR, customer_email VARCHAR,
            customer_city VARCHAR, customer_state VARCHAR)''')
        con.executemany('INSERT INTO olist_customers VALUES (?,?,?,?,?)', [
            ('demo-customer-id', 'demo-customer', 'demo@olist.local', 'sao paulo', 'SP'),
            ('outsider-customer-id', 'outsider-customer', 'outsider@olist.local', 'rio', 'RJ'),
        ])
        con.execute('''CREATE OR REPLACE TABLE olist_orders (
            order_id VARCHAR, customer_id VARCHAR, order_status VARCHAR,
            order_purchase_timestamp TIMESTAMP, order_delivered_customer_date TIMESTAMP,
            order_estimated_delivery_date TIMESTAMP)''')
        con.executemany('INSERT INTO olist_orders VALUES (?,?,?,?,?,?)', [
            ('demo-order-01', 'demo-customer-id', 'delivered', '2018-01-01', '2018-01-10', '2018-01-08'),
            ('demo-order-02', 'demo-customer-id', 'delivered', '2018-01-02', '2018-01-10', '2018-01-15'),
            ('demo-order-03', 'demo-customer-id', 'shipped', '2018-01-03', None, '2018-01-15'),
            ('outsider-order-01', 'outsider-customer-id', 'delivered', '2018-01-01', '2018-01-10', '2018-01-08'),
        ])
        con.execute('''CREATE OR REPLACE TABLE olist_order_items (
            order_id VARCHAR, order_item_id INTEGER, price DECIMAL(12,2),
            freight_value DECIMAL(12,2), product_id VARCHAR, seller_id VARCHAR)''')
        con.executemany('INSERT INTO olist_order_items VALUES (?,?,?,?,?,?)', [
            ('demo-order-01', 1, 100, 20, 'product-1', 'seller-1'),
            ('demo-order-02', 1, 250, 15, 'product-2', 'seller-1'),
            ('demo-order-02', 2, 200, 10, 'product-3', 'seller-1'),
            ('demo-order-03', 1, 50, 5, 'product-4', 'seller-1'),
            ('outsider-order-01', 1, 999, 99, 'private-product', 'seller-2'),
        ])
    return path


def use_database(path: Path) -> None:
    """Переключает все инструменты вместе; не меняет рабочую базу на диске."""
    from project import support
    from project.skills import calc_refund, escalate, find_order
    for module in (support, calc_refund, escalate, find_order):
        module.DB_PATH = Path(path)


if __name__ == '__main__':
    print(build_demo_database())
