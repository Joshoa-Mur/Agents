import json
from decimal import Decimal

import pytest

from project.budget import BudgetExceeded, TaskBudget, task_budget, CURRENT_BUDGET
from project.context import compact_messages
from project.result_checks import ResultChecks
from project.usage import Ledger


def test_budget_reserves_before_call_and_preserves_unknown_charge(tmp_path, monkeypatch):
    monkeypatch.setattr('project.budget.load_prices', lambda: {'fake': {
        'prompt': .000001, 'completion': .000002, 'input_cache_write': 0, 'request': 0}})
    b = TaskBudget('task', .02, .03, tmp_path)
    reserved = b.reserve({'model': 'fake', 'messages': [{'role':'user','content':'Hi'}], 'max_tokens':10})
    b.settle(reserved)
    assert b.reserved == reserved.amount
    with pytest.raises(BudgetExceeded):
        b.reserve({'model':'fake', 'messages':[{'role':'user','content':'x' * 100000}]})
    assert b.reserved == reserved.amount


def test_daily_budget_is_shared_between_tasks(tmp_path, monkeypatch):
    monkeypatch.setattr('project.budget.load_prices', lambda: {'fake': {
        'prompt': .000001, 'completion': 0, 'input_cache_write': 0, 'request': 0}})
    first = TaskBudget('one', 1, .002, tmp_path)
    first.reserve({'model':'fake','messages':[]})
    second = TaskBudget('two', 1, .002, tmp_path)
    with pytest.raises(BudgetExceeded):
        second.reserve({'model':'fake','messages':[]})


def test_rejected_request_is_released_and_context_restored(tmp_path, monkeypatch):
    monkeypatch.setattr('project.budget.load_prices', lambda: {'fake': {
        'prompt': .000001, 'completion': 0, 'input_cache_write': 0, 'request': 0}})
    with task_budget('one', log_dir=tmp_path) as b:
        reserved = b.reserve({'model':'fake','messages':[]})
        b.settle(reserved, rejected=True)
        assert b.reserved == 0
        Ledger().add('agent','fake',{'cost':0, 'prompt_tokens':100,
                    'prompt_tokens_details':{'cached_tokens':80}})
    assert CURRENT_BUDGET.get() is None
    assert 'cached_tokens' in (tmp_path/'calls.jsonl').read_text()


def test_context_keeps_protocol_and_original_trace():
    payload = json.dumps({'status':'retrieved','matches':[{
        'text':'x'*4000,'section':'R1','document':'rules/refund.md','version':'v0'}]})
    messages = [{'role':'assistant','tool_calls':[{'id':'one'}]},
                {'role':'tool','tool_call_id':'one','content':payload}]
    compact = compact_messages(messages, keep_recent_tools=0)
    assert compact[1]['tool_call_id'] == 'one'
    assert len(compact[1]['content']) < len(payload)
    assert messages[1]['content'] == payload


def test_financial_hook_checks_amount_and_approval():
    checks = ResultChecks()
    args = {'reply_type':'refund', 'order_id':'order', 'refund_amount':'450.00',
            'refund_status':'needs_approval'}
    assert 'Сначала' in checks.before('draft_reply', args)
    checks.after('calc_refund', {'order_id':'order'},
                 'Итого по рассчитанным компонентам: 450.00 BRL.\nСтатус расчёта: needs_approval.')
    assert 'эскал' in checks.before('draft_reply', args) or 'escalate' in checks.before('draft_reply', args)
    checks.after('escalate', {'order_id':'order','reason':'damaged_product'}, 'Статус: prepared.')
    assert checks.before('draft_reply', args)
    checks.after('escalate', {'order_id':'order','reason':'refund_approval'}, 'Статус: prepared.')
    assert checks.before('draft_reply', args) is None
    args['refund_amount'] = '451.00'
    assert 'не совпадает' in checks.before('draft_reply', args)


def test_secrets_are_removed_without_destroying_order_id():
    from project.privacy import redact_sensitive
    result = redact_sensitive('Заказ demo-order-01, пароль: test123, карта 4111 1111 1111 1111; sk-or-v1-' + 'x'*40)
    assert 'test123' not in result
    assert '4111' not in result
    assert 'x'*40 not in result
    assert 'demo-order-01' in result


@pytest.mark.parametrize('limit', [float('nan'), float('inf'), 0, -1])
def test_nonfinite_budget_is_rejected(tmp_path, limit):
    with pytest.raises(ValueError):
        TaskBudget('bad', limit, 3, tmp_path)


def test_failed_recalculation_invalidates_previous_amount():
    checks = ResultChecks()
    args = {'order_id':'order','reply_type':'refund','refund_status':'calculated','refund_amount':'10.00'}
    checks.after('calc_refund', args, 'Итого по рассчитанным компонентам: 10.00 BRL.\nСтатус расчёта: calculated.')
    assert checks.before('draft_reply', args) is None
    checks.after('calc_refund', args, 'Заказ не найден.')
    assert checks.before('draft_reply', args) is not None


def test_settlement_after_midnight_keeps_original_day(tmp_path, monkeypatch):
    monkeypatch.setattr('project.budget.load_prices', lambda: {'fake': {
        'prompt': .000001, 'completion':0,'input_cache_write':0,'request':0}})
    monkeypatch.setattr('project.budget.utc_day', lambda:'2026-11-30')
    first = TaskBudget('one',1,1,tmp_path)
    receipt = first.reserve({'model':'fake','messages':[]})
    monkeypatch.setattr('project.budget.utc_day', lambda:'2026-12-01')
    second = TaskBudget('two',1,1,tmp_path)
    new_receipt = second.reserve({'model':'fake','messages':[]})
    first.settle(receipt, {'cost':0.0001})
    days = json.loads((tmp_path/'daily.json').read_text())
    assert days['2026-12-01'] == new_receipt.amount
    assert days['2026-11-30'] == pytest.approx(.0001)


def test_catalog_without_required_prices_is_not_free(monkeypatch):
    from types import SimpleNamespace
    from project import budget
    monkeypatch.setattr(budget, '_PRICES', {})
    data = {'data':[{'id':'unknown', 'pricing':{}}, {'id':'known-free', 'pricing':{'prompt':'0','completion':'0'}}]}
    monkeypatch.setattr(budget.requests, 'get', lambda *a, **k: SimpleNamespace(
        raise_for_status=lambda:None, json=lambda:data))
    prices = budget.load_prices()
    assert 'unknown' not in prices
    assert prices['known-free']['prompt'] == 0


def test_missing_order_binds_only_unique_verified_calculation():
    checks = ResultChecks()
    checks.after('calc_refund', {'order_id':'one'},
                 'Итого по рассчитанным компонентам: 0.00 BRL.\nСтатус расчёта: not_calculated.')
    args = {'reply_type':'refund','refund_amount':'0.00','refund_status':'not_calculated'}
    assert checks.before('draft_reply', args) is None
    assert args['order_id'] == 'one'
    wrong = {**args, 'refund_amount':'100.00'}
    assert 'не совпадает' in checks.before('draft_reply', wrong)
    checks.after('calc_refund', {'order_id':'two'},
                 'Итого по рассчитанным компонентам: 0.00 BRL.\nСтатус расчёта: not_calculated.')
    ambiguous = {key:value for key,value in args.items() if key != 'order_id'}
    assert 'несколько' in checks.before('draft_reply', ambiguous)
    assert 'order_id' not in ambiguous
