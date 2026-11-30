"""Индексация: реальная подготовка данных и SDK-схема, но сервер и API подставлены."""
from copy import deepcopy

import pytest

from project import vector_knowledge as vk


class FakeMilvus:
    def __init__(self):
        self.info = None
        self.rows = {}
        self.created = 0
        self.closed = False
        self.loaded = []
        self.metric = 'COSINE'
        self.available = True

    def has_collection(self, collection_name):
        if not self.available:
            raise RuntimeError('Milvus unavailable')
        return self.info is not None

    def create_collection(self, collection_name, schema, index_params, **kwargs):
        self.info = schema.to_dict()
        self.created += 1

    def describe_collection(self, **kwargs):
        return self.info

    def describe_index(self, **kwargs):
        return {'metric_type':self.metric}

    def load_collection(self, collection_name):
        self.loaded.append(collection_name)

    def upsert(self, collection_name, data):
        for row in data:
            self.rows[row['chunk_id']] = deepcopy(row)

    def get(self, collection_name, ids, output_fields, **kwargs):
        return [{field:self.rows[id][field] for field in output_fields}
                for id in ids if id in self.rows]

    def close(self):
        self.closed = True


@pytest.fixture
def indexed(monkeypatch):
    calls = []
    def fake_embed(texts):
        calls.append(list(texts))
        return [[1.0,float(i+1)] for i in range(len(texts))]
    monkeypatch.setattr(vk.embeddings,'embed_cached',fake_embed)
    return FakeMilvus(),calls


def test_preparation_preserves_common_conditions():
    chunk={'common_context':'BRL и request_date', 'text':'## R1. Правило'}
    assert vk.build_embedding_text(chunk) == 'BRL и request_date\n\n## R1. Правило'


def test_index_links_all_texts_vectors_and_metadata(indexed):
    client,calls=indexed
    report=vk.index_knowledge(client=client)
    assert report['indexed_chunks']==9 and report['dimension']==2
    assert len(calls)==1 and len(calls[0])==9
    assert len(client.rows)==9
    chunks=vk.load_chunks()
    for index,chunk in enumerate(chunks):
        row=client.rows[chunk['chunk_id']]
        assert row['vector']==[1.0,float(index+1)]
        assert row['text']==chunk['text']
        assert row['common_context']==chunk['common_context']
        assert row['document']=='rules/refund.md' and row['version']=='v0'
        assert len(row['text_hash'])==64
    assert not client.closed  # переданный извне клиент остаётся у владельца


def test_repeat_upsert_updates_instead_of_duplicating(indexed):
    client,_=indexed
    vk.index_knowledge(client=client)
    before=set(client.rows)
    vk.index_knowledge(client=client)
    assert set(client.rows)==before
    assert client.created==1


def test_owned_connection_is_closed(indexed,monkeypatch):
    client,_=indexed
    monkeypatch.setattr(vk,'create_milvus_client',lambda:client)
    vk.index_knowledge()
    assert client.closed


def test_server_error_precedes_paid_embedding(indexed):
    client,calls=indexed
    client.available=False
    with pytest.raises(RuntimeError,match='unavailable'):
        vk.index_knowledge(client=client)
    assert calls==[]


def test_other_collections_cannot_be_selected(indexed):
    client,calls=indexed
    with pytest.raises(ValueError,match='olist_rules_'):
        vk.index_knowledge(client=client,collection_name='facts')
    assert calls==[] and client.created==0


def test_model_change_is_detected_before_embedding(indexed,monkeypatch):
    client,calls=indexed
    vk.index_knowledge(client=client)
    monkeypatch.setattr(vk.embeddings,'EMBED_MODEL','another-model')
    with pytest.raises(ValueError,match='другую модель'):
        vk.index_knowledge(client=client)
    assert len(calls)==1


def test_dimension_change_does_not_recreate_collection(indexed,monkeypatch):
    client,_=indexed
    vk.index_knowledge(client=client)
    monkeypatch.setattr(vk.embeddings,'embed_cached',lambda texts:[[1.0,2.0,3.0] for _ in texts])
    with pytest.raises(ValueError,match='Размерность'):
        vk.index_knowledge(client=client)
    assert client.created==1


def test_metric_mismatch_is_rejected_before_embedding(indexed):
    client,calls=indexed
    vk.index_knowledge(client=client)
    client.metric='L2'
    with pytest.raises(ValueError,match='COSINE'):
        vk.index_knowledge(client=client)
    assert len(calls)==1


def test_empty_source_does_not_embed(indexed,monkeypatch):
    client,calls=indexed
    monkeypatch.setattr(vk,'load_chunks',lambda:[])
    with pytest.raises(ValueError,match='Нет фрагментов'):
        vk.index_knowledge(client=client)
    assert calls==[]


def test_missing_vectors_do_not_write_collection(indexed,monkeypatch):
    client,_=indexed
    monkeypatch.setattr(vk.embeddings,'embed_cached',lambda texts:[])
    with pytest.raises(ValueError,match='Количество'):
        vk.index_knowledge(client=client)
    assert client.created==0 and client.rows=={}


def test_failed_readback_is_not_reported_as_success(indexed,monkeypatch):
    client,_=indexed
    monkeypatch.setattr(client,'get',lambda **kwargs:[])
    with pytest.raises(RuntimeError,match='подтвердить'):
        vk.index_knowledge(client=client)


def test_duplicate_ids_rejected_before_embedding(indexed,monkeypatch):
    client,calls=indexed
    chunk=vk.load_chunks()[0]
    monkeypatch.setattr(vk,'load_chunks',lambda:[chunk,deepcopy(chunk)])
    with pytest.raises(ValueError,match='Повторяется'):
        vk.index_knowledge(client=client)
    assert calls==[]


def test_utf8_byte_limit_checked_before_embedding(indexed,monkeypatch):
    client,calls=indexed
    chunk=vk.load_chunks()[0]
    chunk['title']='я'*600  # 1200 UTF-8 bytes > 1024
    monkeypatch.setattr(vk,'load_chunks',lambda:[chunk])
    with pytest.raises(ValueError,match='слишком длинное'):
        vk.index_knowledge(client=client)
    assert calls==[]


@pytest.fixture
def searchable(indexed, monkeypatch):
    client,calls=indexed
    vk.index_knowledge(client=client)
    searches=[]
    def search(**kwargs):
        searches.append(kwargs)
        params=kwargs['filter_params']
        rows=[r for r in client.rows.values() if r['version']==params['active_version']]
        if 'requested_section' in params:
            rows=[r for r in rows if r['section']==params['requested_section']]
        rows.sort(key=lambda r:r['section']!='R2')
        return [[{'id':r['chunk_id'],'distance':0.65,
                  'entity':{f:r[f] for f in kwargs['output_fields']}}
                 for r in rows[:kwargs['limit']]]]
    monkeypatch.setattr(client,'search',search,raising=False)
    return client,calls,searches


def test_semantic_search_returns_verified_text_and_sources(searchable):
    client,calls,searches=searchable
    result=vk.semantic_search('опоздание',client=client,limit=1)
    assert result[0]['section']=='R2' and result[0]['score']==0.65
    assert result[0]['document']=='rules/refund.md'
    assert '**≥ 1 дня**' in result[0]['text']
    assert calls[-1]==['опоздание']
    assert searches[0]['data']==[[1.0,1.0]]
    assert not client.closed


def test_semantic_filter_is_passed_to_server(searchable):
    client,_,searches=searchable
    result=vk.semantic_search('возврат',section='R1',client=client,limit=1)
    assert [r['section'] for r in result]==['R1']
    assert searches[0]['filter_params']['requested_section']=='R1'
    assert 'section == {requested_section}' in searches[0]['filter']


def test_unknown_version_or_section_does_not_embed(indexed):
    client,calls=indexed
    assert vk.semantic_search('возврат',version='missing',client=client)==[]
    assert vk.semantic_search('возврат',section='R999',client=client)==[]
    assert calls==[]


@pytest.mark.parametrize('changes',[{'query':''},{'limit':0},{'limit':True},{'version':''}])
def test_invalid_search_parameters_fail_before_embedding(indexed,changes):
    client,calls=indexed
    kwargs={'query':'возврат',**changes}
    with pytest.raises(ValueError):
        vk.semantic_search(client=client,**kwargs)
    assert calls==[]


def test_missing_index_is_not_empty_success(indexed):
    client,calls=indexed
    with pytest.raises(RuntimeError,match='не создан'):
        vk.semantic_search('возврат',client=client)
    assert calls==[]


def test_stale_source_is_detected_before_paid_query(searchable):
    client,calls,_=searchable
    next(iter(client.rows.values()))['text_hash']='outdated'
    with pytest.raises(RuntimeError,match='устарел'):
        vk.semantic_search('возврат',client=client)
    assert len(calls)==1


def test_empty_server_results_are_allowed(searchable,monkeypatch):
    client,_,_=searchable
    monkeypatch.setattr(client,'search',lambda **kw:[[]])
    assert vk.semantic_search('возврат',client=client)==[]


def test_search_does_not_trust_unmatched_source_text(searchable,monkeypatch):
    client,_,_=searchable
    row=deepcopy(next(r for r in client.rows.values() if r['section']=='R1'))
    row['text']='Подменённый текст'
    monkeypatch.setattr(client,'search',lambda **kw:[[
        {'id':row['chunk_id'],'distance':0.9,'entity':row}]])
    with pytest.raises(RuntimeError,match='источником'):
        vk.semantic_search('возврат',client=client)


def test_owned_search_connection_is_closed(searchable,monkeypatch):
    client,_,_=searchable
    monkeypatch.setattr(vk,'create_milvus_client',lambda:client)
    vk.semantic_search('возврат')
    assert client.closed
