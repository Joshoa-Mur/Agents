from pathlib import Path
import json
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Flowable
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_LEFT

ROOT=Path('/Users/evgeniy/dev/train_projects/AI Agents/project')
OUT=ROOT/'output/pdf/olist_semantic_search_workbook.pdf'
FONT=Path('/System/Library/Fonts/Supplemental')
for name,file in [('Body','Arial.ttf'),('Bold','Arial Bold.ttf'),('Code','Courier New.ttf')]:
 pdfmetrics.registerFont(TTFont(name,str(FONT/file)))
pdfmetrics.registerFontFamily('Body',normal='Body',bold='Bold',italic='Body',boldItalic='Bold')
NAVY=colors.HexColor('#142D45'); TEAL=colors.HexColor('#147D78'); GRAY=colors.HexColor('#526273'); LIGHT=colors.HexColor('#EFF5F6'); GOLD=colors.HexColor('#F4B544')
styles={
 'body':ParagraphStyle('body',fontName='Body',fontSize=10.4,leading=14.5,textColor=NAVY,spaceAfter=7),
 'small':ParagraphStyle('small',fontName='Body',fontSize=9,leading=12.5,textColor=GRAY,spaceAfter=5),
 'h1':ParagraphStyle('h1',fontName='Bold',fontSize=25,leading=29,textColor=NAVY,spaceAfter=14),
 'h2':ParagraphStyle('h2',fontName='Bold',fontSize=13.5,leading=18,textColor=TEAL,spaceBefore=10,spaceAfter=7),
 'label':ParagraphStyle('label',fontName='Bold',fontSize=9,leading=13,textColor=TEAL,spaceAfter=9),
 'code':ParagraphStyle('code',fontName='Code',fontSize=9,leading=13,textColor=NAVY,backColor=LIGHT,borderPadding=9,spaceBefore=6,spaceAfter=12),
 'cell':ParagraphStyle('cell',fontName='Body',fontSize=9.2,leading=12.4,textColor=NAVY),
 'th':ParagraphStyle('th',fontName='Bold',fontSize=9.2,leading=12.4,textColor=colors.white),
}
story=[]
def p(t,kind='body'): return Paragraph(t,styles[kind])
def add(t,kind='body'): story.append(p(t,kind))
def title(n,t,sub):
 add(f'ДЗ2 / ОПЦИОНАЛЬНАЯ ЧАСТЬ / ШАГ {n}','label'); add(t,'h1'); add(sub,'small')
def h(t): add(t,'h2')
def bullet(t): add('• '+t)
def check(t): add('[  ] '+t)
def box(title,text):
 t=Table([[p(title,'h2')],[p(text)]],colWidths=[495])
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,0),0),('BOTTOMPADDING',(0,-1),(-1,-1),8)])); story.append(t);story.append(Spacer(1,10))
def table(head,rows,widths):
 data=[[p(escape(x),'th') for x in head]]+[[p(x,'cell') for x in row] for row in rows]
 t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]));story.append(t);story.append(Spacer(1,9))
class Route(Flowable):
 def __init__(self): Flowable.__init__(self); self.width=495;self.height=76
 def draw(self):
  labels=[('01','Один вектор'),('02','Кэш'),('03','Milvus'),('04','Проверки')]
  for i,(n,t) in enumerate(labels):
   x=i*126
   self.canv.setFillColor(LIGHT);self.canv.roundRect(x,8,116,62,8,fill=1,stroke=0)
   self.canv.setFillColor(TEAL);self.canv.setFont('Bold',13);self.canv.drawString(x+10,49,n)
   self.canv.setFillColor(NAVY);self.canv.setFont('Body',9);self.canv.drawString(x+10,28,t)
   if i<3:
    self.canv.setStrokeColor(TEAL);self.canv.line(x+117,39,x+124,39)
    self.canv.line(x+121,42,x+124,39);self.canv.line(x+121,36,x+124,39)

from reportlab.platypus import Preformatted
import textwrap

code_style=ParagraphStyle('snippet',fontName='Code',fontSize=8.7,leading=11.8,
                         textColor=NAVY,backColor=LIGHT,borderPadding=9,
                         spaceBefore=6,spaceAfter=11)
code_snippets=[]
def code(source,language='python'):
 source=textwrap.dedent(source).strip('\n')
 for line in source.splitlines():
  assert pdfmetrics.stringWidth(line,'Code',8.7)<469, ('Long code line',line)
 if language=='python':
  compile(source,'<guide-example>','exec')
  code_snippets.append(source)
 story.append(Preformatted(source,code_style))
def page(number,heading,subtitle):
 if number>1: story.append(PageBreak())
 title(number,heading,subtitle)
def source_note(numbers):
 add('Официальная справка: '+', '.join(f'[{n}]' for n in numbers)+'. Ссылки собраны на странице 16.','small')

# 1
page(1,'Поиск по смыслу: рабочая тетрадь','От готовых фрагментов Olist до Milvus • Подробный гайд • 30 ноября 2026')
add('<b>Цель:</b> самостоятельно написать слой, который превращает текст в вектор, сохраняет вектор рядом с правилом и находит подходящие правила по вопросу. Генерацию ответа и скилл knowledge_base подключим после проверки поиска.')
story.append(Route())
h('Где ты находишься')
add('Уже есть knowledge.py: load_chunks() отдаёт 9 фрагментов с текстом, common_context и метаданными. search_knowledge() ищет слова. Эту версию оставляем как базовую линию, а векторный вариант пишем отдельно.')
h('Что означают новые слова')
table(['Слово','Простое объяснение'],[
 ['Эмбеддинг / вектор','Список чисел, вычисленный специальной моделью для текста.'],
 ['Размерность','Количество чисел в одном векторе. Не число слов в тексте.'],
 ['Cosine similarity','Мера близости направлений векторов. Не вероятность истины.'],
 ['Коллекция Milvus','Именованное хранилище записей с векторами и метаданными.'],
 ['Индексирование','Подготовка и запись правил заранее, не внутри каждого ответа.'],
 ['Поиск','Один вектор вопроса + выбор ближайших записей коллекции.'],
], [128,367])
box('Как пользоваться гайдом','Иди по страницам по порядку. На каждой есть действие и критерий готовности. Кодовые блоки - отдельные примеры, не один готовый скрипт. TODO в заготовках нужно реализовать самому; имена общих переменных объяснены по ходу.')
add('Этот документ не запускает API, не меняет код агента и не устанавливает зависимости. Примеры API сверены с официальной документацией; доступ к провайдеру и совместимость окружения проверишь при первом запуске.','small')

# 2
page(2,'Сначала раздели два процесса','Самая важная архитектурная мысль: документы индексируются заранее, вопрос ищется отдельно.')
table(['Подготовка индекса','Ответ на новый вопрос'],[
 ['load_chunks()','Получить query'],
 ['Собрать текст каждого фрагмента','Проверить query, limit и фильтры'],
 ['Получить эмбеддинги через кэш','Получить эмбеддинг только вопроса'],
 ['Записать строки в Milvus','Выполнить поиск по готовой коллекции'],
 ['Сохранить модель, размерность и версию','Вернуть найденный текст и источник'],
], [247,248])
h('Предложенные файлы')
code(r'''
src/project/embeddings.py       # API эмбеддингов и кэш
src/project/vector_knowledge.py # Milvus: схема, запись, поиск
scripts/index_knowledge.py      # подготовить индекс явно
scripts/check_semantic.py       # проверить вопросы без генерации
''','text')
add('Имена - рекомендация. knowledge.py не переписываем: он остаётся источником фрагментов и лексическим baseline. Файлы выше пока предстоит создать.')
h('Интерфейсы, к которым идём')
code(r'''
def build_embedding_text(chunk: dict) -> str:
    ...

def embed_texts(texts: list[str]) -> list[list[float]]:
    ...

def embed_cached(texts: list[str]) -> list[list[float]]:
    ...

def semantic_search(query: str, *, section=None,
                    version="v0", limit=3) -> list[dict]:
    ...
''')
add('<b>Не импортируй agent_loop/chat в embeddings.py.</b> Здесь используется endpoint эмбеддингов, а не чат. После регистрации knowledge_base такой импорт может создать цикл зависимостей: tools → knowledge_base → embeddings → agent_loop → tools.')
box('Проверка понимания','Почему нельзя в semantic_search каждый раз вызывать embed_texts для всех правил? Потому что мы заново оплатим и повторим подготовку корпуса, хотя меняется только вопрос.')

# 3
page(3,'Подготовь окружение и Milvus','Сначала инфраструктура без платных запросов. Не запускай два сервера на одном порту.')
add('В твоём hw_2/docker-compose.yml уже указан Milvus v2.6.24. В проектном окружении сейчас Python 3.13, OpenAI SDK установлен, pymilvus ещё нет. Все команды ниже выполняются из корня project.')
code(r'''
uv run python -V
uv add "pymilvus>=2.6,<2.7"
docker --version
docker compose version
''','shell')
add('uv add изменит pyproject.toml и uv.lock. Если зависимость не ставится, сохрани точный текст ошибки; не меняй Python и зависимости вслепую. Примеры Milvus в гайде ориентированы на SDK 2.6.x.')
code(r'''
docker compose -f ../hw_2/docker-compose.yml up -d milvus
docker compose -f ../hw_2/docker-compose.yml ps
curl -f http://localhost:9091/healthz
''','shell')
add('Если сервис уже запущен для обязательной части, используй его. Docker хранит данные в volume; перезапуск контейнера не равен очистке коллекций. Не удаляй чужие коллекции и не сбрасывай volume ради подключения.')
h('Проверь соединение')
code(r'''
from pymilvus import MilvusClient

milvus_client = MilvusClient(uri="http://localhost:19530")
print(milvus_client.list_collections())
milvus_client.close()
''')
add('Это локальный адрес сервера, не путь к DuckDB и не адрес OpenRouter. В текущем учебном compose нет включённой авторизации; не выставляй такой сервер наружу. Attu необязателен, для работы достаточно Python-клиента.')
box('Готово, когда','Сервис healthy, Python выводит список коллекций, ошибок подключения нет. Платных запросов ещё не было. Дальше Docker не трогаем, пока не понадобится схема и запись.')
add('На первом шаге используем существующий compose по относительному пути. Для независимого запуска проекта его позже нужно будет положить в сам репозиторий проекта.','small')
source_note([4])

# 4
page(4,'Получи один эмбеддинг','Первый платный шаг. Это специальная embedding-модель, не gpt-4o-mini для чата.')
add('Для совместимого с текущим OpenRouter маршрута используем openai/text-embedding-3-small. Не подставляй его в chat(): обращение идёт к embeddings. Ключ берём из окружения/.env и не печатаем.')
code(r'''
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[2]  # embeddings.py
load_dotenv(ROOT / ".env")
key = os.getenv("OPENROUTER_API_KEY")
if not key:
    raise RuntimeError("OPENROUTER_API_KEY is missing")

embedding_client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=key,
    timeout=60.0,
    max_retries=2,
)
EMBED_MODEL = "openai/text-embedding-3-small"

response = embedding_client.embeddings.create(
    model=EMBED_MODEL,
    input=["При опоздании компенсируется доставка."],
    encoding_format="float",
)
vector = response.data[0].embedding
print(len(vector), vector[:5])
''')
add('Клиент - объект для запросов. input - список входных текстов. response.data - элементы результата; embedding - список чисел. Напечатай только длину и несколько первых чисел. Не сохраняй весь ответ API с заголовками и секретами.')
add('У этой модели стандартная размерность 1536, но в коде проверяй фактическую длину результата. Случайно обрезать список нельзя. Если задаёшь dimensions явно, это становится частью конфигурации индекса и ключа кэша.')
box('Готово, когда','Получен непустой список конечных чисел; длина известна. Это не ответ на вопрос и не обучение модели: из текста получено представление для сравнения.')
add('Помести проверочный вызов в отдельный скрипт или под if __name__ == "__main__". Импорт embeddings.py не должен запускать API. Не встраивай платный вызов в обычный pytest.','small')
source_note([1,2,3])

# 5
page(5,'Оберни API в embed_texts','Одна строка корпуса должна соответствовать одному вектору. Нельзя потерять порядок.')
add('Сначала сделай функцию без кэша. Клиента и модель можно передать аргументами или получить через отдельную фабрику. Ниже embedding_client и EMBED_MODEL - объекты со страницы 4.')
code(r'''
def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    if any(not isinstance(t, str) or not t.strip() for t in texts):
        raise ValueError("Embedding inputs must be non-empty strings")

    response = embedding_client.embeddings.create(
        model=EMBED_MODEL,
        input=texts,
        encoding_format="float",
    )
    items = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in items] != list(range(len(texts))):
        raise ValueError("Unexpected embedding response indices")
    vectors = [item.embedding for item in items]
    # TODO: проверить типы чисел, isfinite и одинаковую длину.
    return vectors
''')
h('Что именно проверить до сохранения')
bullet('Число векторов равно числу входных строк. Первый вектор относится к первой строке, а не к первой найденной записи кэша.')
bullet('Размерность каждого вектора одинакова и совпадает с конфигурацией. Нет NaN, infinity и пустых списков; для cosine нужен ненулевой вектор.')
bullet('Для девяти разделов достаточно небольшого batch. Для большого корпуса понадобится разбиение с учётом лимитов входных токенов провайдера.')
h('Функция не должна скрывать сбой')
add('Ошибка API - не []. Пустой список означает отсутствие входов или результатов по контракту, а не неисправность провайдера. Не записывай ошибочный ответ в кэш. Повторные попытки должны быть ограничены, 401/402 не лечатся бесконечным повтором.')
add('Сохраняй usage и время отдельным событием embedding-вызова. Если cost не вернулся, стоимость неизвестна, а не ноль. Передавай функцию учёта снаружи или используй независимый модуль учёта: не импортируй agent_loop из embedding-слоя.','small')
box('Самопроверка','Два текста → два вектора одинаковой длины в правильном порядке. Проверка на пустой строке падает до API; тест с подставным ответом не тратит деньги.')
source_note([1,2])

# 6
page(6,'Подготовь текст и дисковый кэш','Кэш сохраняет результат вычисления. Он не является индексом Milvus.')
code(r'''
from hashlib import sha256
import json

def build_embedding_text(chunk: dict) -> str:
    return chunk["common_context"] + "\n\n" + chunk["text"]

def make_cache_key(text, model, dimensions, pipeline_version):
    payload = {
        "provider": "openrouter",
        "model": model,
        "dimensions": dimensions,
        "pipeline_version": pipeline_version,
        "text": text,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return sha256(encoded.encode("utf-8")).hexdigest()
''')
add('chunk_id недостаточно: текст под тем же ID может измениться. Для нашего первого прогона pipeline_version="rules-text-v1", dimensions=None означает стандарт модели. Фактическую длину дополнительно храним в записи кэша и проверяем.')
h('Алгоритм embed_cached, который напишешь сам')
add('1. Загрузить JSON-кэш с диска; при отсутствии начать с пустого словаря.<br/>2. Вычислить ключ для каждой строки и запомнить исходный порядок.<br/>3. Собрать уникальные отсутствующие ключи.<br/>4. Отправить в embed_texts только отсутствующие тексты.<br/>5. Проверить векторы, добавить их в кэш и атомарно сохранить файл.<br/>6. Вернуть векторы по исходному списку ключей, включая повторы.')
add('Предлагаемый путь: data/knowledge/embedding_cache.json. В записи: key, model, dimension, vector. В кэше должны быть только проверенные векторы; повреждённый файл нельзя тихо считать успешной загрузкой.')
box('Проверки кэша без модели','[  ] Один и тот же batch дважды вызывает fake API один раз.<br/>[  ] Изменение одного текста пересчитывает только его.<br/>[  ] Дубликаты входов не вызывают лишний расчёт.<br/>[  ] Смена модели/размерности/подготовки не использует старый вектор.<br/>[  ] После перезапуска кэш читается с диска.')
add('Общий контекст повторяется у девяти разделов. Начни с текущего формата, затем при измерении можно сравнить вариант «заголовок + правило» без общего контекста. Меняй pipeline_version, если меняется подготовка текста.','small')

# 7
page(7,'Пойми поиск до Milvus','Для девяти фрагментов можно сначала посчитать близость обычным Python. Это учебная проверка.')
code(r'''
from math import isfinite, sqrt

def cosine(a: list[float], b: list[float]) -> float:
    if not a or len(a) != len(b):
        raise ValueError("Different or empty vector dimensions")
    if not all(isfinite(x) for x in a + b):
        raise ValueError("Non-finite vector values")
    norm_a = sqrt(sum(x * x for x in a))
    norm_b = sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        raise ValueError("Zero vector")
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (norm_a * norm_b)

assert abs(cosine([1.0, 0.0], [1.0, 0.0]) - 1) < 1e-9
assert abs(cosine([1.0, 0.0], [0.0, 1.0])) < 1e-9
''')
h('Теперь реальный вопрос')
add('Получи векторы подготовленных фрагментов через embed_cached. Получи вектор вопроса «Посылка пришла позже обещанного, что компенсируют?». Для каждого фрагмента вычисли cosine(query_vector, document_vector). Отсортируй по убыванию и выведи section + score + заголовок.')
add('Здесь модель и её параметры для документов и вопросов должны совпадать. Текст вопроса - сам вопрос, а не огромный чат и не словарная схема JSON. У выбранной модели не требуется вручную добавлять инструкции search_query/search_document.')
h('Как читать результат')
add('Ожидаем увидеть R2 среди первых результатов, но не прописываем его принудительно. COSINE больше → ближе. Значение 0.8 не означает «80% вероятности правильного ответа». Не сравнивай это число со score поиска по словам.')
box('Готово, когда','Понимаешь, что сортируется: пары «фрагмент, близость». У одинакового вектора близость около 1; вопросы получают список кандидатов. Если R2 не найден, смотри входной текст и порядок сопоставления, а не меняй сразу промпт агента.')
source_note([7])

# 8
page(8,'Спроектируй коллекцию правил','Теперь переносим уже понятные данные в Milvus. Не смешиваем их с клиентской памятью.')
add('Предлагаемое имя: olist_rules_emb_v1. Это версия поискового индекса, не версия документа v0. Схема фиксирует типы полей и размер вектора. Размерность D берём из проверенного результата embed_texts.')
table(['Поле','Тип / назначение'],[
 ['chunk_id','VARCHAR, primary key, auto_id=False. ID уже есть у фрагмента.'],
 ['vector','FLOAT_VECTOR, dim=D. Вектор подготовленного текста.'],
 ['title, section','VARCHAR. Заголовок и фильтр раздела.'],
 ['document, version','VARCHAR. Источник и версия правил.'],
 ['text, common_context','VARCHAR. Исходная опора для ответа и общие условия.'],
 ['embedding_model','VARCHAR. Контроль модели, которая вычислила вектор.'],
 ['text_hash','VARCHAR. Контроль изменения подготовленного текста.'],
], [142,353])
code(r'''
from pymilvus import DataType, MilvusClient

schema = MilvusClient.create_schema(
    auto_id=False, enable_dynamic_field=False,
)
schema.add_field("chunk_id", DataType.VARCHAR,
                 is_primary=True, max_length=512)
schema.add_field("vector", DataType.FLOAT_VECTOR, dim=D)
for name, size in [
    ("title", 1024), ("section", 128),
    ("document", 1024), ("version", 128),
    ("text", 32768), ("common_context", 32768),
    ("embedding_model", 256), ("text_hash", 64),
]:
    schema.add_field(name, DataType.VARCHAR, max_length=size)
''')
add('Лимиты строк задаются в байтах: русский текст занимает больше одного байта на символ. Перед загрузкой проверь len(value.encode("utf-8")) для своих данных. Большие разделы нужно корректно делить, а не обрезать молча.','small')
box('Почему выключены динамические поля','Опечатка versionn должна вызвать ошибку, а не превратиться в незаметное лишнее поле. Так легче учиться и проверять соответствие схемы записям.')
source_note([4])

# 9
page(9,'Создай индекс и проверь схему','Для девяти записей достаточно точного FLAT-поиска. Сложные ANN-индексы сейчас не нужны.')
code(r'''
milvus_client = MilvusClient(uri="http://localhost:19530")
COLLECTION = "olist_rules_emb_v1"
indexes = MilvusClient.prepare_index_params()
indexes.add_index(
    field_name="vector", index_type="FLAT", metric_type="COSINE",
)

if not milvus_client.has_collection(COLLECTION):
    milvus_client.create_collection(
        collection_name=COLLECTION,
        schema=schema,
        index_params=indexes,
        consistency_level="Strong",
    )
milvus_client.load_collection(collection_name=COLLECTION)
info = milvus_client.describe_collection(collection_name=COLLECTION)
print(info)
''')
add('schema и D - со страницы 8; milvus_client - подключение к локальному Milvus. Strong для учебной проверки упрощает видимость только что записанных данных. Параметры метрики поиска позже должны соответствовать индексу.')
h('Не считай has_collection проверкой совместимости')
add('Коллекция может существовать со старой размерностью. В describe_collection найди поле vector, затем params.dim, и сравни с D. Также проверь primary key и нужные поля. Сравни конфигурацию модели/подготовки с сохранённым манифестом индекса.')
h('Если поменял модель или подготовку')
add('Даже одинаковая длина векторов не означает одинаковое пространство. Не добавляй новые векторы в старый индекс другой модели. Создай новую коллекцию, проверь её и только затем переключи имя активной коллекции. Не удаляй старую автоматически.')
box('Критерий готовности','Коллекция существует, загружена, vector имеет нужную размерность, поля совпадают. Повторный запуск не пересоздаёт коллекцию и не уничтожает данные. Несовместимая схема останавливает индексацию с понятной ошибкой.')
add('В этой тетради используется API MilvusClient 2.6.x. Страницы общих руководств могут открываться на более новой версии; сверяй переключатель версии и ссылки из списка источников.','small')
source_note([4,5,8])

# 10
page(10,'Запиши фрагменты и манифест','Скрипт scripts/index_knowledge.py выполняется явно после изменения источника или модели.')
code(r'''
from hashlib import sha256
from project.knowledge import load_chunks

chunks = load_chunks()
texts = [build_embedding_text(chunk) for chunk in chunks]
vectors = embed_cached(texts)
if len(vectors) != len(chunks):
    raise ValueError("Chunk/vector count mismatch")

rows = []
for chunk, text, vector in zip(chunks, texts, vectors, strict=True):
    rows.append({
        **chunk,
        "vector": vector,
        "embedding_model": EMBED_MODEL,
        "text_hash": sha256(text.encode("utf-8")).hexdigest(),
    })
result = milvus_client.upsert(collection_name=COLLECTION, data=rows)
print(result)
''')
add('В скрипте импортируй embedding-функции из embeddings.py, а подключение и создание коллекции вынеси в vector_knowledge.py. Не путай embedding_client и milvus_client. Все поля rows должны быть объявлены в схеме. Не используй результаты search_chunks как исходные данные: там есть score и matched_words, которые не относятся к документу и схеме.')
h('Почему upsert, а не слепой insert')
add('chunk_id - собственный primary key. Повторная загрузка того же ID должна обновить запись, а не добавить дубли. Upsert это обеспечивает для существующего ключа. Но он не удаляет старые разделы, которых больше нет в документе.')
h('Манифест индекса рядом с кэшем')
add('Сохрани collection, embedding_model, фактическую dimension, pipeline_version, имя источника, версию правил и список chunk_id. Перед поиском проверь соответствие конфигурации. Ключ API в манифест не входит.')
add('Проверь записи через query с фильтром document/version и output_fields=["chunk_id", "section"]. Повторный запуск должен дать тот же набор девяти ID. Удалённые из источника разделы требуют отдельной сверки и очистки только своего индекса либо новой коллекции.')
box('Готово, когда','Реальные девять фрагментов доступны по метаданным. Повторная индексация не увеличивает их число, а API не пересчитывает неизменные тексты благодаря кэшу. Ошибка записи не должна пометить манифест как успешно обновлённый.')
source_note([6,9])

# 11
page(11,'Напиши векторный поиск','Сначала версия с фиксированным фильтром v0, затем добавь необязательный section.')
code(r'''
query = "Посылка пришла позже обещанного, что компенсируют?"
query_vector = embed_cached([query])[0]

raw = milvus_client.search(
    collection_name=COLLECTION,
    data=[query_vector],
    anns_field="vector",
    filter="version == {active_version}",
    filter_params={"active_version": "v0"},
    limit=3,
    output_fields=[
        "chunk_id", "title", "section", "document", "version",
        "text", "common_context", "embedding_model",
    ],
    search_params={"metric_type": "COSINE", "params": {}},
    consistency_level="Strong",
)
''')
add('data - список векторов запросов. Поэтому для одного вопроса всё равно нужны внешние скобки [query_vector]. output_fields определяет, какие тексты и метаданные вернутся; без него можно увидеть только ID.')
h('Добавь фильтр раздела без сборки SQL-подобной строки из входа')
code(r'''
expression = "version == {active_version}"
params = {"active_version": version}
if section is not None:
    expression += " and section == {requested_section}"
    params["requested_section"] = section
# Передай expression и params как filter и filter_params.
''')
add('Параметризованный фильтр отделяет значения от выражения. Применять фильтр нужно внутри поиска: если взять top-3 по всем разделам, а затем удалить чужие, правильная запись может вообще не попасть в результат.')
box('До API и поиска проверь','query не пустой; limit ограничен; активная версия выбрана явно; индекс готов и совместим. Не пересчитывай корпус, не создавай коллекцию и не меняй схему внутри semantic_search.')
source_note([10])

# 12
page(12,'Разбери ответ и сохрани контракт','У Milvus внешний список - по вопросам; внутренний - по найденным фрагментам.')
code(r'''
# Упрощённый пример формы ответа; числа здесь вымышленные.
raw_example = [[{
    "id": "rules-refund-v0-R2",
    "distance": 0.63,
    "entity": {"section": "R2", "text": "..."},
}]]

def normalize_hits(raw: list) -> list[dict]:
    if not raw:
        return []
    return [
        {**hit["entity"], "score": float(hit["distance"])}
        for hit in raw[0]
    ]
''')
add('При COSINE поле distance в этом API содержит значение близости: больше лучше. Не сортируй его по возрастанию из-за названия. В нашем нормализованном результате score относится именно к COSINE; лексический score имеет другой смысл.')
h('Контракт semantic_search')
add('Возвращает list[dict]: chunk_id, title, section, document, version, text, common_context и score. Результат [] допустим, например, если фильтр ничего не пропускает. Ошибка подключения или несовместимый индекс - исключение/явная ошибка, не пустая успешная выдача.')
h('Кандидат не равен ответу')
add('На вопрос про срок банковского зачисления поиск всё равно может вернуть R1 или R3: в них есть возвраты и деньги. Но банковского срока в документе нет. Высокая близость - повод прочитать фрагмент, не разрешение придумать число дней.')
box('Что не делать','Не ставь min_score=0.7 «потому что выглядит уверенно». Сначала посмотри распределения на известных и неизвестных вопросах. Если вводишь порог, настрой его на отдельной проверочной части и явно опиши ограничения; один порог не доказывает наличие ответа.')
add('На этом этапе возвращаем кандидатов. Проверка полноты опоры и честный отказ окончательно проверяются в следующем этапе со скиллом knowledge_base и генерацией ответа.','small')
source_note([7,10])

# 13
page(13,'Измерь, стало ли лучше','Сравни новый поиск с существующим поиском по словам на одинаковых вопросах.')
table(['Запрос для проверки','Ожидаемые разделы'],[
 ['«Передумал покупать, что возвращают?»','R1'],
 ['«Привезли на следующий день после обещанного»','R2'],
 ['«Мне нужно согласование возврата на 450 BRL?»','R3'],
 ['«Посылку ещё везут, обещанный срок прошёл»','R4'],
 ['«В коробке оказался другой товар»','R5'],
 ['«В заказе два товара, хочу вернуть один»','R6'],
 ['«Опоздали и хочу вернуть товар в пределах 7 дней»','R1 и R2'],
], [343,152])
h('Как считать retrieval recall@k')
add('Для вопроса задай набор обязательных разделов E, для поиска получи первые k разделов R. Значение: <b>|E ∩ R| / |E|</b>. Затем усредни по вопросам с ответом. Для одного обязательного R2 получается 0 или 1. Если нужны R1 и R2, один найденный раздел даёт 0.5.')
add('Сравни k=1 и k=3. Выведи для каждого вопроса ожидаемые разделы, найденные разделы, score и статус. Не подставляй ожидаемый section в фильтр при общей оценке: так ты заранее сообщишь поиску ответ. Фильтр проверяется отдельным тестом.')
h('Негативные вопросы')
add('Адрес склада возвратов; срок банковского зачисления; цена обратной пересылки; обмен размера; хранение в пункте выдачи. Этих ответов в текущих правилах нет. Для них recall не считается по пустому эталону: отдельно анализируй ложное принятие кандидата за подтверждение.')
box('Разбор ошибки по порядку','1. Нужное правило было в корпусе?<br/>2. Вектор сопоставлен правильному тексту?<br/>3. Не отфильтрована ли нужная версия?<br/>4. Общий вводный текст не подавил смысл правила?<br/>5. Это действительно вопрос с ответом, а не похожая тема?')
add('Не обещай, что векторный поиск обязательно лучше на девяти фрагментах. Результат сравнения может показать выигрыш словаря, смеси методов или более удачной подготовки текста. Пока измеряем поиск, не качество свободных ответов LLM.','small')

# 14
page(14,'Покрой код тестами без API','Обычный pytest не должен требовать ключ, Docker и оплату эмбеддингов.')
table(['Что проверяем','Как обойтись без реальной модели'],[
 ['Пустой ввод и неправильная размерность','Обычные списки и ожидаемые ValueError.'],
 ['Порядок batch-ответа','Fake API возвращает элементы с index в обратном порядке.'],
 ['Кэш: первый/повторный запрос','Fake embed_texts считает число вызовов.'],
 ['Смена текста и модели','Изменить ключевые параметры, проверить cache miss.'],
 ['Метаданные и upsert','Fake Milvus-клиент запоминает переданные rows.'],
 ['Фильтр и limit','Проверить kwargs вызова search, а не выдумывать серверную фильтрацию в mock.'],
 ['Разбор raw[0] и пустая выдача','Подставить готовый ответ Milvus как словарь/список.'],
 ['Сбой API/сервера','Fake выбрасывает исключение; кэш не записывает мусор.'],
], [180,315])
h('Минимальная заготовка теста кэша')
code(r'''
def test_cache_reuses_embedding(tmp_path, monkeypatch):
    calls = []
    def fake_embed(texts):
        calls.append(list(texts))
        return [[1.0, 0.0] for _ in texts]
    # TODO: направить кэш в tmp_path и подставить fake_embed.
    # embed_cached(["доставка"])
    # embed_cached(["доставка"])
    # assert calls == [["доставка"]]
''')
add('В тестах размерность 2 допустима только для игрушечного fake backend. Не записывай такие векторы в коллекцию реальной модели. Схема тестового клиента/коллекции должна соответствовать тестовой размерности.')
h('Интеграция с живым Milvus - отдельно')
add('После unit-тестов вручную проверь реальную коллекцию: запись → поиск → фильтр R1/R2 → повторный upsert. Для таких проверок используй отдельное имя тестовой коллекции и явный запуск; по умолчанию pytest остаётся офлайн.')
box('Не перепутай два доказательства','Mock-тест доказывает, что код передал filter_params. Только реальная интеграционная проверка показывает, что сервер применил фильтр и вернул правильные записи.')

# 15
page(15,'Диагностика и порядок запусков','Если что-то сломалось, сначала найди слой: API, кэш, схема, индекс или качество выдачи.')
table(['Симптом','Куда смотреть'],[
 ['HTTP 401 / 402','Ключ/доступ или баланс OpenRouter; не ошибка Milvus.'],
 ['HTTP 400 / 404 embeddings','Имя embedding-модели, формат input, доступность endpoint.'],
 ['Connection refused :19530','Контейнер, порт, healthcheck и адрес Milvus.'],
 ['Vector dimension mismatch','Длина вектора и dim схемы; старая модель/коллекция.'],
 ['Есть ID, но нет текста','output_fields и entity в ответе search.'],
 ['Повторно тратятся токены корпуса','Кэш, точный текст ключа; индексация попала в search.'],
 ['Дубли / старые разделы','Primary key, upsert, манифест и удалённые из источника ID.'],
 ['Пусто только с фильтром','Точные section/version; фактически записанные поля.'],
 ['Всё связано с возвратом','Общий контекст доминирует; сравни другую подготовку текста.'],
 ['«Уверенный» ответ на неизвестный вопрос','Похожесть выдана за доказательство; проверь опору и отказ.'],
], [192,303])
h('Что запускать после реализации своих файлов')
code(r'''
# Имена скриптов предложены в гайде; их ещё нужно написать.
PYTHONPATH=src uv run python scripts/prepare_knowledge.py
PYTHONPATH=src uv run python scripts/index_knowledge.py
PYTHONPATH=src uv run python scripts/check_semantic.py
uv run python -m pytest -q
''','shell')
add('Сначала один короткий платный запрос; затем небольшой batch корпуса; потом несколько вопросов. Кэш и ограниченные повторы защищают от лишних расходов. Не запускай большой перебор моделей до проверки соответствия текстов и векторов.')
box('Твой первый самостоятельный результат','Создан embeddings.py. Одному тексту соответствует один проверенный вектор; вызов спрятан от импорта. Следующее упражнение - batch и кэш. Milvus подключается только после понятного локального ранжирования.')

# 16
page(16,'Финишный чеклист и источники','Остановка этого этапа: качественно проверенный поиск. Скилл knowledge_base - следующий слой.')
check('Читаются все 9 фрагментов; общий контекст доступен; исходный текст не обрезан.')
check('Документы и вопросы используют одну модель, размерность и совместимую подготовку.')
check('Кэш переживает перезапуск; повторный индекс не пересчитывает неизменные тексты.')
check('Коллекция правил отдельная; схема, версия и конфигурация индекса проверяются.')
check('Повторный upsert не создаёт дубли; старые версии не выдаются как текущие.')
check('Фильтры применяются сервером, тексты возвращаются через output_fields.')
check('Есть сравнение со словами и разбор вопросов без ответа. Score не трактуется как вероятность.')
check('Unit-тесты офлайн; реальные проверки выполняются отдельно и осознанно.')
check('Ключи и локальные данные Milvus не коммитятся. Манифест не содержит секретов.')
h('Официальные справочники')
refs=[
 (1,'OpenRouter: Embeddings API','https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request'),
 (2,'OpenAI SDK: embeddings.create','https://developers.openai.com/api/reference/python/resources/embeddings/methods/create'),
 (3,'OpenRouter: text-embedding-3-small','https://openrouter.ai/openai/text-embedding-3-small'),
 (4,'Milvus 2.6: create_collection','https://milvus.io/api-reference/pymilvus/v2.6.x/MilvusClient/Collections/create_collection.md'),
 (5,'Milvus 2.6: prepare_index_params','https://milvus.io/api-reference/pymilvus/v2.6.x/MilvusClient/Management/prepare_index_params.md'),
 (6,'Milvus 2.6: upsert','https://milvus.io/api-reference/pymilvus/v2.6.x/MilvusClient/Vector/upsert.md'),
 (7,'Milvus: similarity metrics','https://milvus.io/docs/metric.md'),
 (8,'Milvus 2.6: describe_collection','https://milvus.io/api-reference/pymilvus/v2.6.x/MilvusClient/Collections/describe_collection.md'),
 (9,'Milvus 2.6: query','https://milvus.io/api-reference/pymilvus/v2.6.x/MilvusClient/Vector/query.md'),
 (10,'Milvus 2.6: search и filter_params','https://milvus.io/api-reference/pymilvus/v2.6.x/MilvusClient/Vector/search.md'),
]
for n,label,url in refs:
 add(f'[{n}] <link href="{url}" color="#147D78">{escape(label)}</link>','small')
add('Сверено 30.11.2026. Локальные основания: src/project/knowledge.py, data/knowledge/chunks.json, rules/refund.md и ../hw_2/docker-compose.yml. Гайд задаёт учебную архитектуру, а не гарантирует доступность провайдера или совместимость любой будущей версии SDK.','small')
box('Что показать мне следующим','Свой embed_texts и вывод len(vector), без ключа API и без полного дампа ответа. Потом разберём кэш: это важнее, чем сразу собрать большой файл с Milvus.')

def decorate(c,doc):
 c.saveState();w,h=doc.pagesize
 c.setStrokeColor(TEAL);c.setLineWidth(2);c.line(42,h-30,w-42,h-30)
 c.setFont('Body',8);c.setFillColor(GRAY);c.drawString(42,h-23,'OLIST / ЭМБЕДДИНГИ И ПОИСК ПО СМЫСЛУ / РАБОЧАЯ ТЕТРАДЬ')
 c.setStrokeColor(colors.HexColor('#D7E1E8'));c.setLineWidth(.5);c.line(42,37,w-42,37)
 c.setFont('Body',8);c.drawString(42,24,'ДЗ2 • Практика самостоятельной реализации')
 c.drawRightString(w-42,24,f'{doc.page} / 16');c.restoreState()
doc=SimpleDocTemplate(str(OUT),pagesize=(595.28,841.89),rightMargin=50,leftMargin=50,
                      topMargin=52,bottomMargin=49,title='Olist: эмбеддинги и семантический поиск. Рабочая тетрадь',
                      author='Support-agent: практический гайд')
doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
(ROOT/'tmp/pdfs/semantic_snippets.json').write_text(json.dumps(code_snippets,ensure_ascii=False,indent=2))
print(OUT)
