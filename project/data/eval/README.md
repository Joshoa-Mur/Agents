# Golden set

`golden_set.jsonl` — 32 запроса с ожидаемыми действиями, суммами и статусами.
Покрывает возвраты, доставку, согласование, вопросы по правилам и чужие заказы.
Данные вымышленные, создаются в `src/project/bootstrap.py`.

`question` и `request_date` передаются агенту. `expected` содержит эталон,
`required_patterns` и `forbidden_patterns` — проверки текста. Эталоны модель не видит.

```bash
# Проверка формата без API:
uv run python scripts/evaluate_final.py --tasks data/eval/golden_set.jsonl
# Платный прогон после make demo:
KNOWLEDGE_TRANSPORT=mcp uv run python scripts/evaluate_final.py \
  --tasks data/eval/golden_set.jsonl --run --output reports/final/golden-run
```

Таблица в README получена на прежнем наборе `support_tasks.jsonl` из 33 задач.
Из golden set исключён `unclear`: там спорят отказ по сроку и эскалация из-за
неуказанной позиции. Отдельного замера на 32 задачах пока нет.
Набор использовался при разработке и подходит для регрессии, не для независимой оценки.
