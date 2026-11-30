"""Резервируем расходы до запроса. Неизвестная цена останавливает платный запуск."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from dataclasses import dataclass
import fcntl
import json
import math
from pathlib import Path
from uuid import uuid4

import requests

from project.context import prompt_size

CURRENT_BUDGET = ContextVar('current_budget', default=None)
_PRICES = {}


class BudgetExceeded(RuntimeError):
    pass


@dataclass(frozen=True)
class Reservation:
    amount: float
    day: str


def utc_day():
    return datetime.now(timezone.utc).date().isoformat()


def load_prices():
    """Публичный каталог, без API-ключа. Цена за один токен, не за миллион."""
    if not _PRICES:
        items = []
        for endpoint in ('models', 'embeddings/models'):
            response = requests.get('https://openrouter.ai/api/v1/' + endpoint, timeout=30)
            response.raise_for_status()
            items.extend((item, endpoint == 'embeddings/models') for item in response.json()['data'])
        for item, embedding in items:
            pricing = item.get('pricing', {})
            try:
                if 'prompt' not in pricing or (not embedding and 'completion' not in pricing):
                    continue
                rates = {k: float(pricing.get(k, 0)) for k in
                         ('prompt', 'completion', 'request', 'input_cache_write')}
                if any(not math.isfinite(v) or v < 0 for v in rates.values()):
                    continue
                _PRICES[item['id']] = rates
            except (TypeError, ValueError):
                continue
    return _PRICES


class TaskBudget:
    def __init__(self, task_id, task_limit, day_limit, log_dir):
        if any(not math.isfinite(value) or value <= 0 for value in (task_limit, day_limit)):
            raise ValueError('Лимиты должны быть положительными конечными числами.')
        self.task_id = task_id
        self.task_limit = task_limit
        self.day_limit = day_limit
        self.log_dir = Path(log_dir)
        self.reserved = 0.0
        self.run_id = uuid4().hex
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def record(self, event, **data):
        # Только usage и имена инструментов. Не пишем письма, ключи и аргументы.
        row = {'time': datetime.now(timezone.utc).isoformat(), 'run_id': self.run_id,
               'task_id': self.task_id, 'event': event, **data}
        with (self.log_dir / 'calls.jsonl').open('a', encoding='utf-8') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')

    def _daily_change(self, amount, enforce=False, day=None):
        path = self.log_dir / 'daily.json'
        # Блокируем отдельный файл: JSON заменяется атомарно, lock остаётся тем же.
        with (self.log_dir / 'daily.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = json.loads(path.read_text()) if path.exists() else {}
            today = day or utc_day()
            current = data.get(today, 0.0)
            if enforce and current + amount > self.day_limit:
                raise BudgetExceeded('Дневной лимит расходов исчерпан.')
            data[today] = max(0.0, current + amount)
            temporary = path.with_suffix('.tmp')
            temporary.write_text(json.dumps(data))
            temporary.replace(path)

    def reserve(self, body):
        model = body['model']
        try:
            rates = load_prices()[model]
        except (KeyError, requests.RequestException, ValueError):
            raise BudgetExceeded('Нельзя проверить цену модели; запрос не отправлен.') from None
        # UTF-8 байт >= обычного числа text-токенов. Запас для служебного framing.
        if 'input' in body:
            input_size = len(json.dumps(body['input'], ensure_ascii=False).encode()) + 512
        else:
            input_size = prompt_size(body.get('messages', []), body.get('tools')) + 1024
        input_rate = max(rates['prompt'] * 1.25, rates['input_cache_write'])
        amount = (input_size * input_rate + body.get('max_tokens', 0) * rates['completion']
                  + rates['request'])
        if self.reserved + amount > self.task_limit:
            raise BudgetExceeded('Лимит расходов на обращение исчерпан; запрос не отправлен.')
        day = utc_day()
        self._daily_change(amount, enforce=True, day=day)
        self.reserved += amount
        self.record('reserve', model=model, reserved_usd=amount)
        return Reservation(amount, day)

    def settle(self, reserved, usage=None, rejected=False):
        cost = 0.0 if rejected else (usage or {}).get('cost')
        if not isinstance(cost, (int, float)) or isinstance(cost, bool) or not math.isfinite(cost) or cost < 0:
            self.record('uncertain_cost', retained_reservation_usd=reserved.amount)
            return  # Не считаем таймаут или неизвестный usage бесплатным.
        self._daily_change(cost - reserved.amount, day=reserved.day)
        self.reserved += cost - reserved.amount
        self.record('settle', cost_usd=cost)


@contextmanager
def task_budget(task_id, task_limit=0.15, day_limit=3.0, log_dir=None):
    if any(not math.isfinite(value) or value <= 0 for value in (task_limit, day_limit)):
        raise ValueError('Лимиты должны быть положительными.')
    root = Path(__file__).resolve().parents[2]
    budget = TaskBudget(task_id, task_limit, day_limit, log_dir or root / 'data/runtime')
    token = CURRENT_BUDGET.set(budget)
    budget.record('start', task_limit_usd=task_limit, day_limit_usd=day_limit)
    try:
        yield budget
    finally:
        budget.record('finish', charged_or_reserved_usd=budget.reserved)
        CURRENT_BUDGET.reset(token)
