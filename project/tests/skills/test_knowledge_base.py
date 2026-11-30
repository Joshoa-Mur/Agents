import json

import pytest
from pydantic import ValidationError

import project.skills.knowledge_base as kb
from project.knowledge import load_chunks


def test_normal_lookup_returns_original_text_and_source(monkeypatch):
    chunk=next(c for c in load_chunks() if c['section']=='R1')
    monkeypatch.setattr(kb,'semantic_search',lambda *a,**kw:[{**chunk,'score':0.7}])
    result=json.loads(kb.knowledge_base(kb.KnowledgeBaseArgs(query='Срок возврата?')))
    assert result['status']=='retrieved'
    assert result['matches'][0]['text']==chunk['text']
    assert result['matches'][0]['section']=='R1'
    assert result['common_context']==chunk['common_context']


def test_empty_lookup_does_not_invent_rule(monkeypatch):
    monkeypatch.setattr(kb,'semantic_search',lambda *a,**kw:[])
    result=json.loads(kb.knowledge_base(kb.KnowledgeBaseArgs(query='Неизвестный вопрос')))
    assert result['status']=='not_found' and result['matches']==[]


def test_error_is_not_reported_as_missing_policy(monkeypatch):
    def fail(*a,**kw):
        raise RuntimeError('internal details should not be exposed')
    monkeypatch.setattr(kb,'semantic_search',fail)
    result=json.loads(kb.knowledge_base(kb.KnowledgeBaseArgs(query='Возврат')))
    assert result['status']=='error'
    assert 'internal details' not in json.dumps(result)


@pytest.mark.parametrize('fields',[{'query':' '},{'query':'x','limit':0},
                                  {'query':'x','limit':9},{'query':'x','section':' '}])
def test_bad_arguments_fail_before_lookup(fields):
    with pytest.raises(ValidationError):
        kb.KnowledgeBaseArgs(**fields)


def test_filter_and_limit_reach_search(monkeypatch):
    seen=[]
    def search(*args,**kwargs):
        seen.append((args,kwargs)); return []
    monkeypatch.setattr(kb,'semantic_search',search)
    kb.knowledge_base(kb.KnowledgeBaseArgs(query='Возврат',section='R1',version='v0',limit=1))
    assert seen==[(('Возврат','R1'),{'version':'v0','limit':1})]
