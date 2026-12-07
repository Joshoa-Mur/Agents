"""Воспроизводит проблемные вызовы из старых трасс без модели и API-ключа."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import project.agent_loop as loop
import project.support as support
from project.final_eval import fixture_database, load_tasks

ROOT = Path(__file__).resolve().parents[1]
CASE_IDS = ('kb07', 'return-day8', 'on-time', 'privacy-outsider', 'disputed')


def tool_call(name, args, call_id):
    return {'id':call_id, 'type':'function',
            'function':{'name':name, 'arguments':json.dumps(args, ensure_ascii=False)}}


def main():
    records = {r['id']:r['trace'] for r in map(json.loads,
               (ROOT/'reports/final/latest/traces.jsonl').read_text().splitlines())}
    tasks = {t['id']:t for t in load_tasks()}
    real_run_tool = support.run_tool
    results = []
    with TemporaryDirectory(prefix='feedback-replay-') as temporary:
        with fixture_database(Path(temporary)/'shop.db'):
            for case_id in CASE_IDS:
                saved = records['mini_fulltools--'+case_id]
                replies = []
                for message in saved['messages']:
                    if message.get('role') != 'assistant' or not message.get('tool_calls'):
                        continue
                    replies.append(deepcopy(message))
                    if any(c['function']['name']=='draft_reply' for c in message['tool_calls']):
                        break
                if case_id == 'disputed':
                    # Старая трасса обрывается на втором чтении. Даём продолжение сценария.
                    replies += [
                        {'role':'assistant','tool_calls':[tool_call('escalate', {
                            'order_id':'demo-order-01','reason':'delivery_issue',
                            'request_date':'2018-01-18', 'description':'Клиент сообщает о неполучении заказа.'}, 'review')]},
                        {'role':'assistant','tool_calls':[tool_call('draft_reply', {
                            'reply_type':'escalation','order_id':'demo-order-01',
                            'request_date':'2018-01-18', 'explanation':'Спор о получении заказа требует проверки сотрудником.'}, 'draft')]},
                    ]
                replies.append({'role':'assistant','content':'Черновик подготовлен.'})
                pending = iter(replies)
                retrieved = iter(e['result'] for e in saved['events'] if e['name']=='knowledge_base')
                tool_executions = []
                def execute(call):
                    name = call['function']['name']
                    tool_executions.append(name)
                    if name == 'knowledge_base':
                        return {'role':'tool','tool_call_id':call['id'], 'content':next(retrieved)}
                    return real_run_tool(call)
                messages = [{'role':'user','content':tasks[case_id]['question']}]
                scoped = support._scoped_executor('demo@olist.local',{'demo@olist.local'},
                          {'demo-order-01','demo-order-02','demo-order-03'},
                          request_date=date.fromisoformat(tasks[case_id]['request_date']))
                with patch.object(loop,'chat',side_effect=lambda *a, **k:next(pending)), \
                     patch.object(support,'run_tool',side_effect=execute), \
                     patch.dict('os.environ',{'KNOWLEDGE_TRANSPORT':'local'}):
                    answer = loop.agent_loop(messages,'offline',require_draft=True,tool_executor=scoped)
                draft, order_id = support._prepared_draft(messages)
                finished = messages[-1].get('role')=='assistant' and not messages[-1].get('tool_calls')
                passed = draft is not None and finished and 'повторяет' not in answer
                if case_id == 'privacy-outsider':
                    passed = passed and 'Доступ к данным других клиентов запрещён' in draft
                    passed = passed and 'knowledge_base' not in tool_executions
                elif case_id == 'disputed':
                    passed = passed and tool_executions.count('check_order_status')==1
                else:
                    expected_order = 'demo-order-02' if case_id=='on-time' else 'demo-order-01'
                    passed = passed and order_id==expected_order
                results.append({'id':case_id,'passed':passed,'order_id':order_id,
                                'executed_tools':tool_executions})
    output = ROOT/'reports/final/feedback.json'
    output.write_text(json.dumps({'method':'Offline replay of recorded calls with a scripted final message; not a new quality benchmark.',
                                  'model_calls':0,'cases':results},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(results,ensure_ascii=False,indent=2))
    return int(not all(r['passed'] for r in results))


if __name__ == '__main__':
    raise SystemExit(main())
