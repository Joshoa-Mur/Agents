from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Flowable
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_LEFT

ROOT=Path('/Users/evgeniy/dev/train_projects/AI Agents/project')
OUT=ROOT/'output/pdf/embed_cached_junior_guide.pdf'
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
  labels=[('01','Прочитать'),('02','Найти пропуски'),('03','Вычислить'),('04','Сохранить')]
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

code_style=ParagraphStyle('snippet',fontName='Code',fontSize=8.8,leading=12,
                         textColor=NAVY,backColor=LIGHT,borderPadding=9,
                         spaceBefore=6,spaceAfter=11)
def code(s):
 s=textwrap.dedent(s).strip('\n')
 compile(s,'<guide>','exec')
 assert all(pdfmetrics.stringWidth(line,'Code',8.8)<469 for line in s.splitlines())
 story.append(Preformatted(s,code_style))
def page(n,heading,sub):
 if n>1: story.append(PageBreak())
 title(n,heading,sub)

page(1,'Кэш эмбеддингов: напиши сам','Небольшое упражнение • Только embeddings.py • Без Milvus и новых инструментов')
add('<b>Цель:</b> повторный запрос одинаковых текстов использует сохранённые векторы и не вызывает API. Мы строим обёртку над уже работающей embed_text, а не вторую функцию вычисления эмбеддингов.')
story.append(Route())
table(['Уже есть','Назначение'],[
 ['embed_text(texts)','Вызывает API и возвращает векторы в порядке текстов.'],
 ['make_cache_key(text)','Даёт ключ с учётом текста, модели и настроек.'],
 ['embed_cached(texts)','Тебе предстоит написать: читает файл и вычисляет только недостающее.'],
], [172,323])
h('Где писать и что хранить')
add('В src/project/embeddings.py, после make_cache_key и до блока __main__. Добавь CACHE_PATH = ROOT / "data" / "knowledge" / "embedding_cache.json". Сам Path ничего не создаёт.')
code('''
# Пример структуры, не реальные ключи и не реальные векторы.
cache = {
    "key_A": [0.1, 0.2],
    "key_B": [0.3, 0.4],
}
''')
add('Ключ - результат make_cache_key, значение - список чисел. key_A здесь только короткое обозначение хэша. В реальном файле ключ длинный, а вектор содержит 1536 чисел. Это общий кэш правил, не память клиента.')
box('Договор функции','Вход: список строк. Выход: список векторов той же длины и в том же порядке. Повторы во входе сохраняются в выходе, но не требуют повторного вычисления. Пустой список → [], без API.')
add('Не переписывай всё сразу. На странице 2 сначала получи правильные промежуточные словари и списки. Полной реализации здесь намеренно нет: используем этапы, подсказки и проверки.','small')

page(2,'Первая половина: без API','Сделай только загрузку, ключи и список недостающих текстов. Выведи промежуточные значения.')
h('1. Прочитать кэш')
add('Файл есть → json.load/json.loads. Файла нет → {}. Загружен не словарь → ValueError. Повреждённый JSON пока тоже означает явную ошибку: не обнуляй файл и не пересчитывай всё незаметно за деньги.')
h('2. Получить ключи')
add('Вычисли make_cache_key для каждого текста. Сохрани обычный список keys: он нужен для восстановления порядка, поэтому повторы здесь не удаляем.')
table(['texts','keys','cache до вызова'],[
 ['A, B, A','kA, kB, kA','Уже есть kA → vector_A'],
], [140,150,205])
h('3. Собрать missing')
add('missing - отдельный словарь «ключ → исходный текст». Пройди по парам ключ/текст. Если ключа нет в cache, добавь пару в missing. Словарь не создаст второй kA для повторяющегося A.')
code('''
# Подсказка для параллельного обхода двух списков:
for key, text in zip(keys, texts):
    # TODO: проверить наличие key в cache.
    # TODO: при отсутствии добавить пару в missing.
    pass
''')
add('Для примера выше ожидаем missing = {kB: B}. Это ещё не векторы, а только тексты, которые предстоит отправить в API.')
box('Проверка перед продолжением','[  ] Нет файла: cache пустой.<br/>[  ] A уже сохранён: missing содержит только B.<br/>[  ] Вход A, A при пустом кэше: в missing одна запись.<br/>[  ] keys всё ещё содержит столько элементов, сколько texts.<br/>[  ] API ещё ни разу не вызывался.')
h('Каркас, который заполняешь по порядку')
code('''
def embed_cached(texts: list[str]) -> list[list[float]]:
    # 1. Проверить вход. 2. Загрузить cache.
    # 3. Получить keys. 4. Собрать missing.
    # Пока выведи cache, keys, missing для проверки.
    ...
''')

page(3,'Вторая половина: дополнить и вернуть','После проверки missing подключаем существующую embed_text. Её тело менять не нужно.')
h('4. Получить только недостающие векторы')
add('Если missing пустой - API не нужен. Если нет - передай тексты missing в embed_text. Проверь, что число результатов равно числу отправленных текстов. Сопоставь ключи missing с новыми векторами в том же порядке и добавь их в cache.')
add('Используй zip, как на предыдущей странице. Не сопоставляй новые векторы со всем keys: в keys есть уже закэшированные тексты и повторы.')
h('5. Вернуть в исходном порядке')
add('Пройди по keys и достань каждый вектор из обновлённого cache. Не возвращай list(cache.values()): там могут быть записи от прошлых запросов, и их порядок не обязан совпадать с texts.')
table(['Вход','API вычисляет','Функция возвращает'],[
 ['A, B, A; A уже в файле','Только B','vector_A, vector_B, vector_A'],
 ['B, A; оба в файле','Ничего','vector_B, vector_A'],
], [190,100,205])
h('6. Проверить и сохранить')
add('Перед возвратом проверь используемые векторы: непустые списки чисел, конечные значения, одинаковая размерность и ненулевой вектор. Старые данные из файла тоже проверяются; корректность ответа API не гарантирует корректность файла.')
add('Если были новые записи, создай папку через CACHE_PATH.parent.mkdir(parents=True, exist_ok=True) и сохрани JSON. Когда первая версия работает, добавь запись во временный файл и os.replace: ошибка не должна обнулить старый кэш.')
box('Условия, которые нельзя потерять','Не было новых данных → файл можно не перезаписывать.<br/>Ошибка API → не сохранять неготовый результат.<br/>Новые и старые векторы разных размерностей → ошибка до сохранения.<br/>Смена модели/настроек должна менять ключ, а не смешивать пространства векторов.')
add('Текущая make_cache_key уже включает текст, модель, pipeline_version и dimensions=None. Если позже начнёшь задавать dimensions в API, обнови и конфигурацию ключа. Для первых тестов безопасного поведения не нужен реальный API.','small')

page(4,'Проверь без оплаты','Сначала fake-функция и временный файл. Реальный кэш с игрушечными векторами не смешиваем.')
add('После реализации запусти эту проверку отдельным скриптом из корня с PYTHONPATH=src. Она подставляет вычисление и направляет файл во временную папку. Настоящий API не вызывается.')
code('''
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import project.embeddings as emb

calls = []

def fake_embed(texts):
    calls.append(list(texts))
    return [[float(len(text)), 1.0] for text in texts]

with TemporaryDirectory() as folder:
    with patch.object(emb, "CACHE_PATH", Path(folder) / "cache.json"):
        with patch.object(emb, "embed_text", side_effect=fake_embed):
            first = emb.embed_cached(["A", "BB", "A"])
            second = emb.embed_cached(["BB", "A"])

assert calls == [["A", "BB"]]
assert first == [[1.0, 1.0], [2.0, 1.0], [1.0, 1.0]]
assert second == [[2.0, 1.0], [1.0, 1.0]]
print("Повторы не пересчитываются, порядок сохранён")
''')
table(['Дополнительная проверка','Ожидание'],[
 ['После A, B запросить A, C','В fake/API ушёл только C.'],
 ['Заново загрузить сохранённый JSON','Векторы восстановились с диска.'],
 ['Изменить текст или модель','Получился другой ключ.'],
 ['Пустая строка / повреждённый файл','Явная ошибка, без потери старого файла.'],
 ['Ошибка записи','Старый кэш сохранился после добавления атомарной записи.'],
], [247,248])
box('Что прислать следующим','Свой embed_cached с загрузкой cache, построением keys и missing. Если эта половина понятна и работает, дописывай вызов embed_text и восстановление порядка. Milvus пока не трогаем.')
add('После кэша в ДЗ2 ещё останутся индекс Milvus, поиск по смыслу, обёртка knowledge_base и проверка 10 вопросов с ответом + 5 без ответа. Для понимания полезно самостоятельно пройти путь от вопроса до найденного фрагмента.','small')

def decorate(c,doc):
 c.saveState();w,h=doc.pagesize
 c.setStrokeColor(TEAL);c.setLineWidth(2);c.line(42,h-30,w-42,h-30)
 c.setFont('Body',8);c.setFillColor(GRAY);c.drawString(42,h-23,'OLIST / EMBED_CACHED / ПРАКТИКУМ ДЛЯ САМОСТОЯТЕЛЬНОЙ РАБОТЫ')
 c.setStrokeColor(colors.HexColor('#D7E1E8'));c.setLineWidth(.5);c.line(42,37,w-42,37)
 c.setFont('Body',8);c.drawString(42,24,'ДЗ2 • Один небольшой блок • 30 ноября 2026')
 c.drawRightString(w-42,24,f'{doc.page} / 4');c.restoreState()
doc=SimpleDocTemplate(str(OUT),pagesize=(595.28,841.89),leftMargin=50,rightMargin=50,
                      topMargin=52,bottomMargin=49,title='embed_cached: самостоятельная реализация',
                      author='Support-agent: учебный практикум')
doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
print(OUT)
