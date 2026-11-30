"""Кэш и обработка эмбеддингов без ключа API, сети и реального кэша."""
import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from project import embeddings as emb


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(emb, 'CACHE_PATH', tmp_path / 'knowledge' / 'cache.json')
    def forbidden():
        pytest.fail('Реальный API не должен вызываться в тестах')
    monkeypatch.setattr(emb, 'create_embedding_client', forbidden)


@pytest.fixture
def fake_embed(monkeypatch):
    calls = []
    def embed(texts):
        calls.append(list(texts))
        return [[float(len(text)), 1.0] for text in texts]
    monkeypatch.setattr(emb, 'embed_text', embed)
    return calls


def test_cache_misses_are_deduplicated_and_order_is_preserved(fake_embed):
    assert emb.embed_cached(['A', 'BB', 'A']) == [[1.0,1.0],[2.0,1.0],[1.0,1.0]]
    assert emb.embed_cached(['BB', 'A']) == [[2.0,1.0],[1.0,1.0]]
    assert fake_embed == [['A','BB']]


def test_only_missing_texts_are_computed(fake_embed):
    emb.embed_cached(['A','BB'])
    assert emb.embed_cached(['A','CCC']) == [[1.0,1.0],[3.0,1.0]]
    assert fake_embed == [['A','BB'],['CCC']]


def test_all_cache_hits_do_not_need_api_client(fake_embed, monkeypatch):
    emb.embed_cached(['A'])
    def forbidden(*a):
        pytest.fail('Попадание в кэш не должно вызывать embed_text')
    monkeypatch.setattr(emb, 'embed_text', forbidden)
    assert emb.embed_cached(['A']) == [[1.0,1.0]]


def test_cache_survives_new_function_call_with_no_python_cache(fake_embed):
    emb.embed_cached(['A'])
    stored = json.loads(emb.CACHE_PATH.read_text(encoding='utf-8'))
    assert stored == {emb.make_cache_key('A'):[1.0,1.0]}
    assert emb.embed_cached(['A']) == [[1.0,1.0]]
    assert len(fake_embed) == 1


@pytest.mark.parametrize('setting,value', [('EMBED_MODEL','another-model'),
                                         ('PIPELINE_VERSION','rules-v2'),
                                         ('EMBED_DIMENSIONS',2)])
def test_configuration_change_causes_cache_miss(fake_embed, monkeypatch, setting, value):
    emb.embed_cached(['A'])
    old_key = emb.make_cache_key('A')
    monkeypatch.setattr(emb,setting,value)
    assert old_key != emb.make_cache_key('A')
    emb.embed_cached(['A'])
    assert fake_embed == [['A'],['A']]


def test_different_model_dimensions_can_coexist_under_different_keys(fake_embed, monkeypatch):
    emb.embed_cached(['A'])
    monkeypatch.setattr(emb,'EMBED_MODEL','another-model')
    monkeypatch.setattr(emb,'embed_text',lambda texts: [[1.0,2.0,3.0] for _ in texts])
    assert emb.embed_cached(['A']) == [[1.0,2.0,3.0]]


def test_empty_batch_does_not_create_cache(fake_embed):
    assert emb.embed_cached([]) == []
    assert fake_embed == []
    assert not emb.CACHE_PATH.exists()


@pytest.mark.parametrize('texts', [[''],['  '],[None], 'not-a-list'])
def test_invalid_input_fails_before_api(fake_embed,texts):
    with pytest.raises(ValueError):
        emb.embed_cached(texts)
    assert fake_embed == []
    assert not emb.CACHE_PATH.exists()


@pytest.mark.parametrize('content', ['{broken', '[]', '{"key": []}',
                                      '{"key": [NaN]}', '{"key": [true]}'])
def test_corrupt_cache_is_not_silently_rebuilt(fake_embed,content):
    emb.CACHE_PATH.parent.mkdir(parents=True)
    emb.CACHE_PATH.write_text(content, encoding='utf-8')
    with pytest.raises(ValueError):
        emb.embed_cached(['A'])
    assert fake_embed == []
    assert emb.CACHE_PATH.read_text(encoding='utf-8') == content


def test_api_error_preserves_previous_cache(fake_embed,monkeypatch):
    emb.embed_cached(['A'])
    before = emb.CACHE_PATH.read_bytes()
    def broken(texts):
        raise RuntimeError('API unavailable')
    monkeypatch.setattr(emb,'embed_text',broken)
    with pytest.raises(RuntimeError):
        emb.embed_cached(['A','BB'])
    assert emb.CACHE_PATH.read_bytes() == before


def test_incompatible_cached_and_new_dimensions_are_not_saved(fake_embed,monkeypatch):
    emb.embed_cached(['A'])
    before = emb.CACHE_PATH.read_bytes()
    monkeypatch.setattr(emb,'embed_text',lambda texts: [[1.0,2.0,3.0]])
    with pytest.raises(ValueError,match='размерность'):
        emb.embed_cached(['A','BB'])
    assert emb.CACHE_PATH.read_bytes() == before


def test_wrong_api_batch_count_does_not_create_cache(monkeypatch):
    monkeypatch.setattr(emb,'embed_text',lambda texts: [])
    with pytest.raises(ValueError,match='Количество'):
        emb.embed_cached(['A'])
    assert not emb.CACHE_PATH.exists()


def test_failed_atomic_replace_preserves_file_and_cleans_temporary_file(fake_embed,monkeypatch):
    emb.embed_cached(['A'])
    before = emb.CACHE_PATH.read_bytes()
    def fail(*args):
        raise OSError('disk error')
    monkeypatch.setattr(emb.os,'replace',fail)
    with pytest.raises(OSError):
        emb.embed_cached(['BB'])
    assert emb.CACHE_PATH.read_bytes() == before
    assert list(emb.CACHE_PATH.parent.glob('*.tmp')) == []


def test_returned_duplicate_vectors_are_independent(fake_embed):
    vectors = emb.embed_cached(['A','A'])
    vectors[0][0] = 999
    assert vectors[1] == [1.0,1.0]
    assert emb.embed_cached(['A']) == [[1.0,1.0]]


@pytest.mark.parametrize('vector', [[],[0.0,0.0],[float('nan')],[float('inf')],
                                   ['text'],[True],None])
def test_invalid_vector_is_rejected(vector):
    with pytest.raises(ValueError):
        emb.validate_vectors([vector])


def test_api_response_indices_and_explicit_dimensions(monkeypatch):
    requests = []
    def create(**kwargs):
        requests.append(kwargs)
        return SimpleNamespace(data=[
            SimpleNamespace(index=1,embedding=[0.0,1.0]),
            SimpleNamespace(index=0,embedding=[1.0,0.0]),
        ])
    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    monkeypatch.setattr(emb,'create_embedding_client',lambda: nullcontext(client))
    monkeypatch.setattr(emb,'EMBED_DIMENSIONS',2)
    assert emb.embed_text(['A','B']) == [[1.0,0.0],[0.0,1.0]]
    assert requests[0]['input'] == ['A','B']
    assert requests[0]['dimensions'] == 2


@pytest.mark.parametrize('indices', [[0],[0,0],[0,2],[]])
def test_missing_or_duplicate_api_indices_fail(monkeypatch,indices):
    def create(**kwargs):
        return SimpleNamespace(data=[SimpleNamespace(index=i,embedding=[1.0]) for i in indices])
    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    monkeypatch.setattr(emb,'create_embedding_client',lambda: nullcontext(client))
    with pytest.raises(ValueError,match='индексы'):
        emb.embed_text(['A','B'])
