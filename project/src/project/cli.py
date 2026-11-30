"""Одна точка запуска демо и обработки письма."""
import argparse
from datetime import date
import os
from pathlib import Path

from dotenv import load_dotenv

from project.bootstrap import DEMO_DB, build_demo_database, use_database
from project.budget import BudgetExceeded, task_budget
from project.usage import ledger

ROOT = Path(__file__).resolve().parents[2]


def main():
    load_dotenv(ROOT / '.env')
    parser = argparse.ArgumentParser(description='Olist: подготовить черновик ответа.')
    parser.add_argument('--email', default='demo@olist.local')
    parser.add_argument('--text', default='Хочу вернуть единственную позицию заказа demo-order-01: товар не подошёл. Компенсацию доставки не прошу. Рассчитай сумму возврата.')
    parser.add_argument('--date', type=date.fromisoformat, default=date(2018, 1, 13))
    parser.add_argument('--model', default=os.getenv('AGENT_MODEL', 'openai/gpt-4o-mini'))
    parser.add_argument('--production-db', action='store_true', help='Использовать OLIST_DB_PATH вместо демо.')
    parser.add_argument('--prepare-index', action='store_true', help='Подготовить индекс, затем обработать письмо.')
    parser.add_argument('--index-only', action='store_true', help='Только подготовить индекс правил.')
    args = parser.parse_args()
    if not args.production_db:
        if not DEMO_DB.exists():
            build_demo_database()
        use_database(DEMO_DB)
    from project.support import handle_email
    try:
        with task_budget('email', task_limit=float(os.getenv('TASK_BUDGET_USD', '.15')),
                         day_limit=float(os.getenv('DAY_BUDGET_USD', '3')),
                         log_dir=os.getenv('RUNTIME_PATH', str(ROOT / 'data/runtime'))):
            if args.prepare_index or args.index_only:
                from project.vector_knowledge import index_knowledge
                print(index_knowledge())
            if args.index_only:
                return 0
            print(handle_email(args.email, args.text, args.date, args.model))
    except BudgetExceeded as error:
        print(error)
        return 1
    except (OSError, RuntimeError, ValueError) as error:
        print(f'Не удалось завершить запуск ({type(error).__name__}). Данные не отправлялись клиенту.')
        return 1
    print(f'\nВызовов API: {len(ledger.calls)}; стоимость USD: {ledger.total}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
