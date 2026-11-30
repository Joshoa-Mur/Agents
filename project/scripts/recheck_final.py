"""Повторная проверка сохранённых ответов после исправления рубрики. API не вызывается."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from project.final_eval import grade, load_tasks, write_reports

ROOT = Path(__file__).resolve().parents[1]
source = ROOT/'reports/final/latest'
output = ROOT/'reports/final/rechecked'
output.mkdir(parents=True,exist_ok=True)
tasks = {t['id']:t for t in load_tasks()}
rows = json.loads((source/'results.json').read_text())
packed_traces = {}
if (source/'traces.jsonl').exists():
    packed_traces = {r['id']:r['trace'] for r in
                     map(json.loads,(source/'traces.jsonl').read_text().splitlines())}
changes = []
for row in rows:
    if '#' in row['trace']:
        trace = packed_traces[row['trace'].split('#',1)[1]]
    else:
        trace = json.loads((source/row['trace']).read_text())
    checks = grade(tasks[row['task_id']],row['answer'],trace['events'],row['config']!='strong_no_tools')
    checks['no_exception'] = row['error_type'] is None
    success = all(checks.values())
    if success != row['success']:
        changes.append({'config':row['config'],'task':row['task_id'],
                        'before':row['success'],'after':success})
    row['original_success'] = row['success']
    row['manual_review'] = 'development_review; see ../review.md'
    row['checks'],row['success'] = checks,success
    row['trace'] = '../latest/'+row['trace']
(output/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
(output/'changes.json').write_text(json.dumps(changes,ensure_ascii=False,indent=2)+'\n')
write_reports(output,rows,len(tasks))
print(json.dumps(changes,ensure_ascii=False,indent=2))
