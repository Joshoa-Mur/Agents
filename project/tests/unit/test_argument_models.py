"""Проверки входных данных без БД и LLM."""
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from project.skills.calc_refund import CalcRefundArgs
from project.skills.draft_reply import DraftReplyArgs
from project.skills.escalate import EscalateArgs
from project.skills.find_order import CheckOrderStatus, FindOrderArgs, get_project_root


@pytest.mark.parametrize('model,data', [
    (CalcRefundArgs, dict(order_id='x', request_date='2018-01-13', return_product=True, return_freight=False)),
    (EscalateArgs, dict(reason='refund_approval', request_date='2018-01-13', description='Согласование.', refund_amount='450.00')),
    (DraftReplyArgs, dict(reply_type='clarification', request_date='2018-01-13', clarification_question='Номер заказа?')),
])
def test_dates_are_parsed_and_optional_fields_may_be_omitted(model, data):
    args = model(**data)
    assert args.request_date == date(2018, 1, 13)
    assert isinstance(args.request_date, date)


@pytest.mark.parametrize('model,data', [
    (CalcRefundArgs, dict(order_id='x', request_date='invalid', return_product=True, return_freight=False)),
    (CalcRefundArgs, dict(order_id='x', request_date='2018-01-13', return_product=True, return_freight=False, order_item_ids=['invalid'])),
    (EscalateArgs, dict(reason='unknown', request_date='2018-01-13', description='Проблема.')),
    (EscalateArgs, dict(reason='refund_approval', request_date='2018-01-13', description='Проблема.', refund_amount='-1')),
    (DraftReplyArgs, dict(reply_type='refund', request_date='2018-01-13', refund_amount='-1')),
    (DraftReplyArgs, dict(reply_type='refund', request_date='2018-01-13', refund_amount='NaN')),
    (DraftReplyArgs, dict(reply_type='unknown', request_date='2018-01-13')),
])
def test_invalid_arguments_are_rejected_before_skill_call(model, data):
    with pytest.raises(ValidationError):
        model(**data)


def test_money_uses_decimal():
    args = EscalateArgs(reason='refund_approval', request_date='2018-01-13',
                        description='Согласование.', refund_amount='450.01')
    assert args.refund_amount == Decimal('450.01')


@pytest.mark.parametrize('model', [CalcRefundArgs, EscalateArgs, DraftReplyArgs, FindOrderArgs, CheckOrderStatus])
def test_tool_schema_fields_have_descriptions(model):
    for field in model.model_json_schema()['properties'].values():
        assert field.get('description')


def test_project_root_does_not_depend_on_working_directory(tmp_path, monkeypatch):
    expected = get_project_root()
    monkeypatch.chdir(tmp_path)
    assert get_project_root() == expected
    assert (expected / 'pyproject.toml').is_file()
