"""Собирает локальную DuckDB из CSV Olist. Сервер базы данных не требуется."""
import argparse
from pathlib import Path
import re

import duckdb

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_CSV = ('olist_customers_dataset.csv', 'olist_orders_dataset.csv',
                'olist_order_items_dataset.csv')


def build_database(csv_dir: Path, db_path: Path, *, force=False) -> int:
    csv_dir, db_path = Path(csv_dir), Path(db_path)
    missing = [name for name in REQUIRED_CSV if not (csv_dir / name).is_file()]
    if missing:
        raise ValueError('Не найдены CSV: ' + ', '.join(missing) + '. Сначала выполните make data.')
    if db_path.exists() and not force:
        raise ValueError(f'База уже существует: {db_path}. Для пересборки явно передайте --force.')
    files = sorted(csv_dir.glob('*.csv'))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as con:
        con.execute('BEGIN TRANSACTION')
        for file in files:
            table = file.stem.removesuffix('_dataset')
            if not re.fullmatch(r'[A-Za-z0-9_]+', table):
                raise ValueError('Некорректное имя CSV: ' + file.name)
            con.execute(f'CREATE OR REPLACE TABLE "{table}" AS SELECT * FROM read_csv_auto(?)',
                        [str(file)])
            print('Создана таблица:', table)
        con.execute('''CREATE OR REPLACE TABLE olist_customers AS
            SELECT *, 'user_' || substr(customer_unique_id, 1, 10) || '@olist-mail.com'
                AS customer_email FROM olist_customers''')
        collisions = con.execute('''SELECT count(*) FROM (
            SELECT customer_email FROM olist_customers GROUP BY customer_email
            HAVING count(DISTINCT customer_unique_id) > 1)''').fetchone()[0]
        con.execute('COMMIT')
    print('База:', db_path)
    print('Коллизий email:', collisions)
    if collisions:
        print('Email неоднозначны: такие обращения потребуют уточнения клиента.')
    return collisions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv-dir', type=Path, default=ROOT / 'data/raw/archive')
    parser.add_argument('--db', type=Path, default=ROOT / 'olist.db')
    parser.add_argument('--force', action='store_true', help='Явно разрешить пересборку существующих таблиц.')
    args = parser.parse_args()
    try:
        build_database(args.csv_dir, args.db, force=args.force)
    except (ValueError, OSError, duckdb.Error) as error:
        print('Не удалось собрать базу:', error)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
