"""Подготовка и лексический поиск по правилам: без модели, ключа и Milvus."""
from copy import deepcopy

import pytest

from project import knowledge


@pytest.fixture
def chunks():
    return knowledge.split_rules('''# Правила (v0)
Суммы в BRL. Сегодня — request_date.

## R1. Отказ от покупки
Товар можно вернуть в течение 7 дней после доставки.

## R2. Опоздание доставки
При опоздании компенсируется доставка.

## Известные ограничения v0
Повторный возврат не отслеживается.
''')


def test_real_document_keeps_all_sections_and_conditions():
    chunks = knowledge.load_chunks()
    assert len(chunks) == 9
    sections = {chunk['section']: chunk for chunk in chunks}
    assert {'R1','R2','R3','R4','R5','R6','routing','limitations','examples'} == set(sections)
    assert '**7 дней**' in sections['R1']['text']
    assert 'включительно' in sections['R1']['text']
    assert '**не возвращается**' in sections['R1']['text']
    assert 'request_date' in sections['R1']['common_context']
    assert 'BRL' in sections['R1']['common_context']
    assert len({chunk['chunk_id'] for chunk in chunks}) == len(chunks)


def test_metadata_identifies_source_section_and_version(chunks):
    first = chunks[0]
    assert first['document'] == 'rules/refund.md'
    assert first['section'] == 'R1'
    assert first['version'] == 'v0'
    assert first['chunk_id'] == 'rules-refund-v0-R1'
    assert first['text'].startswith('## R1.')


def test_chunk_ids_do_not_depend_on_rule_order(chunks):
    reordered = knowledge.split_rules('''# Правила (v0)
## R2. Опоздание доставки
Опоздание.
## R1. Отказ от покупки
Отказ.
''')
    expected = {c['section']:c['chunk_id'] for c in chunks}
    assert all(c['chunk_id'] == expected[c['section']] for c in reordered)


def test_last_section_is_preserved(chunks):
    assert chunks[-1]['section'] == 'limitations'
    assert 'не отслеживается' in chunks[-1]['text']


def test_nested_headings_and_code_blocks_are_not_new_chunks():
    chunks = knowledge.split_rules('''# Правила (v0)
## R1. Правило
### Подробности
Текст.
```markdown
## Не настоящий раздел
```
## R2. Другое правило
Конец.
''')
    assert len(chunks) == 2
    assert '### Подробности' in chunks[0]['text']
    assert '## Не настоящий раздел' in chunks[0]['text']


def test_document_without_headings_does_not_disappear():
    chunks = knowledge.split_rules('Весь документ без заголовков.')
    assert len(chunks) == 1
    assert chunks[0]['text'] == 'Весь документ без заголовков.'
    assert chunks[0]['version'] == 'unversioned'


def test_empty_text_has_no_chunks():
    assert knowledge.split_rules(' \n\t') == []


def test_duplicate_section_ids_cannot_silently_overwrite_index_entries():
    with pytest.raises(ValueError, match='Повторяется'):
        knowledge.split_rules('## R1. Один\nТекст\n## R1. Два\nДругой текст')


def test_version_and_document_are_explicit_metadata():
    chunk, = knowledge.split_rules('## R1. Текст', document='rules/other.md', version='v2')
    assert chunk['document'] == 'rules/other.md'
    assert chunk['version'] == 'v2'
    assert chunk['chunk_id'] == 'rules-other-v2-R1'


def test_reading_source_does_not_depend_on_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert 'Правила возврата' in knowledge.read_rules()


def test_missing_source_is_not_disguised_as_no_results(tmp_path, monkeypatch):
    monkeypatch.setattr(knowledge, 'KNOWLEDGE_PATH', tmp_path/'missing.md')
    with pytest.raises(FileNotFoundError):
        knowledge.search_knowledge('доставка')


def test_empty_source_is_reported(tmp_path, monkeypatch):
    path = tmp_path/'empty.md'
    path.write_text('',encoding='utf-8')
    monkeypatch.setattr(knowledge,'KNOWLEDGE_PATH',path)
    with pytest.raises(ValueError, match='пуст'):
        knowledge.read_rules()


@pytest.mark.parametrize('query,section', [('опоздание','R2'), ('брак','R5'),
                                         ('частичный возврат','R6'), ('передумал','R1')])
def test_simple_queries_find_expected_rule(query, section):
    assert knowledge.search_knowledge(query, limit=1)[0]['section'] == section


def test_title_matches_rank_above_body_matches(chunks):
    result = knowledge.search_chunks(chunks,'опоздание')
    assert result[0]['section'] == 'R2'
    assert 'опоздание' in result[0]['matched_words']
    assert result[0]['score'] > 0


def test_filter_is_applied_before_limit(chunks):
    result = knowledge.search_chunks(chunks,'доставки',section='R1',limit=1)
    assert len(result) == 1 and result[0]['section'] == 'R1'


def test_section_filter_does_not_return_unrelated_rule(chunks):
    assert knowledge.search_chunks(chunks,'опоздание',section='R1') == []
    assert knowledge.search_chunks(chunks,'опоздание',section='missing') == []


def test_version_filter_excludes_old_version(chunks):
    new = {**chunks[1], 'version':'v1', 'chunk_id':'new-R2'}
    result = knowledge.search_chunks(chunks+[new],'опоздание',version='v1')
    assert [c['chunk_id'] for c in result] == ['new-R2']
    assert knowledge.search_chunks(chunks,'опоздание',version='missing') == []


@pytest.mark.parametrize('query', ['квазизябра', 'как и что', '!!!'])
def test_no_matching_words_returns_empty_list(chunks, query):
    assert knowledge.search_chunks(chunks,query) == []


@pytest.mark.parametrize('query', ['', '   ', None])
def test_empty_query_is_invalid(chunks, query):
    with pytest.raises(ValueError, match='непустой'):
        knowledge.search_chunks(chunks,query)


@pytest.mark.parametrize('limit', [0, -1, 21, 1.5, True])
def test_limit_is_bounded(chunks,limit):
    with pytest.raises(ValueError, match='limit'):
        knowledge.search_chunks(chunks,'возврат',limit=limit)


def test_search_preserves_source_and_does_not_mutate_chunks(chunks):
    before = deepcopy(chunks)
    result = knowledge.search_chunks(chunks,'опоздание',limit=1)
    assert chunks == before
    assert result[0]['text'] == chunks[1]['text']
    assert result[0]['common_context'] == chunks[1]['common_context']
    assert result[0]['document'] == 'rules/refund.md'


def test_common_conditions_can_be_found(chunks):
    result = knowledge.search_chunks(chunks,'BRL',limit=1)
    assert result and 'BRL' in result[0]['common_context']
