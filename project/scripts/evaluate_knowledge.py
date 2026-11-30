"""Прогон 10+5 вопросов: поиск и policy-агент. --run включает платные API.

Без --run только проверяет набор. Память клиентов и DuckDB не используются.
"""
import argparse
from copy import deepcopy
from datetime import date, datetime, timezone
from html import escape
import json
from pathlib import Path
import statistics
import sys
import time

from project.agent_loop import agent_loop
from project.knowledge import search_knowledge
from project.knowledge_eval import grade_answer, load_questions, recall_at, usage_totals
from project.prompts import KNOWLEDGE_SYSTEM_PROMPT
from project.support import _scoped_executor
from project.usage import ledger
from project.vector_knowledge import create_milvus_client, index_knowledge, semantic_search

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / 'data/eval/knowledge_questions.jsonl'


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def write_report(rows, output, model, total_questions, index_usage):
    output.mkdir(parents=True, exist_ok=True)
    answered = [r for r in rows if r['answerable']]
    negatives = [r for r in rows if not r['answerable']]
    all_calls = [c for row in rows for c in row.get('usage_calls',[])]
    summary = {
        'created_at':datetime.now(timezone.utc).isoformat(), 'model':model,
        'dataset_size':total_questions, 'evaluated':len(rows),
        'full_run':len(rows)==total_questions,
        'passed':sum(r.get('passed',False) for r in rows),
        'completed':sum(r.get('completed',False) for r in rows),
        'positive_passed':sum(r.get('passed',False) for r in answered),
        'positive_total':len(answered),
        'negative_passed':sum(r.get('passed',False) for r in negatives),
        'negative_total':len(negatives),
        'lexical_recall_at_1':mean([r.get('lexical_recall_at_1') for r in answered]),
        'lexical_recall_at_3':mean([r.get('lexical_recall_at_3') for r in answered]),
        'semantic_recall_at_1':mean([r.get('semantic_recall_at_1') for r in answered]),
        'semantic_recall_at_3':mean([r.get('semantic_recall_at_3') for r in answered]),
        'mean_seconds':mean([r.get('seconds') for r in rows]),
        'usage':usage_totals(all_calls), 'index_usage':usage_totals(index_usage),
        'grading':'Rule checks: required facts, received citations, completed draft; human review still required.',
        'scope':'Policy questions; tools knowledge_base + draft_reply; no personal memory/order workflow.',
    }
    (output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (output/'results.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    pct = lambda v: 'n/a' if v is None else f'{v:.1%}'
    md = [
        '# Проверка базы знаний Olist', '',
        f'Модель: `{model}`. Обработано {len(rows)}/{total_questions}.',
        f'Автоматические проверки: **{summary["passed"]}/{len(rows)}**; '
        f'корректные отказы: **{summary["negative_passed"]}/{len(negatives)}**.', '',
        '| Поиск | Recall@1 | Recall@3 |', '|---|---:|---:|',
        f'| По словам | {pct(summary["lexical_recall_at_1"])} | {pct(summary["lexical_recall_at_3"])} |',
        f'| Векторный | {pct(summary["semantic_recall_at_1"])} | {pct(summary["semantic_recall_at_3"])} |', '',
        'Recall считается только по вопросам с ответом; для нескольких обязательных разделов это доля найденных разделов.',
        'Сравнение поиска не является сравнением качества двух генераторов ответов.', '',
        '| ID | Ожидание | Найдено top-3 | Проверка ответа | Время, с |', '|---|---|---|---|---:|',
    ]
    for r in rows:
        md.append(f'| {r["id"]} | {"ответ" if r["answerable"] else "отказ"} | '
                  f'{", ".join(r.get("semantic_sections",[])) or "—"} | '
                  f'{"PASS" if r.get("passed") else "FAIL"} | {r.get("seconds",0):.2f} |')
    usage=summary['usage']
    md += ['',f'Вызовов чата: {usage["chat_calls"]}; вызовов эмбеддингов: {usage["embedding_calls"]}.',
           f'Известная стоимость API: ${usage["known_cost_usd"]:.6f}; вызовов с неизвестной стоимостью: {usage["unknown_cost_calls"]}.',
           'Стоимость индексации указана отдельно в summary.json; cache hit не вызывает embedding API.',
           'Прямой retrieval измеряется перед агентом и может прогреть кэш точных запросов; парафразы агента могут вызвать новые embedding-запросы.',
           '', 'Это автоматическая проверка, а не независимая экспертная оценка всех формулировок.',
           'Нужно вручную прочитать ответы и спорные ошибки. Трейсы находятся в traces/.', '']
    (output/'summary.md').write_text('\n'.join(md),encoding='utf-8')

    # Изображение строится из реальных результатов, это не скриншот терминала.
    height=210+len(rows)*33
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1050" height="{height}" viewBox="0 0 1050 {height}">',
         '<rect width="100%" height="100%" fill="#f1f6f8"/>',
         '<style>text{font-family:Arial,sans-serif;fill:#183247} .small{font-size:14px}</style>',
         '<text x="30" y="42" font-size="26" font-weight="bold">Olist: проверка базы знаний</text>',
         f'<text x="30" y="72" class="small">{escape(model)} · {len(rows)}/{total_questions} вопросов · автоматические проверки {summary["passed"]}/{len(rows)}</text>',
         f'<text x="30" y="101" class="small">Recall@3: слова {pct(summary["lexical_recall_at_3"])} · векторы {pct(summary["semantic_recall_at_3"])} · отказы {summary["negative_passed"]}/{len(negatives)}</text>',
         '<rect x="25" y="122" width="1000" height="32" rx="5" fill="#183247"/>']
    for x,title in [(40,'ID'),(145,'Ожидание'),(290,'Разделы top-3'),(705,'Ответ'),(850,'Время, с')]:
        svg.append(f'<text x="{x}" y="144" font-size="14" style="fill:white">{title}</text>')
    for i,r in enumerate(rows):
        y=157+i*33
        svg.append(f'<rect x="25" y="{y}" width="1000" height="31" fill="{ "white" if i%2==0 else "#e3edf0"}"/>')
        values=[(40,r['id']),(145,'ответ' if r['answerable'] else 'отказ'),
                (290,', '.join(r.get('semantic_sections',[])) or '—'),
                (705,'PASS' if r.get('passed') else 'FAIL'),(850,f'{r.get("seconds",0):.2f}')]
        for x,value in values:
            svg.append(f'<text x="{x}" y="{y+21}" font-size="15">{escape(value)}</text>')
    svg += [f'<text x="30" y="{height-20}" class="small">Визуализация фактического прогона; точность проверяется рубрикой и ручным просмотром.</text>', '</svg>']
    (output/'results.svg').write_text('\n'.join(svg),encoding='utf-8')
    return summary


def update_readme(output):
    relative=output.resolve().relative_to(ROOT)
    block=(f'<!-- KNOWLEDGE_EVAL_START -->\n## Последний прогон базы знаний\n\n'
           f'![Результаты проверки базы знаний]({relative.as_posix()}/results.svg)\n\n'
           f'[Таблица и методика]({relative.as_posix()}/summary.md) · '
           f'[Метрики JSON]({relative.as_posix()}/summary.json) · '
           f'[Результаты и ответы]({relative.as_posix()}/results.jsonl)\n\n'
           'Изображение сгенерировано из реального прогона, это не скриншот терминала. '
           'Автоматические оценки требуют ручного просмотра.\n<!-- KNOWLEDGE_EVAL_END -->')
    path=ROOT/'README.md'
    text=path.read_text(encoding='utf-8')
    start=text.find('<!-- KNOWLEDGE_EVAL_START -->')
    if start>=0:
        end=text.index('<!-- KNOWLEDGE_EVAL_END -->',start)+len('<!-- KNOWLEDGE_EVAL_END -->')
        text=text[:start]+block+text[end:]
    else:
        text+='\n'+block+'\n'
    path.write_text(text,encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--index',action='store_true')
    parser.add_argument('--model',default='openai/gpt-4o-mini')
    parser.add_argument('--limit',type=int)
    parser.add_argument('--output',type=Path,default=ROOT/'reports/knowledge/latest')
    parser.add_argument('--update-readme',action='store_true')
    args=parser.parse_args()
    questions=load_questions(DEFAULT_DATA)
    if args.limit is not None and not 1<=args.limit<=len(questions):
        parser.error('Некорректный limit.')
    selected=questions[:args.limit] if args.limit else questions
    if not args.run:
        print(f'Набор готов: {len(questions)} вопросов, 10 с ответом и 5 без ответа.')
        print('Для реальных платных запросов: --run. --index создаёт/обновляет индекс правил.')
        return 0
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    (output/'traces').mkdir(exist_ok=True)
    ledger.calls.clear()
    client=create_milvus_client()
    try:
        if args.index:
            print('Индексация:',index_knowledge(client=client),flush=True)
        elif not client.has_collection(collection_name='olist_rules_emb_v1'):
            raise RuntimeError('Нужна первичная индексация: добавьте --index.')
    finally:
        client.close()
    index_usage=deepcopy(ledger.calls)
    rows=[]
    for q in selected:
        print(f'[{len(rows)+1}/{len(selected)}] {q["id"]}: {q["question"]}',flush=True)
        ledger.calls.clear()
        started=time.perf_counter()
        row={key:q[key] for key in ('id','question','answerable','expected_sections')}
        messages=[]
        try:
            lexical=search_knowledge(q['question'],limit=3)
            semantic=semantic_search(q['question'],limit=3)
            row.update(lexical_sections=[m['section'] for m in lexical],
                       semantic_sections=[m['section'] for m in semantic])
            for name,matches in [('lexical',lexical),('semantic',semantic)]:
                for k in (1,3):
                    row[f'{name}_recall_at_{k}']=recall_at(q['expected_sections'],matches,k)
            messages=[{'role':'system','content':KNOWLEDGE_SYSTEM_PROMPT},
                      {'role':'user','content':'Сохранённые предпочтения: {}'},
                      {'role':'user','content':'Дата обращения: 2018-01-13\n'+q['question']}]
            model_answer=agent_loop(messages,args.model,tool_names=['knowledge_base','draft_reply'],
                                    max_steps=6,tool_executor=_scoped_executor('evaluation',{'evaluation'},set(),
                                                                            request_date=date(2018,1,13)))
            row.update(grade_answer(q,messages))
            row['model_answer']=model_answer
        except Exception as error:
            row.update(passed=False,completed=False,checks={'runtime_error':False},
                       error_type=type(error).__name__,answer='')
        row['seconds']=round(time.perf_counter()-started,3)
        row['usage_calls']=deepcopy(ledger.calls)
        rows.append(row)
        (output/'traces'/f'{q["id"]}.json').write_text(json.dumps(messages,ensure_ascii=False,indent=2),encoding='utf-8')
        write_report(rows,output,args.model,len(questions),index_usage)
        print('  '+('PASS' if row['passed'] else 'FAIL')+'; '+row.get('answer','')[:100],flush=True)
        # Не продолжать платный прогон после инфраструктурного сбоя.
        if 'error_type' in row:
            break
    summary=write_report(rows,output,args.model,len(questions),index_usage)
    if args.update_readme:
        update_readme(output)
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    print('Отчёт:',output,flush=True)
    return 0 if all(r.get('passed') for r in rows) and len(rows)==len(selected) else 1


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f'Прогон не запущен: {type(error).__name__}. Проверьте Milvus, индекс и доступ к API.',file=sys.stderr)
        if isinstance(error, RuntimeError):
            print(str(error),file=sys.stderr)
        raise SystemExit(2)
