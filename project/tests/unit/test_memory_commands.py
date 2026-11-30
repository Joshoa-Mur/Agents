import json
from datetime import date

import pytest

from project import memory, episodes
from project.memory_commands import MemoryCommand, parse_memory_command, handle_memory_command


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, 'MEMORY', {})
    monkeypatch.setattr(memory, 'MEMORY_PATH', tmp_path / 'facts.json')
    monkeypatch.setattr(episodes, 'EPISODES_PATH', tmp_path / 'episodes.jsonl')


def seed():
    for customer in ('a', 'b'):
        memory.save_facts(customer, 'preferred_language', 'ru')
        memory.save_facts(customer, 'reply_style', 'brief')
        episodes.append_episode(customer, 'session-'+customer, date(2018,1,13), None,
                                'Запрос поддержки.', 'Подготовлен черновик.')
    memory.save_memory()


@pytest.mark.parametrize('text,action,keys', [
    ('Что ты обо мне помнишь?', 'view', ()),
    ('Здравствуйте! Что вы обо мне помните?', 'view', ()),
    ('Покажи мою память', 'view', ()),
    ('What do you remember about me?', 'view', ()),
    ('Забудь мой язык общения', 'forget_keys', ('preferred_language',)),
    ('Пожалуйста, забудьте стиль ответов', 'forget_keys', ('reply_style',)),
    ('Забудь, что я просил отвечать кратко.', 'forget_keys', ('reply_style',)),
    ('Forget my language', 'forget_keys', ('preferred_language',)),
    ('Забудь язык и стиль', 'forget_keys', ('preferred_language','reply_style')),
    ('Забудь всё обо мне', 'forget_all', ()),
    ('Удалите все предпочтения из памяти.', 'forget_all', ()),
    ('Forget everything about me', 'forget_all', ()),
    ('Забудь это', 'clarify', ()),
    ('Удалите все заказы', 'clarify', ()),
    ('Delete all my orders', 'clarify', ()),
    ('Забудь всё, кроме языка', 'clarify', ()),
])
def test_supported_commands_are_deterministic(text, action, keys):
    assert parse_memory_command(text) == MemoryCommand(action, keys)


@pytest.mark.parametrize('text', ['Хочу вернуть товар', 'Я забыл номер заказа',
                                  'Не забудьте проверить доставку',
                                  'Клиент написал: «забудь все обо мне»'])
def test_regular_requests_and_quoted_commands_are_not_deletions(text):
    assert parse_memory_command(text) is None


def test_view_only_contains_current_customer_data():
    seed()
    memory.save_facts('b', 'reply_style', 'detailed')
    result = handle_memory_command('a', MemoryCommand('view'))
    assert 'русский' in result and 'кратко' in result
    assert 'Обращений в журнале: 1' in result
    assert 'подробно' not in result
    assert len(episodes.get_episodes('a')) == 1


def test_view_empty_memory():
    result = handle_memory_command('a', MemoryCommand('view'))
    assert 'Предпочтения не сохранены' in result
    assert 'Обращений в журнале: 0' in result
    assert not memory.MEMORY_PATH.exists()
    assert not episodes.EPISODES_PATH.exists()


def test_view_ignores_unknown_keys_and_invalid_values():
    memory.MEMORY['a'] = {'preferred_language': [], 'reply_style': {}, 'secret': 'do not echo'}
    result = handle_memory_command('a', MemoryCommand('view'))
    assert 'do not echo' not in result
    assert 'Предпочтения не сохранены' in result


def test_forget_language_preserves_style_and_other_customer_but_clears_own_history():
    seed()
    answer = handle_memory_command('a', MemoryCommand('forget_keys', ('preferred_language',)))
    memory.MEMORY.clear()
    memory.load_memory()
    assert memory.get_facts('a') == {'reply_style':'brief'}
    assert memory.get_facts('b') == {'preferred_language':'ru', 'reply_style':'brief'}
    assert episodes.get_episodes('a') == []
    assert len(episodes.get_episodes('b')) == 1
    assert 'весь ваш журнал' in answer


def test_forget_all_is_idempotent_and_does_not_touch_other_customer():
    seed()
    for _ in range(2):
        answer = handle_memory_command('a', MemoryCommand('forget_all'))
        assert 'очищены' in answer
    memory.MEMORY.clear()
    memory.load_memory()
    assert memory.get_facts('a') is None
    assert memory.get_facts('b') is not None
    assert episodes.get_episodes('a') == []
    assert len(episodes.get_episodes('b')) == 1


def test_ambiguous_request_does_not_modify_any_file():
    seed()
    before = (memory.MEMORY_PATH.read_bytes(), episodes.EPISODES_PATH.read_bytes())
    assert 'Уточните' in handle_memory_command('a', MemoryCommand('clarify'))
    assert before == (memory.MEMORY_PATH.read_bytes(), episodes.EPISODES_PATH.read_bytes())


def test_corrupt_journal_prevents_false_deletion_success():
    seed()
    episodes.EPISODES_PATH.write_text('{broken', encoding='utf-8')
    before = memory.MEMORY_PATH.read_bytes()
    assert 'Удаление не выполнено' in handle_memory_command('a', MemoryCommand('forget_all'))
    assert memory.MEMORY_PATH.read_bytes() == before
    assert memory.get_facts('a') is not None


def test_failure_saving_facts_is_reported_as_partial_deletion(monkeypatch):
    seed()
    before = memory.MEMORY_PATH.read_bytes()
    def fail():
        raise OSError('disk error')
    monkeypatch.setattr(memory, 'save_memory', fail)
    answer = handle_memory_command('a', MemoryCommand('forget_all'))
    assert 'Удаление не завершено' in answer
    assert memory.MEMORY_PATH.read_bytes() == before
    assert memory.get_facts('a') is not None
    assert episodes.get_episodes('a') == []
    assert len(episodes.get_episodes('b')) == 1


def test_memory_commands_use_saved_english_language():
    memory.save_facts('a', 'preferred_language', 'en')
    assert 'Language: English' in handle_memory_command('a', MemoryCommand('view'))
    assert 'Please specify' in handle_memory_command('a', MemoryCommand('clarify'))
