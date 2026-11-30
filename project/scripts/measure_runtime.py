"""Два отдельных эксперимента: 10 ходов с контекстом и повтор системного префикса."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from project.agent_loop import chat
from project.budget import task_budget
from project.context import compact_messages
from project.knowledge import load_chunks, read_rules
from project.prompts import SUPPORT_SYSTEM_PROMPT
from project.usage import ledger

ROOT = Path(__file__).resolve().parents[1]


def write_report(rows, path):
    path.mkdir(parents=True, exist_ok=True)
    (path/'measurements.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n')
    lines = ['# Контекст и prompt cache', '',
             'Реальные запросы. Контекст: сценарий из 10 ходов, результаты поиска подставляет код из действующих правил. Это изолированный замер контекста, не качество выбора инструментов.', '',
             '| Режим | Ход | Входные токены | Из кэша | Цена USD |', '|---|---:|---:|---:|---:|']
    for row in rows:
        lines.append(f'| {row["mode"]} | {row["turn"]} | {row["prompt"]} | {row["cached_tokens"]} | {row["cost"]} |')
    for mode in dict.fromkeys(r['mode'] for r in rows):
        group = [r for r in rows if r['mode'] == mode]
        total = sum(r['cost'] for r in group) if all(r['cost'] is not None for r in group) else None
        lines.append(f'\n{mode}: вход {sum(r["prompt"] for r in group)} токенов; цена {total} USD.')
    lines += ['', 'Внутри prompt cache сравниваются первый запрос без cache_control, запись и повторное чтение одного стабильного префикса. Доля кэша и цена берутся из usage, не оцениваются по длине текста. Ответы могут отличаться, поэтому цена включает разную длину выхода.']
    (path/'report.md').write_text('\n'.join(lines)+'\n')
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="800" height="350"><rect width="100%" height="100%" fill="white"/><text x="25" y="25">Input tokens per turn: full history / compact old retrieval</text>']
    maximum = max([r['prompt'] for r in rows if r['mode'] in ('full', 'compact')] or [1])
    for mode, color in [('full','#b94f39'),('compact','#237e9b')]:
        points = ' '.join(f'{60+(r["turn"]-1)*73},{300-r["prompt"]*240/maximum:.1f}' for r in rows if r['mode']==mode)
        svg.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3"/>')
        svg.append(f'<text x="{60 if mode=="full" else 260}" y="335" fill="{color}">{mode}</text>')
    for turn in range(1,11):
        svg.append(f'<text x="{55+(turn-1)*73}" y="318">{turn}</text>')
    svg.append('</svg>')
    (path/'context.svg').write_text('\n'.join(svg))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT/'reports/runtime')
    args = parser.parse_args()
    if not args.run:
        print('Для реального замера: --run. Будет 20 mini-запросов и 3 запроса Sonnet.')
        return
    rows = []
    chunks = [c for c in load_chunks() if c['section'] in ('R1','R2','R3')]
    payload = json.dumps({'status':'retrieved','matches':chunks}, ensure_ascii=False)
    for mode in ('full','compact'):
        messages = [{'role':'system','content':SUPPORT_SYSTEM_PROMPT + '\nЭто проверка контекста. Инструменты сейчас недоступны. Ответь одним коротким предложением на вопрос по приложенным правилам.'}]
        with task_budget('context:'+mode, task_limit=.3):
            for turn in range(1,11):
                messages.append({'role':'user','content':f'Вопрос {turn}: сколько дней даётся на возврат товара?'})
                call_id = f'retrieval-{turn}'
                messages.append({'role':'assistant','content':None,'tool_calls':[{'id':call_id,'type':'function','function':{'name':'knowledge_base','arguments':'{"query":"срок возврата"}'}}]})
                messages.append({'role':'tool','tool_call_id':call_id,'content':payload})
                sent = compact_messages(messages) if mode=='compact' else deepcopy(messages)
                response = chat(sent, 'openai/gpt-4o-mini', tag='context:'+mode)
                messages.append(response)
                rows.append(dict(mode=mode,turn=turn,**ledger.calls[-1]))
                write_report(rows,args.output)
                print(mode,turn,rows[-1]['prompt'],flush=True)
    prefix = SUPPORT_SYSTEM_PROMPT + '\nПроверенные правила:\n' + read_rules()
    messages = [{'role':'system','content':prefix}, {'role':'user','content':'Одним предложением: какой срок возврата товара?'}]
    for mode, enabled in [('cache_off',False),('cache_write',True),('cache_read',True)]:
        with task_budget(mode,task_limit=.2):
            chat(messages,'anthropic/claude-sonnet-4.6',tag=mode,cache=enabled)
        rows.append(dict(mode=mode,turn=1,**ledger.calls[-1]))
        write_report(rows,args.output)
        print(mode,rows[-1]['cached_tokens'],flush=True)


if __name__ == '__main__':
    main()
