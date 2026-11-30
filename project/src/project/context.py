"""Сокращаем старые результаты, сохраняя пары assistant/tool и исходную трассу."""
from copy import deepcopy
import json


def compact_messages(messages: list[dict], keep_recent_tools: int = 3) -> list[dict]:
    result = deepcopy(messages)
    tools = [i for i, m in enumerate(result) if m.get('role') == 'tool']
    for index in tools[:-keep_recent_tools] if keep_recent_tools else tools:
        text = result[index].get('content', '')
        if len(text) <= 1000:
            continue
        try:
            payload = json.loads(text)
        except (ValueError, TypeError):
            # Итог расчёта и черновики не обрезаем: можно потерять деньги/статус.
            continue
        if not isinstance(payload, dict) or 'matches' not in payload:
            continue
        result[index]['content'] = json.dumps({
            'status': payload.get('status'),
            'summary': 'Старый результат поиска. Для дословных условий повторно запросите правила.',
            'sources': [{k: m.get(k) for k in ('document', 'section', 'version', 'chunk_id')}
                        for m in payload.get('matches', [])],
        }, ensure_ascii=False)
    return result


def prompt_size(messages, tools=None) -> int:
    """Верхняя оценка по UTF-8 байтам, не замена реальным usage.prompt_tokens."""
    return len(json.dumps({'messages': messages, 'tools': tools}, ensure_ascii=False).encode())
