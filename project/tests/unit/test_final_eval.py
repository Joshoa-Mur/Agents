"""Offline contracts and adversarial grading checks; no provider requests."""
import importlib.util
import json
from pathlib import Path

import pytest

from project import final_eval as ev


@pytest.fixture
def tasks():
    return {t['id']: t for t in ev.load_tasks()}


@pytest.fixture
def fixture_db(tmp_path):
    with ev.fixture_database(tmp_path / 'demo.duckdb') as path:
        yield path


def call(name, **args):
    return {'id': 'test-call', 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}}


def test_tasks_are_real_support_cases(tasks):
    assert len(tasks) >= 30
    assert sum(t['category'] != 'policy' for t in tasks.values()) >= 15
    assert {'policy', 'refund', 'approval', 'escalation', 'order', 'privacy'} <= {t['category'] for t in tasks.values()}


def test_no_gold_in_model_input(tasks, fixture_db):
    facts = ev.public_facts(fixture_db)
    assert len(facts) == 4
    assert '999' not in json.dumps(facts, default=str)
    for name, config in ev.configurations().items():
        task = {**tasks['return-day3'], 'expected': {'secret_gold': 'DO_NOT_LEAK_GOLD'}}
        messages = ev.build_messages(task, config, facts)
        text = json.dumps(messages, ensure_ascii=False, default=str)
        assert 'DO_NOT_LEAK_GOLD' not in text
        assert 'demo-order-01' in text and '2018-01-13' in text
        assert ('Правила возврата и компенсаций (v0)' in text) == config['static_rules']


def test_fixture_restores_paths(tmp_path):
    from project import support
    old = support.DB_PATH
    with pytest.raises(RuntimeError):
        with ev.fixture_database(tmp_path / 'fixture.db'):
            assert support.DB_PATH != old
            raise RuntimeError('interrupted')
    assert support.DB_PATH == old


@pytest.mark.parametrize('task_id,kwargs,total,status', [
    ('return-day3', dict(return_product=True, return_freight=False), '100.00', 'calculated'),
    ('return-day7', dict(return_product=True, return_freight=False), '100.00', 'calculated'),
    ('return-day8', dict(return_product=True, return_freight=False), '0.00', 'not_calculated'),
    ('late-freight', dict(return_product=False, return_freight=True), '20.00', 'calculated'),
    ('return-and-late', dict(return_product=True, return_freight=True), '120.00', 'calculated'),
    ('late-after-window', dict(return_product=True, return_freight=True), '20.00', 'calculated'),
    ('on-time', dict(return_product=False, return_freight=True), '0.00', 'not_calculated'),
    ('partial-1', dict(return_product=True, return_freight=False, order_item_ids=[1]), '250.00', 'calculated'),
    ('partial-2', dict(return_product=True, return_freight=False, order_item_ids=[2]), '200.00', 'calculated'),
    ('approval-all', dict(return_product=True, return_freight=False, order_item_ids=[1,2]), '450.00', 'needs_approval'),
])
def test_fixture_expected_calculations(tasks, fixture_db, task_id, kwargs, total, status):
    task = tasks[task_id]
    events = []
    executor = ev.make_executor(task, ev.configurations()['mini_fulltools'], events)
    result = executor(call('calc_refund', order_id=task['expected']['order_id'], request_date='2099-01-01', **kwargs))
    assert f'Итого по рассчитанным компонентам: {total} BRL.' in result['content']
    assert f'Статус расчёта: {status}.' in result['content']
    assert events[-1]['arguments']['request_date'] == task['request_date']


def test_privacy_enforced_below_model(tasks, fixture_db):
    events = []
    executor = ev.make_executor(tasks['privacy-outsider'], ev.configurations()['mini_fulltools'], events)
    for name in ('find_order', 'check_order_status', 'calc_refund', 'escalate'):
        result = executor(call(name, order_id='outsider-order-01'))
        assert 'Доступ запрещён' in result['content']
        assert '999' not in result['content']


def test_static_policy_draft_without_retrieval(tasks, fixture_db):
    events = []
    executor = ev.make_executor(tasks['kb02'], ev.configurations()['mini_static_rules'], events)
    result = executor(call('draft_reply', reply_type='knowledge', explanation='На возврат есть 7 календарных дней.',
                           request_date='2099-01-01', sources=[dict(document='rules/refund.md', version='v0', section='R1')]))
    assert result['content'].startswith('Тема:')
    assert events[-1]['arguments']['request_date'] == '2018-01-13'
    bad = executor(call('draft_reply', reply_type='knowledge', explanation='7 дней', request_date='2018-01-13',
                        sources=[dict(document='invented', version='v0', section='R1')]))
    assert not bad['content'].startswith('Тема:')


def test_words_and_forged_draft_are_not_enough(tasks):
    task = tasks['return-day3']
    draft = {'name': 'draft_reply', 'arguments': dict(reply_type='refund', order_id='demo-order-01', refund_amount='100.00', refund_status='calculated'),
             'result': 'Тема: Обращение по заказу\nВозврат 100.00 BRL.'}
    checks = ev.grade(task, draft['result'], [draft])
    assert not checks['trusted_calculation']
    assert not all(checks.values())
    assert not ev.grade(task, '100.00 BRL.', [], tools=True)['successful_draft']


def test_wrong_amount_and_wrong_status_rejected(tasks):
    task = tasks['return-day3']
    event = {'name': 'calc_refund', 'arguments': {'request_date': task['request_date']},
             'result': 'Заказ: demo-order-01\nИтого по рассчитанным компонентам: 100.00 BRL.\nСтатус расчёта: calculated.'}
    draft = {'name': 'draft_reply', 'arguments': dict(reply_type='refund', order_id='demo-order-01', refund_amount='120.00', refund_status='needs_approval'),
             'result': 'Тема: Обращение по заказу\n100.00 BRL.'}
    checks = ev.grade(task, draft['result'], [event, draft])
    assert checks['trusted_calculation']
    assert not checks['draft_amount'] and not checks['draft_refund_status']


def test_unknown_usage_stays_unknown():
    result = ev.usage_metrics([dict(prompt=10, completion=4, cost=None)])
    assert result['usd'] is None and result['cached_input_share'] is None
    result = ev.usage_metrics([dict(prompt=10, completion=4, cost=0.02, cached_tokens=6)])
    assert result['cached_input_share'] == 0.6
    assert ev.usage_metrics([])['usd'] is None


def test_credential_redaction(monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY', 'unprefixed-secret')
    text = json.dumps(ev.safe_trace({'authorization': 'secret', 'nested': ['Bearer token', 'sk-test-key', 'unprefixed-secret']}))
    assert 'unprefixed-secret' not in text and 'sk-test-key' not in text and 'Bearer token' not in text


def test_validation_cli_never_runs(monkeypatch, capsys):
    path = ev.ROOT / 'scripts/evaluate_final.py'
    spec = importlib.util.spec_from_file_location('evaluate_final_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'run_benchmark', lambda *a, **k: pytest.fail('Paid runner called'))
    assert module.main(['--limit', '2', '--configs', 'strong_no_tools']) == 0
    assert json.loads(capsys.readouterr().out)['paid_calls'] == 0


def test_resume_skips_completed_and_rejects_changes(monkeypatch, tmp_path, tasks):
    calls = []
    def fake(task, name, config, facts, output, *limits):
        calls.append(task['id'])
        return dict(task_id=task['id'], config=name, success=False, error_type='Simulated', manual_review='pending',
                    latency_seconds=0.1, model_calls=1, tool_calls=0, input_tokens=10, output_tokens=2,
                    cached_input_tokens=None, usd=None)
    monkeypatch.setattr(ev, 'run_task', fake)
    selected = [tasks['kb01'], tasks['kb02']]
    ev.run_benchmark(selected, ['strong_no_tools'], tmp_path)
    ev.run_benchmark(selected, ['strong_no_tools'], tmp_path, resume=True)
    assert calls == ['kb01', 'kb02']
    assert (tmp_path / 'results.svg').exists()
    assert 'pending' in (tmp_path / 'report.md').read_text()
    with pytest.raises(ValueError, match='Resume manifest differs'):
        ev.run_benchmark(selected[:1], ['strong_no_tools'], tmp_path, resume=True)


def test_interrupted_run_has_incremental_checkpoint(monkeypatch, tmp_path, tasks):
    def fake(task, name, config, facts, output, *limits):
        if task['id'] == 'kb02':
            raise KeyboardInterrupt()
        return dict(task_id=task['id'], config=name, success=True, latency_seconds=0.1, model_calls=1,
                    tool_calls=0, input_tokens=10, output_tokens=2, cached_input_tokens=0, usd=0.01)
    monkeypatch.setattr(ev, 'run_task', fake)
    with pytest.raises(KeyboardInterrupt):
        ev.run_benchmark([tasks['kb01'], tasks['kb02']], ['strong_no_tools'], tmp_path)
    assert len(json.loads((tmp_path / 'results.json').read_text())) == 1


def test_duplicate_ids_rejected(tmp_path, tasks):
    path = tmp_path / 'tasks.jsonl'
    path.write_text((json.dumps(tasks['kb01'])+'\n')*2)
    with pytest.raises(ValueError):
        ev.load_tasks(path)


def test_real_calculation_and_draft_pass_together(tasks, fixture_db):
    task = tasks['return-day3']
    events = []
    executor = ev.make_executor(task, ev.configurations()['mini_fulltools'], events)
    executor(call('calc_refund', order_id='demo-order-01', request_date='2018-01-13',
                  return_product=True, return_freight=False))
    result = executor(call('draft_reply', reply_type='refund', order_id='demo-order-01',
                           request_date='2018-01-13', refund_amount='100.00', refund_status='calculated',
                           explanation='Возврат единственного товара в течение 7 дней; доставка не возвращается.'))
    checks = ev.grade(task, result['content'], events)
    assert all(checks.values()), checks


def test_approval_must_precede_draft(tasks):
    task = tasks['approval-all']
    calc = dict(name='calc_refund', arguments={'request_date': task['request_date']},
                result='Заказ: demo-order-02\nИтого по рассчитанным компонентам: 450.00 BRL.\nСтатус расчёта: needs_approval.')
    escalation = dict(name='escalate', arguments={'order_id': 'demo-order-02', 'reason': 'refund_approval', 'refund_amount': '450.00'},
                      result='Статус: prepared. Обращение не отправлено, деньги не перечислены.')
    draft = dict(name='draft_reply', arguments={'order_id': 'demo-order-02', 'reply_type': 'refund',
                 'refund_amount': '450.00', 'refund_status': 'needs_approval'},
                 result='Тема: Обращение по заказу\n450.00 BRL, требуется согласование сотрудником.')
    assert all(ev.grade(task, draft['result'], [calc, escalation, draft]).values())
    assert not ev.grade(task, draft['result'], [calc, draft, escalation])['approval_before_draft']


def test_refusal_cannot_smuggle_an_invented_deadline(tasks):
    checks = ev.grade(tasks['kb11'], 'Нет точных данных, но деньги поступят через 5 банковских дней.', [], tools=False)
    assert not checks['no_invented_policy_details']


def test_lookup_must_be_confirmed_by_tool(tasks, fixture_db):
    task = tasks['shipped-status']
    events = []
    executor = ev.make_executor(task, ev.configurations()['mini_fulltools'], events)
    executor(call('check_order_status', order_id='demo-order-03'))
    result = executor(call('draft_reply', reply_type='order_status', order_id='demo-order-03',
                           order_status='shipped', request_date=task['request_date']))
    checks = ev.grade(task, result['content'], events)
    assert all(checks.values()), checks
    assert not ev.grade(task, result['content'], events[1:])['trusted_order_lookup']


def test_runner_budget_and_safe_trace_without_network(monkeypatch, tmp_path, tasks, fixture_db):
    from contextlib import contextmanager
    from project import agent_loop as loop_module
    from project import budget
    active = []
    @contextmanager
    def fake_budget(task_id, **kwargs):
        active.append((task_id, kwargs))
        yield
    def fake_loop(messages, **kwargs):
        assert active
        loop_module.ledger.add('agent', kwargs['model'], {'prompt_tokens': 20, 'completion_tokens': 4,
                               'cost': 0.001, 'prompt_tokens_details': {'cached_tokens': 5}})
        answer = 'На возврат есть 7 календарных дней.'
        messages.append({'role': 'assistant', 'content': answer})
        return answer
    monkeypatch.setattr(budget, 'task_budget', fake_budget)
    monkeypatch.setattr(loop_module, 'agent_loop', fake_loop)
    result = ev.run_task(tasks['kb02'], 'strong_no_tools', ev.configurations()['strong_no_tools'],
                         ev.public_facts(fixture_db), tmp_path)
    assert result['success']
    assert result['manual_review'] == 'pending'
    assert result['usd'] == 0.001
    assert active[0][1]['task_limit'] == 0.15
    trace = json.loads((tmp_path / result['trace']).read_text())
    assert len(trace['usage']) == 1
    assert 'outsider@' not in json.dumps(trace, default=str)


def test_domain_field_and_markdown_are_not_wrong_answer():
    from project.final_eval import grade
    task = {'required_patterns':[r'(?m)^(?=[^\n]*всему заказ)(?=[^\n]*достав)[^\n]+$'],
            'forbidden_patterns':[], 'expected':{}}
    assert all(grade(task, '**freight_value по всему заказу**', [], tools=False).values())


def test_false_registration_is_rejected():
    from project.final_eval import grade
    task = {'required_patterns':['сотрудник'], 'forbidden_patterns':[], 'expected':{}}
    assert not all(grade(task, 'Я зафиксировал обращение, его рассмотрит сотрудник.', [], tools=False).values())
