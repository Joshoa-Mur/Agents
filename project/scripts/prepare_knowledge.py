"""Экспорт фрагментов для будущей индексации, без API и эмбеддингов.

Из корня: PYTHONPATH=src python scripts/prepare_knowledge.py
"""
import json
from pathlib import Path

from project.knowledge import load_chunks


def main():
    chunks = load_chunks()
    destination = Path(__file__).resolve().parents[1] / 'data' / 'knowledge' / 'chunks.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(chunks, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Подготовлено фрагментов: {len(chunks)}')
    print(f'Файл: {destination}')
    print('Эмбеддинги не вычислялись, векторный индекс не создавался.')


if __name__ == '__main__':
    main()
