from pathlib import Path

from project.knowledge_eval import load_questions, recall_at, usage_totals, grade_answer


def test_dataset_contains_ten_answerable_and_five_unanswerable_questions():
    path=Path(__file__).resolve().parents[2]/'data/eval/knowledge_questions.jsonl'
    rows=load_questions(path)
    assert len(rows)==15
    assert sum(r['answerable'] for r in rows)==10
    assert sum(not r['answerable'] for r in rows)==5


def test_recall_for_multiple_required_sections_and_unknown_question():
    assert recall_at(['R1','R2'],[{'section':'R1'}],3)==0.5
    assert recall_at([],[],3) is None


def test_unknown_cost_is_not_reported_as_zero():
    result=usage_totals([{'tag':'embedding','prompt':10,'completion':0,'cost':None}])
    assert result['cost_usd'] is None
    assert result['unknown_cost_calls']==1


def test_plain_unverified_answer_is_not_a_success():
    q={'answerable':False,'expected_sections':[],'required_patterns':[]}
    result=grade_answer(q,[{'role':'assistant','content':'Я не знаю'}])
    assert not result['passed']
