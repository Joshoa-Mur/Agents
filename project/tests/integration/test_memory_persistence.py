"""Два независимых процесса: восстановление и удаление без LLM."""
import json
import os
from pathlib import Path
import subprocess
import sys


def test_preferences_survive_process_restart_and_deletion(tmp_path):
    source = Path(__file__).resolve().parents[2] / 'src'
    env = dict(os.environ, PYTHONPATH=str(source))
    path = tmp_path / 'memory' / 'facts.json'
    setup = '''
import sys
from pathlib import Path
from project import memory
memory.MEMORY_PATH = Path(sys.argv[1])
memory.load_memory()
'''

    def run(code):
        result = subprocess.run(
            [sys.executable, '-c', setup + code, str(path)],
            env=env, capture_output=True, text=True, check=True,
        )
        return result.stdout

    run("memory.save_facts('client-a', 'preferred_language', 'ru')\n"
        "memory.save_facts('client-b', 'reply_style', 'brief')\n"
        "memory.save_memory()\n")
    restored = json.loads(run('import json\nprint(json.dumps(memory.MEMORY))\n'))
    assert restored == {'client-a': {'preferred_language': 'ru'},
                        'client-b': {'reply_style': 'brief'}}
    run("memory.delete_all('client-a')\nmemory.save_memory()\n")
    restored = json.loads(run('import json\nprint(json.dumps(memory.MEMORY))\n'))
    assert restored == {'client-b': {'reply_style': 'brief'}}
