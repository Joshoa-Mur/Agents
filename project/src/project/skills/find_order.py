from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field
import duckdb


def get_project_root() -> Path:
    """Возвращает корень проекта независимо от текущей папки запуска."""
    return Path(__file__).resolve().parents[3]

DB_PATH = get_project_root() / "olist.db"

class FindOrderArgs(BaseModel):
    """
    Аргументы для поиска заказа в базе данных Olist.
    Используется агентом поддержки, когда клиенту нужно найти информацию
    по его заказу с помощью email или уникального идентификатора заказа.
    """
    customer_email: Optional[str] = Field(
        default=None,
        description="Email клиента, по которому нужно найти его заказы в базе."
    )
    order_id: Optional[str] = Field(
        default=None,
        description="Уникальный идентификатор заказа (order_id), если он известен."
    )

class CheckOrderStatus(BaseModel):
    """
    Аргументы для поиска информации о заказах в базе данных Olist.
    Используется агентом поддержки, когда клиенту нужно узнать статус заказа,
    проверить детали или найти недавние покупки.
    """
    customer_email: Optional[str] = Field(
        default=None,
        description="Email клиента, по которому нужно найти все его заказы в базе."
    )
    order_id: Optional[str] = Field(
        default=None,
        description="Уникальный идентификатор конкретного заказа (order_id), если клиент его назвал."
    )
    order_status: Optional[str] = Field(
        default=None,
        description="Статус заказа для фильтрации (например: shipped, delivered, processing, canceled)."
    )


def find_order(args: FindOrderArgs) -> str:
    """Выполняет поиск заказа в DuckDB по переданным аргументам"""
    con = None
    try:
        con = duckdb.connect(str(DB_PATH), read_only=True)
        if args.order_id:
            query = """
                SELECT
                    o.order_id,
                    o.order_status,
                    o.order_purchase_timestamp,
                    c.customer_city,
                    c.customer_email
                FROM olist_orders o
                JOIN olist_customers c ON o.customer_id = c.customer_id
                WHERE o.order_id = ?
            """
            result = con.execute(query, [args.order_id]).fetchall()

        elif args.customer_email:
            query = """
                SELECT
                    o.order_id,
                    o.order_status,
                    o.order_purchase_timestamp,
                    c.customer_city,
                    c.customer_email
                FROM olist_orders o
                JOIN olist_customers c ON o.customer_id = c.customer_id
                WHERE c.customer_email = ?
            """
            result = con.execute(query, [args.customer_email]).fetchall()

        else:
            return "Уточните order_id или email для поиска заказа."

        if not result:
            return "Заказ не найден в базе данных."

        return str(result)

    except (duckdb.Error, OSError) as error:
        return f"Не удалось найти заказ: ошибка БД ({type(error).__name__})."
    finally:
        if con is not None:
            con.close()


def check_order_status(args: CheckOrderStatus) -> str:
    if not args.order_id and not args.customer_email:
        return "Уточните order_id или email для проверки статуса заказа."
    con = None
    try:
        con = duckdb.connect(str(DB_PATH), read_only=True)

        query = """
            SELECT
                o.order_id,
                o.order_status,
                o.order_purchase_timestamp,
                c.customer_email
            FROM olist_orders o
            JOIN olist_customers c ON o.customer_id = c.customer_id
        """
        params = []
        conditions = []

        if args.order_id:
            conditions.append("o.order_id = ?")
            params.append(args.order_id)

        if args.customer_email:
            # Ищем всех покупателей с таким email через связку по customer_unique_id,
            # чтобы подтянуть абсолютно все их заказы со всех customer_id
            conditions.append("""
                c.customer_unique_id IN (
                    SELECT DISTINCT customer_unique_id
                    FROM olist_customers
                    WHERE customer_email = ?
                )
            """)
            params.append(args.customer_email)

        if args.order_status:
            conditions.append("o.order_status = ?")
            params.append(args.order_status)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        # Сортируем от самых свежих заказов к старым и ограничиваем выдачу
        query += " ORDER BY o.order_purchase_timestamp DESC LIMIT 5"

        result = con.execute(query, params).fetchall()

        if not result:
            return "По вашему запросу заказов не найдено."

        output = []
        for row in result:
            output.append(f"• Заказ ID: {row[0]} | Статус: {row[1]} | Дата: {row[2]}")

        return "\n".join(output)

    except (duckdb.Error, OSError) as error:
        return f"Не удалось проверить статус: ошибка БД ({type(error).__name__})."
    finally:
        if con is not None:
            con.close()
