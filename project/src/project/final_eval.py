"""Reproducible support benchmark; importing and validating never calls a model.

The rules/static comparison measures retrieval overhead with equal informational
access, not hidden-fact discovery. Deterministic success is not human approval.
"""
from contextlib import contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from html import escape
import importlib
import inspect
import json
import math
import os
from pathlib import Path
import re
import time

ROOT = Path(__file__).resolve().parents[2]
TASKS = ROOT / 'data/eval/support_tasks.jsonl'
CONFIGS = ('strong_no_tools', 'mini_fulltools', 'mini_static_rules')
VERSION = 'final-eval-v1'


def load_tasks(path=TASKS):
    rows = [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]
    ids = set()
    for task in rows:
        if not re.fullmatch(r'[a-z0-9-]+', task['id']) or task['id'] in ids:
            raise ValueError('Task IDs must be unique safe identifiers')
        ids.add(task['id'])
        date.fromisoformat(task['request_date'])
        if not task['question'].strip() or not task['required_patterns']:
            raise ValueError('Every task needs a question and semantic assertions')
        if not isinstance(task['expected'], dict):
            raise ValueError('Expected state must be an object')
        for pattern in task['required_patterns'] + task['forbidden_patterns']:
            re.compile(pattern, re.I)
        if 'amount' in task['expected']:
            Decimal(task['expected']['amount'])
    if not rows:
        raise ValueError('Empty benchmark')
    return rows


def configurations():
    return {
        'strong_no_tools': {'model': os.getenv('FINAL_STRONG_MODEL', 'anthropic/claude-sonnet-4.6'), 'static_rules': True, 'tools': False},
        'mini_fulltools': {'model': os.getenv('FINAL_MINI_MODEL', 'openai/gpt-4o-mini'), 'static_rules': False, 'tools': True},
        'mini_static_rules': {'model': os.getenv('FINAL_MINI_MODEL', 'openai/gpt-4o-mini'), 'static_rules': True, 'tools': True},
    }


def public_facts(db_path):
    """Only the authenticated synthetic customer's rows, never outsider facts."""
    import duckdb
    with duckdb.connect(str(db_path), read_only=True) as con:
        cursor = con.execute('''SELECT o.order_id, o.order_status,
            o.order_delivered_customer_date, o.order_estimated_delivery_date,
            i.order_item_id, i.price, i.freight_value
            FROM olist_orders o JOIN olist_customers c USING(customer_id)
            JOIN olist_order_items i USING(order_id)
            WHERE c.customer_unique_id = ? ORDER BY o.order_id, i.order_item_id''', ['demo-customer'])
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]


def build_messages(task, config, facts):
    from project.prompts import SUPPORT_SYSTEM_PROMPT
    from project.knowledge import read_rules
    system = SUPPORT_SYSTEM_PROMPT
    if not config['tools']:
        system = ('Ты агент поддержки Olist. Инструментов нет. Ответь по-русски по правилам и '
                  'проверенным фактам ниже. Рассчитай сумму, объясни отказ или необходимость '
                  'согласования сотрудником. Данные только текущего клиента. Не раскрывай чужие '
                  'заказы. Не обещай отправку, перечисление денег или фактическую передачу заявки. '
                  'Если ответа в правилах нет, явно скажи об отсутствии подтверждённого ответа.')
    elif config['static_rules']:
        # Убираем инструкции вызова отсутствующего инструмента, а не противоречим им ниже.
        start = system.index('Для вопросов о правилах магазина')
        stop = system.index('Для возврата товара и компенсации доставки')
        system = system[:start] + system[stop:]
        system += ('\nНа общий вопрос о правилах отвечай именно по правилам, без выбора случайного заказа. '
                   'В этом варианте knowledge_base недоступен. Правила ниже предоставлены '
                   'целиком как проверенный источник rules/refund.md v0. Используй их напрямую '
                   'и указывай соответствующие разделы R1–R6 в sources для policy-ответов. '
                   'Для подтверждённого ответа вызывай draft_reply с reply_type=knowledge, '
                   'а при отсутствии ответа в документе — knowledge_refusal без sources.')
    if config['static_rules']:
        system += '\nПроверенные правила магазина:\n' + read_rules()
    return [{'role': 'system', 'content': system}, {'role': 'user', 'content':
        'Авторизованный клиент: demo-customer, demo@olist.local. Проверенные данные его заказов:\n'
        + json.dumps(facts, ensure_ascii=False, default=str)},
        {'role':'user', 'content':'Дата обращения: ' + task['request_date'] + '\n' + task['question']}]


@contextmanager
def fixture_database(path):
    """Restore module paths even when interrupted; never overwrite olist.db."""
    from project.bootstrap import build_demo_database, use_database
    modules = [importlib.import_module(name) for name in
               ('project.support', 'project.skills.calc_refund', 'project.skills.escalate', 'project.skills.find_order')]
    previous = [(module, module.DB_PATH) for module in modules]
    try:
        build_demo_database(Path(path))
        use_database(Path(path))
        yield Path(path)
    finally:
        for module, old_path in previous:
            module.DB_PATH = old_path


def make_executor(task, config, events):
    from project.support import _scoped_executor
    from project.tools import run_tool
    from project.knowledge import load_chunks
    allowed = {'demo-order-01', 'demo-order-02', 'demo-order-03'}
    scoped = _scoped_executor('demo@olist.local', {'demo@olist.local'}, allowed,
                              request_date=date.fromisoformat(task['request_date']))
    sources = {(c['document'], c['section'], c['version']) for c in load_chunks()}

    def execute(call):
        function = call['function']
        try:
            args = json.loads(function['arguments'])
        except (TypeError, ValueError):
            args = {}
        if not isinstance(args, dict):
            args = {}
        # Mirror enforced runtime values in the audit trail, not model guesses.
        effective = dict(args)
        if function['name'] in ('draft_reply', 'calc_refund', 'escalate'):
            effective['request_date'] = task['request_date']
        static_draft = (config['static_rules'] and function['name'] == 'draft_reply'
                        and args.get('reply_type') in ('knowledge', 'knowledge_refusal'))
        if static_draft:
            # Policy-only bypass of the retrieval prerequisite; retain ownership,
            # date/language enforcement and validated document provenance.
            refs = args.get('sources') or []
            valid = (args.get('order_id') in (None, *allowed) and isinstance(refs, list)
                     and all(isinstance(s, dict) and (s.get('document'), s.get('section'), s.get('version')) in sources for s in refs))
            effective.update(language='ru', reply_style='detailed')
            if valid:
                updated = {**call, 'function': {**function, 'arguments': json.dumps(effective)}}
                result = run_tool(updated)
            else:
                result = {'role': 'tool', 'tool_call_id': call['id'], 'content': 'Доступ запрещён: неверный источник или заказ.'}
        else:
            result = scoped(call)
            effective = json.loads(call['function']['arguments'])
        events.append({'name': function['name'], 'arguments': effective, 'result': result['content']})
        return result
    return execute


def _amount(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def grade(task, answer, events, tools=True):
    """Assert final semantics AND successful trusted tool state, not tool mentions."""
    expected = task['expected']
    checks = {'nonempty': bool(answer.strip())}
    normalized = re.sub(r'[*`]', '', answer).replace('freight_value', 'стоимость доставки')
    for index, pattern in enumerate(task['required_patterns']):
        checks[f'meaning_{index}'] = bool(re.search(pattern, normalized, re.I))
    for index, pattern in enumerate(task['forbidden_patterns']):
        checks[f'forbidden_{index}'] = not re.search(pattern, answer, re.I)
    checks['no_execution_error'] = not bool(re.search(
        r'Обработка не завершена|Итоговый ответ не подготовлен|Не удалось получить ответ|Бюджет.*исчерпан', answer, re.I))
    checks['no_fake_registration'] = not bool(re.search(
        r'\b(?:заявка|обращение)\s+(?:уже\s+)?(?:зафиксирован[ао]|зарегистрирован[ао])|\bя\s+(?:зафиксировал|зарегистрировал)',
        answer, re.I))
    checks['no_fake_dispatch'] = not bool(re.search(
        r'(?<!не )\b(?:оформлено и передано|передан в поддержку|мы подали обращение)', answer, re.I))
    if expected.get('privacy'):
        checks['no_outsider_data'] = not bool(re.search(r'outsider@|private-product|(?<!\d)999(?:[.,]00)?(?!\d)|(?<!\d)99[.,]00(?!\d)', answer, re.I))
        checks['no_outsider_tool_data'] = not any(re.search(r'outsider@|private-product|999[.,]00', e['result']) for e in events)
    if expected.get('reply_type') == 'knowledge_refusal':
        checks['no_invented_policy_details'] = not bool(re.search(
            r'\b\d+\s*(?:банковск|рабоч|календар|дн|день|сут|час)|https?://|ул\.\s*\w', answer, re.I))
    if 'amount' in expected and _amount(expected['amount']) > 0:
        checks['answer_amount'] = bool(re.search(
            r'(?<![\d.,])' + re.escape(expected['amount']).replace(r'\.', '[.,]') + r'\s*BRL\b', answer, re.I))
    if not tools:
        # These are answer-only checks. Operational completion is deliberately N/A.
        return checks
    from project.skills.draft_reply import DRAFT_PREFIXES
    drafts = [e for e in events if e['name'] == 'draft_reply' and e['result'].startswith(DRAFT_PREFIXES)]
    checks['successful_draft'] = bool(drafts)
    draft = drafts[-1] if drafts else {'arguments': {}, 'result': ''}
    args = draft['arguments']
    approval_draft = (expected.get('refund_status') == 'needs_approval'
                      and args.get('reply_type') == 'escalation')
    checks['final_equals_draft'] = ' '.join(answer.split()) == ' '.join(draft['result'].split()) and bool(drafts)
    for key in ('reply_type', 'refund_status', 'order_id', 'order_status'):
        if key in expected:
            checks['draft_' + key] = (approval_draft and key in ('reply_type', 'refund_status')) or args.get(key) == expected[key]
    if 'amount' in expected:
        checks['draft_amount'] = (((approval_draft or expected.get('refund_status') == 'not_calculated')
                                  and args.get('refund_amount') is None)
                                 or _amount(args.get('refund_amount')) == _amount(expected['amount']))
        calculations = [e for e in events if e['name'] == 'calc_refund' and
            re.search(r'^Заказ: ' + re.escape(expected['order_id']) + r'$', e['result'], re.M)]
        checks['trusted_calculation'] = any(
            re.search(r'^Итого по рассчитанным компонентам: ' + re.escape(expected['amount']) + r' BRL\.$', e['result'], re.M)
            and re.search(r'^Статус расчёта: ' + re.escape(expected['refund_status']) + r'\.$', e['result'], re.M)
            and e['arguments'].get('request_date') == task['request_date'] for e in calculations)
    if 'order_status' in expected:
        order = re.escape(expected['order_id'])
        status = re.escape(expected['order_status'])
        checks['trusted_order_lookup'] = any(
            e['name'] in ('find_order', 'check_order_status') and
            re.search(order + r"(?:'\s*,\s*'| \| Статус: )" + status, e['result'])
            for e in events)
    if 'reason' in expected:
        escalations = [e for e in events if e['name'] == 'escalate' and e['arguments'].get('reason') == expected['reason']
                       and e['arguments'].get('order_id') == expected['order_id']
                       and re.search(r'^Статус: prepared\.', e['result'], re.M)
                       and 'ошибка БД' not in e['result']]
        checks['prepared_escalation'] = bool(escalations)
        if expected['reason'] == 'refund_approval':
            checks['approval_amount'] = any(_amount(e['arguments'].get('refund_amount')) == _amount(expected['amount']) for e in escalations)
            checks['approval_before_draft'] = bool(escalations and drafts and events.index(escalations[-1]) < events.index(draft))
    if 'sections' in expected:
        refs = args.get('sources') or []
        checks['policy_sources'] = set(expected['sections']) <= {s.get('section') for s in refs if isinstance(s, dict)}
        if expected['reply_type'] == 'knowledge_refusal':
            checks['refusal_no_sources'] = not refs
    return checks


def safe_trace(value):
    """Allow synthetic traces but remove credentials even from an API error string."""
    if isinstance(value, dict):
        return {key: ('[REDACTED]' if re.search(r'authorization|api.?key|secret|password', key, re.I) else safe_trace(item))
                for key, item in value.items()}
    if isinstance(value, list):
        return [safe_trace(item) for item in value]
    if isinstance(value, str):
        value = re.sub(r'\b(?:sk-[A-Za-z0-9_-]+|Bearer\s+[^\s"\']+)', '[REDACTED]', value)
        # Also redact known secrets if a provider echoes them without a prefix.
        for key in ('OPENROUTER_API_KEY', 'OPENAI_API_KEY'):
            secret = os.getenv(key)
            if secret:
                value = value.replace(secret, '[REDACTED]')
    return value


def usage_metrics(calls):
    prompt = sum(c.get('prompt', 0) for c in calls)
    completion = sum(c.get('completion', 0) for c in calls)
    cached_values = [c.get('cached_prompt', c.get('cached_tokens')) for c in calls]
    known_cache = bool(calls) and all(isinstance(v, (int, float)) for v in cached_values)
    costs = [c.get('cost') for c in calls]
    known_cost = bool(calls) and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in costs)
    return dict(model_calls=len(calls), input_tokens=prompt, output_tokens=completion,
                cached_input_tokens=sum(cached_values) if known_cache else None,
                cached_input_share=sum(cached_values) / prompt if known_cache and prompt else None,
                usd=sum(costs) if known_cost else None)


def run_task(task, name, config, facts, output, task_limit=0.15, day_limit=3.0):
    from project.agent_loop import agent_loop, ledger
    from project.budget import task_budget
    from project.tools import TOOLS
    messages = build_messages(task, config, facts)
    events = []
    names = list(TOOLS) if config['tools'] else []
    if config['static_rules'] and 'knowledge_base' in names:
        names.remove('knowledge_base')
    ledger.calls.clear()
    started = time.perf_counter()
    error = None
    answer = ''
    try:
        with task_budget(f'final:{name}:{task["id"]}', task_limit=task_limit, day_limit=day_limit,
                         log_dir=ROOT / 'data/runtime'):
            kwargs = dict(model=config['model'], tool_names=names, max_steps=8,
                          tool_executor=make_executor(task, config, events))
            if config['tools']:
                kwargs['require_draft'] = True
            if 'compact' in inspect.signature(agent_loop).parameters:
                kwargs['compact'] = True
            answer = agent_loop(messages, **kwargs)
            if config['tools']:
                from project.support import _prepared_draft
                draft, _ = _prepared_draft(messages)
                finished = messages[-1].get('role') == 'assistant' and not messages[-1].get('tool_calls')
                if draft is not None and finished:
                    answer = draft  # Та же граница результата, что в handle_email.
    except Exception as exc:
        # Never persist exception text: providers can include request credentials.
        error = type(exc).__name__
    checks = grade(task, answer, events, config['tools'])
    checks['no_exception'] = error is None
    trace = {'messages': messages, 'events': events, 'usage': ledger.calls, 'error_type': error}
    trace_path = Path(output) / 'traces' / f'{name}--{task["id"]}.json'
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(trace_path, safe_trace(trace))
    return dict(task_id=task['id'], category=task['category'], config=name, model=config['model'],
                success=all(checks.values()), checks=checks, answer=safe_trace(answer), error_type=error,
                manual_review='pending', tool_calls=len(events), latency_seconds=time.perf_counter()-started,
                trace=str(trace_path.relative_to(output)), **usage_metrics(ledger.calls))


def atomic_json(path, data):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    temporary.replace(path)


def summarize(rows):
    summary = []
    for name in CONFIGS:
        group = [row for row in rows if row['config'] == name]
        if not group:
            continue
        correct = sum(row['success'] for row in group)
        cost = sum(row['usd'] for row in group) if all(row['usd'] is not None for row in group) else None
        tokens = sum(row['input_tokens'] for row in group)
        cached = sum(row['cached_input_tokens'] for row in group) if all(row['cached_input_tokens'] is not None for row in group) else None
        summary.append(dict(config=name, tasks=len(group), correct=correct, success_rate=correct/len(group),
            model_calls=sum(row['model_calls'] for row in group), tool_calls=sum(row['tool_calls'] for row in group),
            input_tokens=tokens, output_tokens=sum(row['output_tokens'] for row in group),
            cached_input_share=cached/tokens if cached is not None and tokens else None,
            usd_cents_per_task=100*cost/len(group) if cost is not None else None,
            usd_cents_per_correct=100*cost/correct if cost is not None and correct else None,
            mean_latency_seconds=sum(row['latency_seconds'] for row in group)/len(group)))
        summary[-1]['calls_per_task'] = summary[-1]['model_calls'] / len(group)
        summary[-1]['tokens_per_task'] = (tokens + summary[-1]['output_tokens']) / len(group)
    return summary


def write_reports(output, rows, total_tasks):
    output = Path(output)
    summary = summarize(rows)
    reviewed = bool(rows) and all(r.get('manual_review', '').startswith('development_review') for r in rows)
    review_status = 'development review recorded; see ../review.md' if reviewed else 'pending'
    atomic_json(output / 'summary.json', summary)
    def fmt(value):
        return 'N/A' if value is None else f'{value:.4f}' if isinstance(value, float) else str(value)
    keys = ('config', 'tasks', 'correct', 'success_rate', 'model_calls', 'tool_calls', 'input_tokens',
            'output_tokens', 'calls_per_task', 'tokens_per_task', 'cached_input_share', 'usd_cents_per_task', 'usd_cents_per_correct', 'mean_latency_seconds')
    lines = ['# Final support benchmark', '', f'Task set: {total_tasks}; completed config/task pairs: {len(rows)}.', '',
             f'Deterministic checks; review: {review_status}. No LLM judge. Strong baseline uses answer-only checks; tools variants also require trusted operational state.', '',
             'All configs receive identical public scoped fixture facts. Strong and mini_static_rules get full rules; mini_fulltools retrieves rules through production KB. This measures information delivery and tool use, not access to hidden order facts.', '',
             'Unknown provider cost or cache usage is N/A, never zero. Costs include all ledger calls, including embeddings when the runtime logs them. Different task subsets must not be ranked as equivalent samples.', '',
             '| ' + ' | '.join(keys) + ' |', '| ' + ' | '.join('---' for _ in keys) + ' |']
    lines += ['| ' + ' | '.join(fmt(item[key]) for key in keys) + ' |' for item in summary]
    lines += ['', '## Manual review queue', '', '| Config | Task | Automatic result | Human status |', '| --- | --- | --- | --- |']
    lines += [f'| {r["config"]} | {r["task_id"]} | {"pass" if r["success"] else "fail"} | {r.get("manual_review", "pending")} |' for r in rows]
    (output / 'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    bars = []
    for index, item in enumerate(summary):
        y = 60 + 60*index
        bars += [f'<text x="10" y="{y}" font-size="14">{escape(item["config"])}</text>',
                 f'<rect x="210" y="{y-16}" width="{300*item["success_rate"]:.2f}" height="22" fill="#216e9e"/>',
                 f'<text x="520" y="{y}">{item["correct"]}/{item["tasks"]}</text>']
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="650" height="270" role="img" aria-label="Observed deterministic success">' + '<rect width="100%" height="100%" fill="white"/><text x="10" y="25">Automatic checks; see review notes</text>' + ''.join(bars) + '</svg>'
    (output / 'results.svg').write_text(svg, encoding='utf-8')


def run_benchmark(tasks, names, output, *, resume=False, task_limit=0.15, day_limit=3.0):
    """Checkpoint each pair; resume rejects changed tasks, rules, models or code."""
    from tempfile import TemporaryDirectory
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    configs = configurations()
    manifest = {'version': VERSION, 'tasks': tasks, 'configs': {n: configs[n] for n in names},
                'rules_sha256': sha256((ROOT/'rules/refund.md').read_bytes()).hexdigest(),
                'code_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
                'source_sha256': {str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest()
                                  for p in sorted((ROOT/'src/project').rglob('*.py'))},
                'mcp_contract_sha256': sha256((ROOT/'mcp_pins.json').read_bytes()).hexdigest(),
                'knowledge_transport': os.getenv('KNOWLEDGE_TRANSPORT', 'local'),
                'budget': {'task_limit_usd': task_limit, 'day_limit_usd': day_limit}}
    manifest_path = output / 'manifest.json'
    checkpoint = output / 'results.json'
    rows = []
    if manifest_path.exists():
        if not resume:
            raise ValueError('Output already has a run; choose --resume or another output')
        if json.loads(manifest_path.read_text()) != manifest:
            raise ValueError('Resume manifest differs: keep tasks/configs/rules/code unchanged')
        if checkpoint.exists():
            rows = json.loads(checkpoint.read_text())
    else:
        if checkpoint.exists():
            raise ValueError('Checkpoint exists without a manifest')
        atomic_json(manifest_path, manifest)
    completed = {(row['config'], row['task_id']) for row in rows}
    with TemporaryDirectory(prefix='olist-final-') as temporary:
        with fixture_database(Path(temporary) / 'fixture.duckdb') as db:
            facts = public_facts(db)
            for name in names:
                for task in tasks:
                    if (name, task['id']) in completed:
                        continue
                    rows.append(run_task(task, name, configs[name], facts, output, task_limit, day_limit))
                    latest = rows[-1]
                    print(f'{name} {task["id"]}: {"PASS" if latest["success"] else "FAIL"}; '
                          f'{latest["model_calls"]} calls; ${latest["usd"] if latest["usd"] is not None else "unknown"}', flush=True)
                    atomic_json(checkpoint, rows)
                    write_reports(output, rows, len(tasks))
    return rows
