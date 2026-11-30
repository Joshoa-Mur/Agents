"""Факты клиента: тестовые файлы и словарь изолированы для каждого теста."""
import json

import pytest

from project import memory


@pytest.fixture(autouse=True)
def isolated_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, 'MEMORY', {})
    monkeypatch.setattr(memory, 'MEMORY_PATH', tmp_path / 'memory' / 'facts.json')


def test_first_launch_has_no_facts_and_does_not_create_file():
    memory.load_memory()
    assert memory.get_facts('client-a') is None
    assert not memory.MEMORY_PATH.exists()


def test_preference_is_replaced_without_losing_other_facts():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.save_facts('client-a', 'reply_style', 'brief')
    memory.save_facts('client-a', 'preferred_language', 'en')
    assert memory.get_facts('client-a') == {
        'preferred_language': 'en', 'reply_style': 'brief',
    }


def test_customer_data_is_isolated():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.save_facts('client-b', 'preferred_language', 'en')
    memory.save_facts('client-a', 'preferred_language', 'fr')
    assert memory.get_facts('client-b') == {'preferred_language': 'en'}
    assert memory.get_facts('client-missing') is None


def test_returned_card_cannot_modify_stored_preferences():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    facts = memory.get_facts('client-a')
    facts['preferred_language'] = 'en'
    facts['reply_style'] = 'brief'
    assert memory.get_facts('client-a') == {'preferred_language': 'ru'}


def test_delete_one_fact_keeps_other_facts_and_customers():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.save_facts('client-a', 'reply_style', 'brief')
    memory.save_facts('client-b', 'preferred_language', 'en')
    memory.delete_fact('client-a', 'preferred_language')
    assert memory.get_facts('client-a') == {'reply_style': 'brief'}
    assert memory.get_facts('client-b') == {'preferred_language': 'en'}


def test_delete_all_does_not_delete_another_customer():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.save_facts('client-b', 'preferred_language', 'en')
    memory.delete_all('client-a')
    assert memory.get_facts('client-a') is None
    assert memory.get_facts('client-b') == {'preferred_language': 'en'}


def test_deleting_missing_customer_or_fact_is_safe():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.delete_fact('missing', 'preferred_language')
    memory.delete_fact('client-a', 'missing')
    memory.delete_all('missing')
    assert memory.get_facts('client-a') == {'preferred_language': 'ru'}


def test_save_and_load_restore_unicode_facts():
    memory.save_facts('client-a', 'reply_style', 'Кратко, пожалуйста')
    memory.save_memory()
    memory.MEMORY.clear()
    memory.load_memory()
    assert memory.get_facts('client-a') == {'reply_style': 'Кратко, пожалуйста'}
    assert json.loads(memory.MEMORY_PATH.read_text(encoding='utf-8')) == memory.MEMORY


def test_load_replaces_stale_in_memory_cards():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.save_memory()
    memory.save_facts('not-on-disk', 'preferred_language', 'en')
    memory.load_memory()
    assert memory.get_facts('not-on-disk') is None
    assert memory.get_facts('client-a') == {'preferred_language': 'ru'}


def test_deletions_stay_deleted_after_reload():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.save_facts('client-a', 'reply_style', 'brief')
    memory.save_facts('client-b', 'preferred_language', 'en')
    memory.save_memory()
    memory.delete_fact('client-a', 'preferred_language')
    memory.delete_all('client-b')
    memory.save_memory()
    memory.MEMORY.clear()
    memory.load_memory()
    assert memory.get_facts('client-a') == {'reply_style': 'brief'}
    assert memory.get_facts('client-b') is None


@pytest.mark.parametrize('content', ['{broken', '[]', 'null', '{"client-a": []}'])
def test_corrupt_file_is_reported_without_losing_current_memory(content):
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.MEMORY_PATH.parent.mkdir(parents=True)
    memory.MEMORY_PATH.write_text(content, encoding='utf-8')
    with pytest.raises(ValueError):
        memory.load_memory()
    assert memory.get_facts('client-a') == {'preferred_language': 'ru'}
    assert memory.MEMORY_PATH.read_text(encoding='utf-8') == content


def test_empty_memory_can_be_saved_and_restored():
    memory.save_memory()
    memory.load_memory()
    assert json.loads(memory.MEMORY_PATH.read_text(encoding='utf-8')) == {}


def test_write_error_is_not_silently_ignored():
    memory.MEMORY_PATH.parent.write_text('not a directory', encoding='utf-8')
    memory.save_facts('client-a', 'preferred_language', 'ru')
    with pytest.raises(OSError):
        memory.save_memory()
    assert memory.get_facts('client-a') == {'preferred_language': 'ru'}


def test_missing_file_clears_stale_memory_from_previous_request():
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.load_memory()
    assert memory.get_facts('client-a') is None


def test_failed_atomic_replace_preserves_previous_file(monkeypatch):
    memory.save_facts('client-a', 'preferred_language', 'ru')
    memory.save_memory()
    before = memory.MEMORY_PATH.read_bytes()
    memory.save_facts('client-a', 'preferred_language', 'en')
    def fail(*args):
        raise OSError('replace failed')
    monkeypatch.setattr(memory.os, 'replace', fail)
    with pytest.raises(OSError):
        memory.save_memory()
    assert memory.MEMORY_PATH.read_bytes() == before
    assert list(memory.MEMORY_PATH.parent.glob('*.tmp')) == []
