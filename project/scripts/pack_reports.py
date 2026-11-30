"""Собирает трассы итогового прогона в один JSONL без новых вызовов модели."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
output = ROOT / 'reports/final/latest'
rows = json.loads((output / 'results.json').read_text())
archive = output / 'traces.jsonl'
existing = {}
if archive.exists():
    existing = {r['id']: r['trace'] for r in map(json.loads, archive.read_text().splitlines())}
traces = []
for row in rows:
    key = row['config'] + '--' + row['task_id']
    if '#' in row['trace']:
        trace = existing[key]
    else:
        trace = json.loads((output / row['trace']).read_text())
    traces.append({'id': key, 'trace': trace})
    row['trace'] = 'traces.jsonl#' + key
archive.write_text(''.join(json.dumps(t, ensure_ascii=False) + '\n' for t in traces))
(output / 'results.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
print('Собрано трасс:', len(traces), '→', archive)
