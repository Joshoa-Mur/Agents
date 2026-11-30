# Olist support agent

Учебный агент поддержки магазина: ищет заказы в DuckDB, считает возврат,
готовит ответ клиенту или обращение сотруднику. Письма и деньги не отправляет.

Между обращениями помнит язык и стиль ответа. Память можно посмотреть и удалить.
Правила возврата ищет в Milvus; эмбеддинги сохраняет в локальный кэш.
Политика памяти — в [MEMORY.md](MEMORY.md), правила — в [rules/refund.md](rules/refund.md).

## Запуск

Нужны Python 3.10+, uv и Docker Desktop. Для запросов к модели укажите
`OPENROUTER_API_KEY` в `.env`. Запросы к API платные.

```bash
uv sync --group dev
# CSV Olist положите в data/raw/archive; база создаётся один раз:
uv run python scripts/init_db.py
docker compose up -d milvus
# После запуска Milvus подготовьте индекс правил:
PYTHONPATH=src uv run python -m project.vector_knowledge --index
PYTHONPATH=src uv run python -m project.support \
  --email user_290c77bc52@olist-mail.com \
  --date 2018-01-15 \
  --text "Подскажите статус моего заказа"
```

Тесты и демо памяти работают без API-ключа:

```bash
uv run python -m pytest -q
PYTHONPATH=src uv run python scripts/demo_memory.py
```

## Что получилось



| Проверка | Результат |
|---|---:|
| Автоматические проверки ответов | 14/15 |
| Правильный отказ при отсутствии ответа | 4/5 |
| Нужные разделы в top-3: поиск по словам | 80% |
| Нужные разделы в top-3: векторный поиск | 100% |
| Стоимость полного прогона, без индексации | $0.00960492 |

![Результаты прогона](reports/knowledge/latest/results.svg)

Ошибка: на вопрос об оплате обратной пересылки агент пересказал R1 вместо отказа.
Ручной просмотр нашёл ещё два замечания к полноте и ясности ответов.
Это небольшой набор вопросов о правилах, а не проверка всего агента.
[Ответы и методика](reports/knowledge/latest/summary.md) ·
[Разбор ошибок](reports/knowledge/manual_review.md).

Повторить платный прогон:

```bash
PYTHONPATH=src uv run python scripts/evaluate_knowledge.py --run
```

Пока память хранится в JSON/JSONL, а правила — в Milvus. Сжатия истории внутри
диалога и параллельной обработки нет. `.env`, база заказов и память клиентов
в репозиторий не входят.
