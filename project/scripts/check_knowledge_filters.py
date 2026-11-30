"""Реальная проверка фильтров Milvus; отсутствующий embedding оплачивается через API."""
import json
from pathlib import Path

from project.knowledge_eval import load_questions
from project.usage import ledger
from project.vector_knowledge import semantic_search

ROOT = Path(__file__).resolve().parents[1]


def main():
    # Тот же вопрос, что в бенчмарке: после прогона его вектор уже в кэше.
    query = next(q['question'] for q in load_questions(
        ROOT / 'data/eval/knowledge_questions.jsonl') if q['id'] == 'kb04')
    ledger.calls.clear()
    results = []
    for section in ('R1', 'R2'):
        matches = semantic_search(query, section=section, version='v0', limit=3)
        if not matches or any(m['section'] != section for m in matches):
            raise RuntimeError('Фильтр раздела вернул неверные результаты')
        results.append({'query': query, 'section_filter': section,
                        'matches': matches})
    output = ROOT / 'reports/knowledge/filters.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({'checks': results, 'usage_calls': ledger.calls},
                                ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PASS: один вопрос, фильтры R1/R2, посторонних разделов нет.')
    print('Вызовов embedding API:', len(ledger.calls))
    print(output)


if __name__ == '__main__':
    main()
