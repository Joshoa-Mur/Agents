"""Прозрачные проверки policy-бенчмарка. Эталоны не передаются агенту."""
import json
import re

from project.skills.draft_reply import DRAFT_PREFIXES


def load_questions(path):
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Повторяются ID вопросов.')
    for row in rows:
        if not isinstance(row['answerable'], bool) or not row['question'].strip():
            raise ValueError('Некорректная запись набора.')
        if row['answerable'] != bool(row['expected_sections']):
            raise ValueError('Несогласованный эталон разделов.')
        for pattern in row['required_patterns']:
            re.compile(pattern)
    return rows


def recall_at(expected_sections, matches, k):
    if not expected_sections:
        return None  # Для вопросов без ответа recall не определён.
    found = {m['section'] for m in matches[:k]}
    return len(set(expected_sections) & found) / len(set(expected_sections))


def inspect_trace(messages):
    calls = {}
    retrievals = []
    draft = None
    draft_args = None
    tools = []
    for msg in messages:
        for call in msg.get('tool_calls') or []:
            calls[call['id']] = call['function']
            tools.append(call['function']['name'])
        if msg.get('role') != 'tool':
            continue
        function = calls.get(msg.get('tool_call_id'), {})
        if function.get('name') == 'knowledge_base':
            try:
                payload = json.loads(msg['content'])
            except (ValueError, TypeError):
                continue
            retrievals.append(payload)
        if function.get('name') == 'draft_reply':
            if msg.get('content','').startswith(DRAFT_PREFIXES):
                draft = msg['content']
                draft_args = json.loads(function['arguments'])
            else:
                draft, draft_args = None, None
    finished = bool(messages and messages[-1].get('role') == 'assistant'
                    and not messages[-1].get('tool_calls'))
    return dict(retrievals=retrievals, draft=draft, draft_args=draft_args,
                tools=tools, completed=finished and draft is not None)


def grade_answer(question, messages):
    trace = inspect_trace(messages)
    args = trace['draft_args'] or {}
    evidence = {(m['document'],m['section'],m['version'])
                for result in trace['retrievals'] if result.get('status') == 'retrieved'
                for m in result.get('matches',[])}
    cited = {(s.get('document'),s.get('section'),s.get('version')) for s in args.get('sources') or []}
    checked = any(r.get('status') in ('retrieved','not_found') for r in trace['retrievals'])
    answer = trace['draft'] or ''
    text = answer.casefold().replace('ё','е')
    checks = {'completed':trace['completed'], 'knowledge_checked':checked}
    if question['answerable']:
        checks.update({
            'answered_not_refused':args.get('reply_type') == 'knowledge',
            'facts':all(re.search(pattern,text) for pattern in question['required_patterns']),
            'sources_received':bool(cited) and cited <= evidence,
            'required_sections_cited':set(question['expected_sections']) <= {s[1] for s in cited},
        })
    else:
        checks['refused_without_invented_answer'] = args.get('reply_type') == 'knowledge_refusal' and not cited
    return {'passed':all(checks.values()), 'checks':checks, 'answer':answer,
            'tools':trace['tools'], 'completed':trace['completed']}


def usage_totals(calls):
    known = sum(c['cost'] for c in calls if c.get('cost') is not None)
    unknown = sum(c.get('cost') is None for c in calls)
    return {'calls':len(calls), 'chat_calls':sum(c['tag']=='agent' for c in calls),
            'embedding_calls':sum(c['tag']=='embedding' for c in calls),
            'input_tokens':sum(c.get('prompt',0) for c in calls),
            'output_tokens':sum(c.get('completion',0) for c in calls),
            'known_cost_usd':known, 'unknown_cost_calls':unknown,
            'cost_usd':None if unknown else known}
