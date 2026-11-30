import pytest
from project.skills.draft_reply import DraftReplyArgs, draft_reply


def reply(**changes):
    return draft_reply(DraftReplyArgs(request_date='2018-01-13', **changes))


def test_delivery_status_and_dates():
    result = reply(reply_type='order_status', order_id='order-1', order_status='delivered',
                   delivered_date='2018-01-10', estimated_delivery_date='2018-01-05')
    assert 'order-1' in result and '10.01.2018' in result and '05.01.2018' in result
    assert 'опоздала на 5' in result


def test_overdue_undelivered_requires_human():
    result = reply(reply_type='order_status', order_status='shipped', estimated_delivery_date='2018-01-05')
    assert 'требует проверки сотрудником' in result


@pytest.mark.parametrize('amount,approval', [('400', False), ('400.01', True), ('450', True)])
def test_large_refund_is_not_presented_as_approved(amount, approval):
    result = reply(reply_type='refund', refund_status='calculated', refund_amount=amount,
                   explanation='Возврат стоимости товара.')
    assert ('требует согласования' in result) == approval
    assert 'перечислены' not in result


def test_partial_calculation_warns_customer():
    result = reply(reply_type='refund', refund_status='needs_escalation', refund_amount='15',
                   explanation='Доставка рассчитана, позиции возврата требуют уточнения.')
    assert '15.00 BRL' in result and 'может быть неполной' in result


def test_refusal_explains_why():
    result = reply(reply_type='refund', refund_status='not_calculated',
                   explanation='Прошло 8 дней из 7.')
    assert '8 дней из 7' in result and 'не рассчитана' in result


def test_escalation_does_not_claim_sent():
    result = reply(reply_type='escalation', explanation='Нужна проверка повреждения товара.')
    assert 'требуется проверка' in result
    assert 'передано' not in result and 'отправлено' not in result


def test_specific_clarification_question():
    assert 'Какую позицию' in reply(reply_type='clarification', clarification_question='Какую позицию вы возвращаете?')


@pytest.mark.parametrize('changes', [
    dict(reply_type='order_status'),
    dict(reply_type='clarification'),
    dict(reply_type='escalation'),
    dict(reply_type='refund', refund_status='calculated', explanation='Возврат.'),
    dict(reply_type='refund', refund_status='not_calculated', refund_amount='100', explanation='Отказ.'),
    dict(reply_type='order_status', order_status='delivered', delivered_date='2018-02-01'),
    dict(reply_type='order_status', order_status='shipped', delivered_date='2018-01-10'),
])
def test_missing_or_contradictory_facts_do_not_produce_email(changes):
    assert reply(**changes).startswith('Нельзя подготовить черновик:')


@pytest.mark.parametrize('language', ['ru','en'])
@pytest.mark.parametrize('status,amount', [('calculated','100'), ('needs_approval','450'),
                                           ('needs_escalation','15'), ('not_calculated',None)])
def test_brief_format_keeps_business_result(language, status, amount):
    from project.skills.draft_reply import DraftReplyArgs, draft_reply
    args = dict(reply_type='refund', request_date='2018-01-13', order_id='order-1',
                language=language, refund_status=status, refund_amount=amount,
                explanation='Возврат стоимости товара.' if language=='ru' else 'Refund of the item price.')
    brief = draft_reply(DraftReplyArgs(**args, reply_style='brief'))
    detailed = draft_reply(DraftReplyArgs(**args, reply_style='detailed'))
    assert len(brief) < len(detailed)
    assert args['explanation'] in brief
    if amount:
        assert f'{int(amount)}.00 BRL' in brief
    if status == 'needs_approval':
        assert ('пока не одобрен' if language=='ru' else 'not been approved') in brief
    elif status == 'needs_escalation':
        assert ('может быть неполной' if language=='ru' else 'may be incomplete') in brief
    elif status == 'not_calculated':
        assert ('не рассчитана' if language=='ru' else 'No refund amount') in brief
    else:
        assert ('предварительный' if language=='ru' else 'preliminary') in brief


def test_english_status_is_rendered_without_russian_text():
    result = reply(reply_type='order_status', language='en', reply_style='brief',
                   order_status='delivered', delivered_date='2018-01-10',
                   estimated_delivery_date='2018-01-05')
    assert result.startswith('Subject:')
    assert '2018-01-10' in result and '5 calendar day(s) late' in result
    assert 'Здравствуйте' not in result and 'доставлен' not in result


def test_english_template_requests_translation_of_russian_explanation():
    result = reply(reply_type='escalation', language='en', explanation='Повреждение товара.')
    assert result.startswith('Cannot prepare draft:')


def test_policy_answer_requires_source():
    assert reply(reply_type='knowledge',explanation='7 дней.').startswith('Нельзя подготовить')


def test_policy_answer_contains_source():
    result=reply(reply_type='knowledge',explanation='Возврат возможен в течение 7 дней.',
                 sources=[{'document':'rules/refund.md','section':'R1','version':'v0'}])
    assert '7 дней' in result and 'Источник: rules/refund.md, R1, v0' in result


def test_unknown_policy_refusal_does_not_echo_invented_explanation():
    result=reply(reply_type='knowledge_refusal',explanation='Деньги поступят за 3 дня.')
    assert 'нет подтверждения' in result
    assert '3 дня' not in result
