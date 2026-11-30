"""Проверяет формат сдачи и подозрительные ключи, не печатая их значения."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PATTERN = re.compile(rb'sk-or-v1-[A-Za-z0-9]{30,}|sk-proj-[A-Za-z0-9_-]{30,}')
LOCAL_FILES = {
    'CLAUD.md', 'CLAUDE.md', 'MEMORY_INTEGRATION_PLAN.md', 'TASK.md',
    'try_agent.py', 'scripts/check_semantic.py', 'scripts/index_knowledge.py',
    'src/project/skills/refund.py', 'tests/unit/test_calc_refund.py',
}


def is_local_artifact(name):
    path = Path(name)
    return (name in LOCAL_FILES or name.startswith(('output/', 'tmp/', 'data/raw/',
            'data/memory/', 'data/runtime/', 'data/demo/', 'reports/knowledge/'))
            or any(part.endswith('.egg-info') for part in path.parts)
            or path.suffix == '.ipynb')


def main():
    required = ['README.md','PITCH.md','.env.example','docker-compose.yml','uv.lock',
                'mcp_pins.json','data/eval/support_tasks.jsonl','data/eval/golden_set.jsonl']
    missing = [name for name in required if not (ROOT/name).exists()]
    if missing:
        print('Не хватает:', ', '.join(missing))
        return 1
    # Проверяем весь индекс, а не только изменения последнего коммита.
    tracked = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    leftovers = [name for name in tracked if name and is_local_artifact(name)]
    if leftovers:
        print('Локальные черновики ещё отслеживаются Git:', ', '.join(leftovers))
        return 1
    names = subprocess.check_output(['git','ls-files','-z','--cached','--others','--exclude-standard'],cwd=ROOT).split(b'\0')
    flagged = []
    for raw in names:
        if not raw:
            continue
        path = ROOT / raw.decode()
        if path.is_file() and PATTERN.search(path.read_bytes()):
            flagged.append(str(path.relative_to(ROOT)))
    # Историю проверяем локально, не выдавая совпавшие строки с ключами.
    commits = subprocess.check_output(['git','rev-list','HEAD','--','.'],cwd=ROOT,text=True).splitlines()
    historical = []
    for commit in commits:
        diff = subprocess.check_output(['git','show','--format=','--no-ext-diff',commit,'--','.'],cwd=ROOT)
        if PATTERN.search(diff):
            historical.append(commit[:12])
    print('Проверены файлы проекта и история:', len(commits), 'коммитов.')
    print('Подозрительные файлы:', ', '.join(flagged) or 'нет')
    print('Подозрительные коммиты:', ', '.join(historical) or 'нет')
    print('Проверка сигнатур не доказывает отсутствие секретов других форматов.')
    return int(bool(flagged or historical))


if __name__ == '__main__':
    raise SystemExit(main())
