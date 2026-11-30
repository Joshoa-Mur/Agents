"""Эпизоды: формат JSONL и сохранность ранее записанных событий."""
import json
from datetime import date, datetime, timezone

import pytest

from project import episodes


@pytest.fixture(autouse=True)
def isolated_journal(tmp_path, monkeypatch):
    monkeypatch.setattr(episodes, 'EPISODES_PATH', tmp_path / 'memory' / 'episodes.jsonl')


def append(**changes):
    data = dict(customer_unique_id='client-a', session_id='session-1',
                request_date=date(2018, 1, 18), order_id='order-1',
                summary='Клиент хочет вернуть товар.',
                outcome='Отказ: прошло 8 дней. Подготовлен черновик.')
    episodes.append_episode(**(data | changes))
    return data


def read_records():
    return [json.loads(line) for line in episodes.EPISODES_PATH.read_text(encoding='utf-8').splitlines()]


def test_episode_preserves_customer_order_and_actual_outcome():
    expected = append()
    record, = read_records()
    for key, value in expected.items():
        assert record[key] == (value.isoformat() if isinstance(value, date) else value)
    assert episodes.EPISODES_PATH.read_bytes().endswith(b'\n')


def test_two_sessions_append_without_overwriting_first_episode():
    append()
    first_line = episodes.EPISODES_PATH.read_text(encoding='utf-8')
    append(session_id='session-2', outcome='Подготовлено обращение сотруднику.')
    assert episodes.EPISODES_PATH.read_text(encoding='utf-8').startswith(first_line)
    records = read_records()
    assert [row['session_id'] for row in records] == ['session-1', 'session-2']
    assert records[0]['outcome'] != records[1]['outcome']


def test_request_date_and_recording_time_are_distinct():
    before = datetime.now(timezone.utc)
    append(request_date=date(2017, 10, 11))
    after = datetime.now(timezone.utc)
    record, = read_records()
    recorded = datetime.fromisoformat(record['recorded_at'])
    assert recorded.utcoffset().total_seconds() == 0
    assert before <= recorded <= after
    assert record['request_date'] == '2017-10-11'


def test_unknown_order_can_be_logged():
    append(order_id=None)
    record, = read_records()
    assert record['order_id'] is None


def test_multiline_unicode_content_remains_one_jsonl_record():
    text = 'Клиент написал:\n"Товар не подошёл". Нужен возврат.'
    append(summary=text)
    assert len(episodes.EPISODES_PATH.read_text(encoding='utf-8').splitlines()) == 1
    assert read_records()[0]['summary'] == text


def test_journal_preserves_owner_for_each_event():
    append()
    append(customer_unique_id='client-b', session_id='session-2')
    assert [row['customer_unique_id'] for row in read_records()] == ['client-a', 'client-b']


def test_invalid_date_does_not_append_partial_record():
    append()
    previous = episodes.EPISODES_PATH.read_bytes()
    with pytest.raises(AttributeError):
        append(request_date='not a date')
    assert episodes.EPISODES_PATH.read_bytes() == previous


def test_write_error_is_reported():
    episodes.EPISODES_PATH.parent.write_text('not a directory', encoding='utf-8')
    with pytest.raises(OSError):
        append()


def test_read_episodes_filters_customer():
    append()
    append(customer_unique_id='client-b', session_id='session-2')
    assert [row['session_id'] for row in episodes.get_episodes('client-a')] == ['session-1']


def test_delete_episodes_preserves_other_customers():
    append()
    append(customer_unique_id='client-b', session_id='session-2')
    assert episodes.delete_episodes('client-a') == 1
    assert episodes.get_episodes('client-a') == []
    assert len(episodes.get_episodes('client-b')) == 1
    assert episodes.delete_episodes('client-a') == 0


def test_delete_corrupt_journal_does_not_overwrite_it():
    episodes.EPISODES_PATH.parent.mkdir()
    episodes.EPISODES_PATH.write_text('{broken', encoding='utf-8')
    with pytest.raises(ValueError):
        episodes.delete_episodes('client-a')
    assert episodes.EPISODES_PATH.read_text(encoding='utf-8') == '{broken'


def test_failed_journal_replace_keeps_previous_file(monkeypatch):
    import os
    append()
    before = episodes.EPISODES_PATH.read_bytes()
    def fail(*a):
        raise OSError('replace failed')
    monkeypatch.setattr(os, 'replace', fail)
    with pytest.raises(OSError):
        episodes.delete_episodes('client-a')
    assert episodes.EPISODES_PATH.read_bytes() == before
    assert list(episodes.EPISODES_PATH.parent.glob('*.tmp')) == []
