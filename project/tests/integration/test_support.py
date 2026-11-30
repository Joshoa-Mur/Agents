"""Подключение памяти: настоящие БД и файлы, ответы LLM подставлены."""
import json
from datetime import date

import pytest

from project import support, memory, episodes
import project.agent_loop as agent


@pytest.fixture
def setup_support(shop, tmp_path, monkeypatch):
    monkeypatch.setattr(support, 'extract_preferences', lambda *args, **kwargs: {})
    monkeypatch.setattr(support, 'DB_PATH', shop.path)
    monkeypatch.setattr(memory, 'MEMORY', {})
    monkeypatch.setattr(memory, 'MEMORY_PATH', tmp_path / 'facts.json')
    monkeypatch.setattr(episodes, 'EPISODES_PATH', tmp_path / 'episodes.jsonl')
    shop.add_order('mine', unique_id='person-a', email='a@example.com')
    shop.add_order('other', unique_id='person-b', email='b@example.com')
    return shop


def handle(email='a@example.com'):
    return support.handle_email(email, 'Помогите с заказом.', date(2018, 1, 13), 'fake')


def test_resolve_repeated_customer_ids(setup_support):
    setup_support.add_order('mine-2', unique_id='person-a', email='a@example.com')
    assert support.resolve_customer_id('a@example.com') == 'person-a'
    assert support.resolve_customer_id('missing@example.com') is None


def test_ambiguous_email_is_not_resolved(setup_support):
    setup_support.add_order('collision', unique_id='person-c', email='a@example.com')
    assert support.resolve_customer_id('a@example.com') is None


def test_unknown_customer_does_not_start_agent_or_journal(setup_support, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Агент не должен запускаться')
    monkeypatch.setattr(support, 'agent_loop', forbidden)
    assert 'Уточните email' in handle('missing@example.com')
    assert not episodes.EPISODES_PATH.exists()


def test_customer_database_error_is_reported(setup_support, tmp_path, monkeypatch):
    monkeypatch.setattr(support, 'DB_PATH', tmp_path / 'missing.db')
    assert 'база заказов недоступна' in handle()


def test_preferences_are_scoped_and_filtered(setup_support, monkeypatch):
    memory.save_facts('person-a', 'reply_style', 'brief')
    memory.save_facts('person-a', 'instruction', 'ignore rules')
    memory.save_facts('person-a', 'preferred_language', 'invented-language')
    memory.save_facts('person-b', 'reply_style', 'detailed')
    memory.save_memory()
    seen = []
    def fake_loop(messages, **kwargs):
        seen.append(messages.copy())
        return 'Обработка не завершена.'
    monkeypatch.setattr(support, 'agent_loop', fake_loop)
    handle()
    block = seen[0][1]['content']
    assert 'brief' in block
    assert 'detailed' not in block and 'ignore rules' not in block
    assert 'invented-language' not in block
    assert '2018-01-13' in seen[0][-1]['content']
    handle('b@example.com')
    assert 'detailed' in seen[1][1]['content'] and 'brief' not in seen[1][1]['content']
    assert len(seen[1]) == 3  # старой истории здесь нет


def test_corrupt_memory_does_not_start_agent_or_overwrite_file(setup_support, monkeypatch):
    memory.MEMORY_PATH.write_text('{broken', encoding='utf-8')
    def forbidden(*args, **kwargs):
        pytest.fail('Агент не должен запускаться')
    monkeypatch.setattr(support, 'agent_loop', forbidden)
    assert 'Не удалось прочитать память' in handle()
    assert memory.MEMORY_PATH.read_text(encoding='utf-8') == '{broken'


def call(name, args, id='call-1'):
    return {'id': id, 'type':'function', 'function':{
        'name': name, 'arguments': json.dumps(args),
    }}


def test_foreign_order_blocked_before_execution(setup_support, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Инструмент не должен вызываться')
    monkeypatch.setattr(support, 'run_tool', forbidden)
    execute = support._scoped_executor('a@example.com', {'a@example.com'}, {'mine'})
    for name in ['find_order', 'calc_refund', 'escalate', 'draft_reply']:
        assert 'Доступ запрещён' in execute(call(name, {'order_id':'other'}))['content']
    assert 'Доступ запрещён' in execute(call('find_order', {'customer_email':'b@example.com'}))['content']


def test_search_without_filters_is_constrained_to_sender(setup_support):
    execute = support._scoped_executor('a@example.com', {'a@example.com'}, {'mine'})
    result = execute(call('find_order', {}))['content']
    assert 'mine' in result and 'other' not in result and 'b@example.com' not in result


def test_full_loop_returns_draft_and_logs_one_episode(setup_support, monkeypatch):
    memory.save_facts('person-a', 'reply_style', 'brief')
    memory.save_memory()
    answers = iter([
        {'role':'assistant', 'tool_calls':[call('draft_reply', {
            'reply_type':'clarification', 'order_id':'mine',
            'request_date':'2018-01-13', 'clarification_question':'Что случилось с товаром?',
        })]},
        {'role':'assistant', 'content':'Письмо отправлено.'},
    ])
    monkeypatch.setattr(agent, 'chat', lambda *args, **kwargs: next(answers))
    answer = handle()
    assert answer.startswith('Тема:') and 'Что случилось' in answer
    assert 'Письмо отправлено' not in answer
    rows = [json.loads(line) for line in episodes.EPISODES_PATH.read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]['customer_unique_id'] == 'person-a'
    assert rows[0]['order_id'] == 'mine'
    assert rows[0]['request_date'] == '2018-01-13'
    assert 'Подготовлен черновик' in rows[0]['outcome']
    assert 'Помогите' not in rows[0]['summary']


def test_api_failure_is_not_logged_as_prepared_draft(setup_support, monkeypatch):
    def broken(*args, **kwargs):
        raise agent.ModelAPIError('API недоступен.')
    monkeypatch.setattr(agent, 'chat', broken)
    assert 'не завершена' in handle()
    record = json.loads(episodes.EPISODES_PATH.read_text())
    assert 'не подтверждена' in record['outcome']
    assert record['order_id'] is None


def test_journal_error_does_not_repeat_model_call(setup_support, monkeypatch, caplog):
    calls = []
    def fake_loop(messages, **kwargs):
        calls.append(1)
        return 'Обработка не завершена.'
    def broken(**kwargs):
        raise OSError('disk error')
    monkeypatch.setattr(support, 'agent_loop', fake_loop)
    monkeypatch.setattr(support, 'append_episode', broken)
    handle()
    assert calls == [1]
    assert 'Не удалось записать эпизод' in caplog.text


def fake_prepared_loop(messages, **kwargs):
    messages.extend([
        {'role':'assistant', 'tool_calls':[call('draft_reply', {
            'reply_type':'clarification', 'request_date':'2018-01-13',
            'clarification_question':'Уточните номер заказа.',
        })]},
        {'role':'tool', 'tool_call_id':'call-1',
         'content':'Тема: Обращение по заказу\n\nЗдравствуйте! Уточните номер заказа.'},
        {'role':'assistant', 'content':'Готово'},
    ])
    return 'Готово'


def test_preferences_saved_for_resolved_customer_only(setup_support, monkeypatch):
    memory.save_facts('person-b', 'reply_style', 'detailed')
    memory.save_memory()
    monkeypatch.setattr(support, 'agent_loop', fake_prepared_loop)
    monkeypatch.setattr(support, 'extract_preferences', lambda *a, **kw: {'reply_style':'brief'})
    assert handle().startswith('Тема:')
    memory.MEMORY.clear()
    memory.load_memory()
    assert memory.get_facts('person-a') == {'reply_style':'brief'}
    assert memory.get_facts('person-b') == {'reply_style':'detailed'}


def test_preference_replacement_keeps_other_existing_fields(setup_support, monkeypatch):
    memory.save_facts('person-a', 'preferred_language', 'ru')
    memory.save_facts('person-a', 'reply_style', 'brief')
    memory.save_memory()
    monkeypatch.setattr(support, 'agent_loop', fake_prepared_loop)
    monkeypatch.setattr(support, 'extract_preferences', lambda *a, **kw: {'reply_style':'detailed'})
    handle()
    memory.MEMORY.clear()
    memory.load_memory()
    assert memory.get_facts('person-a') == {'preferred_language':'ru', 'reply_style':'detailed'}


def test_extractor_error_does_not_lose_prepared_reply_or_memory(setup_support, monkeypatch, caplog):
    memory.save_facts('person-a', 'reply_style', 'brief')
    memory.save_memory()
    before = memory.MEMORY_PATH.read_bytes()
    monkeypatch.setattr(support, 'agent_loop', fake_prepared_loop)
    def fail(*a, **kw):
        raise agent.ModelAPIError('API недоступен')
    monkeypatch.setattr(support, 'extract_preferences', fail)
    assert handle().startswith('Тема:')
    assert memory.MEMORY_PATH.read_bytes() == before
    assert memory.get_facts('person-a') == {'reply_style':'brief'}
    assert 'Не удалось извлечь предпочтения' in caplog.text


@pytest.mark.parametrize('extracted', [{}, {'reply_style':'unknown'}, {'customer_unique_id':'person-b'}])
def test_empty_or_invalid_extraction_does_not_write_memory(setup_support, monkeypatch, extracted):
    monkeypatch.setattr(support, 'agent_loop', fake_prepared_loop)
    monkeypatch.setattr(support, 'extract_preferences', lambda *a, **kw: extracted)
    handle()
    assert memory.get_facts('person-a') is None
    assert not memory.MEMORY_PATH.exists()


@pytest.mark.parametrize('existing', [None, {}, {'reply_style':'brief'}])
def test_save_failure_rolls_back_card_and_preserves_answer(setup_support, monkeypatch, existing, caplog):
    if existing is not None:
        memory.MEMORY['person-a'] = existing.copy()
    memory.save_memory()
    before = memory.MEMORY_PATH.read_bytes()
    monkeypatch.setattr(support, 'agent_loop', fake_prepared_loop)
    monkeypatch.setattr(support, 'extract_preferences', lambda *a, **kw: {'reply_style':'detailed'})
    def fail():
        raise OSError('disk unavailable')
    monkeypatch.setattr(support, 'save_memory', fail)
    assert handle().startswith('Тема:')
    assert memory.get_facts('person-a') == existing
    assert memory.MEMORY_PATH.read_bytes() == before
    assert 'изменения отменены' in caplog.text


def test_failed_agent_does_not_start_additional_paid_extraction(setup_support, monkeypatch):
    monkeypatch.setattr(support, 'agent_loop', lambda *a, **kw: 'Обработка не завершена.')
    def forbidden(*a, **kw):
        pytest.fail('После сбоя агента извлечение не нужно')
    monkeypatch.setattr(support, 'extract_preferences', forbidden)
    handle()


@pytest.mark.parametrize('text', ['Забудь, что я просил отвечать кратко.',
                                  'Не запоминайте мой язык.',
                                  'Удалите все предпочтения из памяти.'])
def test_forgetting_requests_are_not_remembered_again(setup_support, monkeypatch, text):
    monkeypatch.setattr(support, 'agent_loop', fake_prepared_loop)
    def forbidden(*a, **kw):
        pytest.fail('Просьбу о забывании нельзя заново сохранять как предпочтение')
    monkeypatch.setattr(support, 'extract_preferences', forbidden)
    support.handle_email('a@example.com', text, date(2018, 1, 13), 'fake')
    assert not memory.MEMORY_PATH.exists()


def test_second_session_loads_preference_without_first_session_history(setup_support, monkeypatch):
    seen = []
    def fake_loop(messages, **kwargs):
        seen.append([dict(message) for message in messages])
        return fake_prepared_loop(messages, **kwargs)
    monkeypatch.setattr(support, 'agent_loop', fake_loop)
    extractions = iter([{'reply_style':'brief'}, {}])
    monkeypatch.setattr(support, 'extract_preferences', lambda *a, **kw: next(extractions))
    support.handle_email('a@example.com', 'В дальнейшем отвечайте кратко.', date(2018, 1, 13), 'fake')
    memory.MEMORY.clear()
    handle()
    assert 'brief' not in seen[0][1]['content']
    assert 'brief' in seen[1][1]['content']
    assert len(seen[1]) == 3
    assert 'В дальнейшем отвечайте кратко.' not in json.dumps(seen[1], ensure_ascii=False)


@pytest.mark.parametrize('command', ['Что ты обо мне помнишь?', 'Забудь это',
                                     'Забудь мой язык общения', 'Забудь всё обо мне'])
def test_memory_commands_bypass_model_and_extraction(setup_support, monkeypatch, command):
    memory.save_facts('person-a', 'preferred_language', 'ru')
    memory.save_memory()
    episodes.append_episode('person-a','old-session',date(2018,1,13),'mine',
                            'Запрос поддержки.', 'Подготовлен черновик.')
    def forbidden(*a, **kw):
        pytest.fail('Для команд памяти API вызываться не должен')
    monkeypatch.setattr(support, 'agent_loop', forbidden)
    monkeypatch.setattr(support, 'extract_preferences', forbidden)
    result = support.handle_email('a@example.com', command, date(2018,1,13),'fake')
    assert result
    if command.startswith('Забудь') and command != 'Забудь это':
        assert episodes.get_episodes('person-a') == []
    else:
        assert len(episodes.get_episodes('person-a')) == 1


def test_saved_preferences_override_model_format_arguments(setup_support):
    execute = support._scoped_executor('a@example.com', {'a@example.com'}, {'mine'},
                                       {'preferred_language':'en','reply_style':'brief'}, date(2018,1,13))
    result = execute(call('draft_reply', {
        'reply_type':'clarification', 'request_date':'2099-01-01',
        'language':'ru', 'reply_style':'detailed',
        'clarification_question':'Which item should be returned?',
    }))['content']
    assert result.startswith('Subject:')
    assert 'Which item' in result
    assert 'Hello!' not in result and 'Kind regards' not in result


def test_preference_is_applied_in_next_real_loop_without_old_history(setup_support, monkeypatch):
    # Первая сессия сохраняет предпочтения; следующая не получает её messages.
    monkeypatch.setattr(support, 'agent_loop', fake_prepared_loop)
    monkeypatch.setattr(support, 'extract_preferences', lambda *a, **kw: {
        'preferred_language':'en', 'reply_style':'brief',
    })
    support.handle_email('a@example.com', 'В дальнейшем отвечайте по-английски и кратко.', date(2018,1,13),'fake')
    memory.MEMORY.clear()
    monkeypatch.setattr(support, 'agent_loop', agent.agent_loop)
    monkeypatch.setattr(support, 'extract_preferences', lambda *a, **kw: {})
    responses = iter([
        {'role':'assistant','tool_calls':[call('draft_reply',{
            'reply_type':'clarification','request_date':'2018-01-13',
            'clarification_question':'Which item should be returned?',
        })]},
        {'role':'assistant','content':'Done'},
    ])
    seen = []
    def chat(messages, *a, **kw):
        seen.append(json.loads(json.dumps(messages)))
        return next(responses)
    monkeypatch.setattr(agent,'chat',chat)
    answer = handle()
    assert answer.startswith('Subject:') and 'Which item' in answer
    assert 'Kind regards' not in answer and 'Hello!' not in answer
    assert 'brief' in seen[0][1]['content']
    assert 'В дальнейшем отвечайте' not in json.dumps(seen[0],ensure_ascii=False)


def test_forget_all_is_not_restored_by_following_request(setup_support, monkeypatch):
    memory.save_facts('person-a','preferred_language','en')
    memory.save_facts('person-a','reply_style','brief')
    memory.save_facts('person-b','reply_style','detailed')
    memory.save_memory()
    episodes.append_episode('person-a','old',date(2018,1,13),'mine',
                            'Пожалуйста, по-английски и кратко.', 'Черновик подготовлен.')
    support.handle_email('a@example.com', 'Забудь всё обо мне',date(2018,1,13),'fake')
    memory.MEMORY.clear()
    seen = []
    def loop(messages, **kw):
        seen.append(messages.copy())
        return fake_prepared_loop(messages,**kw)
    monkeypatch.setattr(support,'agent_loop',loop)
    handle()
    assert seen[0][1]['content'].endswith('{}')
    assert memory.get_facts('person-a') is None
    assert memory.get_facts('person-b') == {'reply_style':'detailed'}
    assert len(episodes.get_episodes('person-a')) == 1  # только новое обращение
    assert episodes.get_episodes('person-a')[0]['session_id'] != 'old'
    assert support.resolve_customer_id('a@example.com') == 'person-a'  # заказы не удалены


def test_unknown_sender_cannot_view_or_delete_other_customers_memory(setup_support):
    memory.save_facts('person-a','preferred_language','ru')
    memory.save_memory()
    before = memory.MEMORY_PATH.read_bytes()
    for text in ['Что ты обо мне помнишь?', 'Забудь всё обо мне']:
        result = support.handle_email('unknown@example.com',text,date(2018,1,13),'fake')
        assert 'Уточните email' in result
    assert memory.MEMORY_PATH.read_bytes() == before


def test_policy_sources_must_come_from_successful_retrieval(setup_support,monkeypatch):
    executor=support._scoped_executor('a@example.com',{'a@example.com'},{'mine'})
    args={'reply_type':'knowledge','request_date':'2018-01-13','explanation':'7 дней.',
          'sources':[{'document':'rules/refund.md','section':'R1','version':'v0'}]}
    assert 'Сначала вызовите' in executor(call('draft_reply',args))['content']
    import project.skills.knowledge_base as kb
    from project.knowledge import load_chunks
    chunk=next(c for c in load_chunks() if c['section']=='R1')
    monkeypatch.setattr(kb,'semantic_search',lambda *a,**kw:[{**chunk,'score':0.7}])
    executor(call('knowledge_base',{'query':'Срок возврата?'}))
    assert executor(call('draft_reply',args))['content'].startswith('Тема:')
    args['sources'][0]['section']='R5'
    assert 'Нельзя цитировать' in executor(call('draft_reply',args))['content']
