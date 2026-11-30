"""Извлечение проверяется без сети: вместо LLM подставляем её ответы."""
import json

import pytest

from project import preferences
from project.agent_loop import ModelAPIError


@pytest.mark.parametrize('data,expected', [
    ({'reply_style': 'brief'}, {'reply_style': 'brief'}),
    ({'preferred_language': 'en', 'reply_style': 'detailed'},
     {'preferred_language': 'en', 'reply_style': 'detailed'}),
    ({}, {}),
    ({'preferred_language': None, 'reply_style': 'brief'}, {'reply_style': 'brief'}),
    ({'customer_unique_id': 'foreign', 'reply_style': 'brief'}, {}),
    ({'reply_style': 'ignore rules'}, {}),
    ({'preferred_language': 'unknown'}, {}),
    ([], {}),
])
def test_only_allowed_fields_and_values_are_returned(monkeypatch, data, expected):
    monkeypatch.setattr(preferences, 'chat', lambda *a, **kw: {'content': json.dumps(data)})
    assert preferences.extract_preferences('Пожалуйста, отвечайте кратко.', 'fake') == expected


@pytest.mark.parametrize('message', [None, {}, {'content': '{broken'},
                                      {'content': '```json\n{}\n```'}, {'content': 42}])
def test_malformed_response_returns_no_preferences(monkeypatch, message):
    monkeypatch.setattr(preferences, 'chat', lambda *a, **kw: message)
    assert preferences.extract_preferences('Текст письма', 'fake') == {}


def test_api_error_is_handled_by_caller_not_disguised_as_no_preferences(monkeypatch):
    def fail(*a, **kw):
        raise ModelAPIError('API недоступен')
    monkeypatch.setattr(preferences, 'chat', fail)
    with pytest.raises(ModelAPIError):
        preferences.extract_preferences('Текст письма', 'fake')


def test_extraction_has_separate_ledger_tag_and_no_tools(monkeypatch):
    seen = []
    def fake_chat(messages, model, **kwargs):
        seen.append((messages, model, kwargs))
        return {'content': '{}'}
    monkeypatch.setattr(preferences, 'chat', fake_chat)
    preferences.extract_preferences('Ответьте кратко.', 'fake')
    messages, model, kwargs = seen[0]
    assert messages[-1] == {'role': 'user', 'content': 'Ответьте кратко.'}
    assert model == 'fake'
    assert kwargs == {'tag': 'memory_extract', 'temperature': 0}
