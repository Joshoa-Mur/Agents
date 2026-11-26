# CLAUDE.md — Support-agent (Olist)

## Контекст
Учебный проект курса по AI-агентам: агент поддержки интернет-магазина по email.
Описание задачи — `TASK.md`. БД — датасет Olist (Kaggle) в DuckDB, файл `olist.db`
(в `.gitignore`, собирается скриптом `scripts/init_db.py` из CSV в `data/raw/archive/`).
Пакет: `src/project/`, скиллы в `src/project/skills/skills.py`. Окружение — `uv`.
Черновики скиллов живут в `scripts/experiments.ipynb`.

## Текущая задача (только это, дальше автор делает руками)

### 1. Генерация email в `scripts/init_db.py`
В исходном Olist нет email. Автор строит его из `customer_unique_id`:

    customer_email = 'user_' || substr(customer_unique_id, 1, 10) || '@olist-mail.com'

Пример: `customer_unique_id = 290c77bc529b7ac935b93aa66c333dc3` → `user_290c77bc52@olist-mail.com`.

Сейчас `init_db.py` этого не делает, поэтому с чистого клона колонки `customer_email` нет.
Нужно:
- после создания таблиц добавить колонку `customer_email` в `olist_customers` по формуле выше
  (`ALTER TABLE ... ADD COLUMN` + `UPDATE`, либо `CREATE OR REPLACE TABLE ... AS SELECT *, <формула> AS customer_email`);
- у одного `customer_unique_id` может быть несколько `customer_id` — у них email одинаковый, это нормально;
- проверить, что разные `customer_unique_id` не дают одинаковый email (коллизии по 10 hex-символам) — вывести число коллизий; если есть, сообщить автору, формулу самому не менять;
- пути считать от корня проекта (`Path(__file__).resolve().parents[1]`), а не от текущей папки, чтобы скрипт работал из любого места;
- имена таблиц оставить как сейчас (`olist_customers`, `olist_orders`, ...).

### 2. Перенести скиллы из `scripts/experiments.ipynb` в `src/project/skills/skills.py`
В `skills.py` сейчас сломанная версия `find_order`: пропущена запятая после `c.customer_city`,
в `с.customer_email` кириллическая «с», в ветке по email лишний `if args.order_id:` → запрос не выполняется.
Рабочие версии — в ноутбуке (ячейки 0, 4, 5). Перенести:
- `get_project_root()` и `DB_PATH`;
- `FindOrderArgs` + `find_order` (ячейка 0), подключение сделать `read_only=True`;
- `CheckOrderStatus` + `check_order_status` (ячейки 4–5).

Логику и описания полей не переписывать, только перенести и починить очевидное.
Обращаться в БД через параметры `?`, не f-строки.

### Проверка
- `uv run python scripts/init_db.py` отрабатывает с нуля;
- `find_order(FindOrderArgs(customer_email='user_290c77bc52@olist-mail.com'))` возвращает заказ
  `29150127e6685892b6eab3eec79f59c7`, delivered, sao bernardo do campo;
- `check_order_status(CheckOrderStatus(customer_email='user_290c77bc52@olist-mail.com'))` возвращает строку с тем же заказом.

## Не делать без запроса
Тесты, README, новые скиллы, `register`, рефакторинг — автор делает сам.
Не трогать `.env`, не коммитить без просьбы.

## Справка: требования курса к скиллам (на потом)
- Pydantic-модель аргументов, у каждого поля `description`; из описания понятно, когда звать скилл.
- Пустой результат и ошибка возвращаются текстом, программа не падает.
- Тест на 3 случая (нормальный вход, пусто, ошибка), без модели и ключа, `python -m pytest`.
- Регистрация через `register` из семинара (см. `../hw_1/tools.py`), схема печатается, `run_tool` вызывает.
- Скиллы по плану: `classify_email`, `find_order`, `check_order_status`, `calc_refund`, `draft_reply`, `escalate`
  (+ из ДЗ2: `knowledge_base` по правилам возврата, `MEMORY.md`, память «что ты обо мне помнишь» / «забудь это»).
