import os
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
data_path = PROJECT_ROOT / "data/raw/archive"
db_file = PROJECT_ROOT / "olist.db"

con = duckdb.connect(str(db_file))

csv_files = [f for f in os.listdir(data_path) if f.endswith('.csv')]

for file in csv_files:

    table_name = file.replace('_dataset.csv', '').replace('.csv', '')
    file_path = data_path / file

    con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM read_csv_auto('{file_path}')")
    print(f"Таблица '{table_name}' создана из {file}")

con.execute("""
    CREATE OR REPLACE TABLE olist_customers AS
    SELECT *, 'user_' || substr(customer_unique_id, 1, 10) || '@olist-mail.com' AS customer_email
    FROM olist_customers
""")
print("Колонка 'customer_email' добавлена в olist_customers")

collisions = con.execute("""
    SELECT count(*) FROM (
        SELECT customer_email
        FROM olist_customers
        GROUP BY customer_email
        HAVING count(DISTINCT customer_unique_id) > 1
    )
""").fetchone()[0]

print(f"Коллизий email (разные customer_unique_id дали одинаковый email): {collisions}")
if collisions:
    print("Внимание: обнаружены коллизии email по первым 10 hex-символам customer_unique_id. Формула не менялась.")

con.close()
