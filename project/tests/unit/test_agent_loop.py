from copy import deepcopy
from types import SimpleNamespace

import pytest

import project.agent_loop as agent


def tool_call(id='call_1', name='draft_reply', arguments=None):
    return {'id': id, 'type': 'function', 'function': {
        'name': name, 'arguments': arguments or '{"reply_type":"clarification","request_date":"2018-01-13","clarification_question":"Номер заказа?"}'}}


@pytest.fixture
def history():
    return [{'role': 'user', 'content': 'Помогите с заказом.'}]


def responses(monkeypatch, *messages):
    pending = iter(messages)
    requests = []
    def fake_chat(history, model, **kwargs):
        requests.append((deepcopy(history), kwargs))
        return next(pending)
    monkeypatch.setattr(agent, 'chat', fake_chat)
    return requests


def test_final_answer_without_tools(monkeypatch, history):
    calls = responses(monkeypatch, {'role':'assistant','content':'Здравствуйте!'})
    assert agent.agent_loop(history, 'fake', tool_names=[]) == 'Здравствуйте!'
    assert len(calls) == 1 and calls[0][1]['tools'] is None


def test_real_tool_then_final_answer(monkeypatch, history):
    calls = responses(monkeypatch,
        {'role':'assistant','content':None,'tool_calls':[tool_call()]},
        {'role':'assistant','content':'Уточните номер заказа.'})
    assert agent.agent_loop(history, 'fake') == 'Уточните номер заказа.'
    sent = calls[1][0]
    assert [m['role'] for m in sent] == ['user', 'assistant', 'tool']
    assert sent[-1]['tool_call_id'] == 'call_1'
    assert 'Номер заказа?' in sent[-1]['content']


def test_all_calls_get_results_before_next_request(monkeypatch, history):
    calls = responses(monkeypatch,
        {'role':'assistant','tool_calls':[tool_call(), tool_call('call_2', 'missing')]},
        {'role':'assistant','content':'Готово'})
    assert agent.agent_loop(history, 'fake') == 'Готово'
    assert [m['tool_call_id'] for m in calls[1][0] if m['role']=='tool'] == ['call_1','call_2']


def test_restricted_tool_not_executed(monkeypatch, history):
    responses(monkeypatch, {'role':'assistant','tool_calls':[tool_call()]})
    def forbidden(call):
        pytest.fail('Не разрешённый инструмент не должен выполняться')
    monkeypatch.setattr(agent, 'run_tool', forbidden)
    agent.agent_loop(history, 'fake', tool_names=[], max_steps=1)
    assert 'недоступен' in history[-1]['content']


def test_repeat_detected_despite_different_json_spacing(monkeypatch, history):
    responses(monkeypatch,
        {'role':'assistant','tool_calls':[tool_call(arguments='{"x":1,"y":2}')]},
        {'role':'assistant','tool_calls':[tool_call('call_2', arguments='{"y": 2, "x": 1}')]},
        {'role':'assistant','tool_calls':[tool_call('call_3', arguments='{"x": 1, "y": 2}')]})
    executed = []
    def fake_tool(call):
        executed.append(call)
        return {'role':'tool','tool_call_id':call['id'],'content':'done'}
    monkeypatch.setattr(agent, 'run_tool', fake_tool)
    assert 'повторяет' in agent.agent_loop(history, 'fake')
    assert len(executed) == 1
    assert history[-1]['tool_call_id'] == 'call_3'


def test_one_repeat_uses_cached_result_and_can_finish(monkeypatch, history):
    sent = responses(monkeypatch,
        {'role':'assistant','tool_calls':[tool_call(name='check_order_status')]},
        {'role':'assistant','tool_calls':[tool_call('call_2', name='check_order_status')]},
        {'role':'assistant','content':'Статус проверен'})
    executed = []
    def execute(call):
        executed.append(call)
        return {'role':'tool','tool_call_id':call['id'],'content':'delivered'}
    assert agent.agent_loop(history,'fake',tool_executor=execute) == 'Статус проверен'
    assert len(executed) == 1
    assert sent[-1][0][-1]['content'] == 'delivered'
    assert sent[-1][0][-1]['tool_call_id'] == 'call_2'


def test_draft_retry_after_knowledge_is_not_stale_cache(monkeypatch, history):
    responses(monkeypatch,
        {'role':'assistant','tool_calls':[tool_call()]},
        {'role':'assistant','tool_calls':[tool_call('lookup', name='knowledge_base')]},
        {'role':'assistant','tool_calls':[tool_call('retry')]},
        {'role':'assistant','content':'Готово'})
    checked = False
    drafts = []
    def execute(call):
        nonlocal checked
        if call['function']['name'] == 'knowledge_base':
            checked = True
            content = 'Правило найдено'
        else:
            drafts.append(checked)
            content = 'Готовый черновик' if checked else 'Сначала knowledge_base'
        return {'role':'tool','tool_call_id':call['id'],'content':content}
    assert agent.agent_loop(history,'fake',tool_executor=execute) == 'Готово'
    assert drafts == [False, True]


def test_step_limit_keeps_history_protocol_complete(monkeypatch, history):
    calls = responses(monkeypatch, {'role':'assistant','tool_calls':[tool_call()]})
    assert 'лимит шагов' in agent.agent_loop(history, 'fake', max_steps=1)
    assert len(calls) == 1 and history[-1]['role'] == 'tool'


def test_api_error_does_not_destroy_history(monkeypatch, history):
    def broken(*args, **kwargs):
        raise RuntimeError('API failed')
    monkeypatch.setattr(agent, 'chat', broken)
    original = deepcopy(history)
    assert 'не завершена' in agent.agent_loop(history, 'fake')
    assert history == original


def test_invalid_tool_call_does_not_pollute_history(monkeypatch, history):
    responses(monkeypatch, {'role':'assistant','tool_calls':[{'function':{}}]})
    assert 'некорректный вызов' in agent.agent_loop(history, 'fake')
    assert len(history) == 1


@pytest.mark.parametrize('kwargs', [{'max_steps':0}, {'tool_names':['missing']}])
def test_invalid_configuration(history, kwargs):
    with pytest.raises(ValueError):
        agent.agent_loop(history, 'fake', **kwargs)


def test_chat_request_and_usage(monkeypatch, history):
    bodies = []
    def fake_post(body):
        bodies.append(body)
        return {'choices':[{'message':{'role':'assistant','content':'ok'}}],
                'usage':{'prompt_tokens':10,'completion_tokens':3,'cost':0.001}}
    monkeypatch.setattr(agent, 'post_with_retry', fake_post)
    journal = agent.Ledger()
    monkeypatch.setattr(agent, 'ledger', journal)
    assert agent.chat(history, 'fake', tools=[{'type':'function'}], temperature=0)['content'] == 'ok'
    assert bodies[0]['temperature'] == 0 and bodies[0]['tool_choice'] == 'auto'
    assert journal.total == 0.001
    assert journal.table()[0]['prompt'] == 10


def test_unknown_cost_is_not_reported_as_free():
    journal = agent.Ledger()
    journal.add('agent','fake',{})
    assert journal.total is None and journal.table()[0]['cost'] is None


def test_http_retry_without_network(monkeypatch):
    monkeypatch.setattr(agent, 'load_dotenv', lambda *a: None)
    monkeypatch.setenv('OPENROUTER_API_KEY','test-key')
    attempts = iter([SimpleNamespace(status_code=429),
                     SimpleNamespace(status_code=200, json=lambda: {'ok':True})])
    monkeypatch.setattr(agent.requests, 'post', lambda *a, **kw: next(attempts))
    monkeypatch.setattr(agent.time, 'sleep', lambda seconds: None)
    assert agent.post_with_retry({}) == {'ok':True}


def test_missing_api_key(monkeypatch):
    monkeypatch.setattr(agent, 'load_dotenv', lambda *a: None)
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    with pytest.raises(RuntimeError, match='OPENROUTER_API_KEY'):
        agent.post_with_retry({})


def test_safe_api_diagnostic_is_visible_in_loop(monkeypatch, history):
    def broken(*args, **kwargs):
        raise agent.ModelAPIError('API модели вернул HTTP 400. Проверьте идентификатор модели.')
    monkeypatch.setattr(agent, 'chat', broken)
    result = agent.agent_loop(history, 'fake')
    assert 'HTTP 400' in result and 'идентификатор модели' in result


def test_http_error_does_not_expose_response_body(monkeypatch):
    monkeypatch.setattr(agent, 'load_dotenv', lambda *a: None)
    monkeypatch.setenv('OPENROUTER_API_KEY', 'secret-test-key')
    monkeypatch.setattr(agent.requests, 'post', lambda *a, **kw: SimpleNamespace(
        status_code=401, text='secret-test-key sensitive response'))
    with pytest.raises(agent.ModelAPIError) as error:
        agent.post_with_retry({})
    assert 'HTTP 401' in str(error.value)
    assert 'secret-test-key' not in str(error.value)
