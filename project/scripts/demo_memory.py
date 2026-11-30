"""Офлайн-демо памяти: настоящие файлы и DuckDB, ответы LLM подставлены.

Из корня: PYTHONPATH=src python scripts/demo_memory.py
Никаких платных запросов, рабочие данные не затрагиваются.
"""
import json
import tempfile
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from unittest.mock import patch

import duckdb

from project import episodes, memory, support
from project import agent_loop as agent


def fake_chat(messages, model, **kwargs):
    if messages[-1].get('role') == 'tool':
        return {'role':'assistant', 'content':'Черновик готов.'}
    facts = json.loads(messages[1]['content'].split(': ', 1)[1])
    english = facts.get('preferred_language') == 'en'
    return {'role':'assistant', 'tool_calls':[{
        'id':'demo-call', 'type':'function', 'function':{
            'name':'draft_reply', 'arguments':json.dumps({
                'reply_type':'clarification', 'request_date':'2018-01-13',
                'clarification_question': 'Which item would you like to return?' if english else 'Какую позицию вы хотите вернуть?',
            }),
        },
    }]}


def fake_extract(text, model):
    # Это заранее заданный ответ, а не демонстрация понимания текста реальной LLM.
    return {'preferred_language':'en', 'reply_style':'brief'} if 'по-английски' in text else {}


def main():
    print('ОФЛАЙН: ответы LLM подставлены. Проверяем интеграцию и сохранение памяти.\n')
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        folder = Path(directory)
        database = folder / 'demo.db'
        with duckdb.connect(str(database)) as con:
            con.execute('CREATE TABLE olist_customers(customer_id VARCHAR, customer_unique_id VARCHAR, customer_email VARCHAR)')
            con.execute("INSERT INTO olist_customers VALUES ('purchase-1','demo-client','demo@example.com')")
            con.execute('CREATE TABLE olist_orders(order_id VARCHAR, customer_id VARCHAR)')
            con.execute("INSERT INTO olist_orders VALUES ('demo-order','purchase-1')")
        for target, value in (
            ('project.support.DB_PATH', database),
            ('project.memory.MEMORY', {}),
            ('project.memory.MEMORY_PATH', folder / 'facts.json'),
            ('project.episodes.EPISODES_PATH', folder / 'episodes.jsonl'),
            ('project.agent_loop.chat', fake_chat),
            ('project.support.extract_preferences', fake_extract),
        ):
            stack.enter_context(patch(target, value))

        def request(label, text):
            print(label)
            print(support.handle_email('demo@example.com',text,date(2018,1,13),'offline-demo'))
            print()

        request('1. Первая сессия: просьба о предпочтениях',
                'Хочу вернуть товар. В дальнейшем отвечайте по-английски и кратко.')
        print('Сохранено:', memory.get_facts('demo-client'), '\n')
        memory.MEMORY.clear()  # Следующий вызов восстанавливает данные из файла.
        request('2. Новая сессия без старой истории', 'Хочу вернуть другой товар.')
        request('3. Просмотр памяти без модели', 'Что ты обо мне помнишь?')
        request('4. Неоднозначное удаление: сначала уточнение', 'Забудь это')
        request('5. Полное забывание без модели', 'Забудь всё обо мне')
        assert memory.get_facts('demo-client') is None
        assert episodes.get_episodes('demo-client') == []
        memory.MEMORY.clear()
        request('6. После забывания: настройки по умолчанию', 'Хочу вернуть товар.')
        assert memory.get_facts('demo-client') is None
    print('Демо завершено. Временные данные удалены, рабочая память не изменена.')


if __name__ == '__main__':
    main()
