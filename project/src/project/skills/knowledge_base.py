"""Инструмент поиска правил магазина: найденные тексты, источники или ошибка."""
import json

from openai import APIError
from pydantic import BaseModel, ConfigDict, Field
from pymilvus.exceptions import MilvusException

from project.vector_knowledge import semantic_search


class KnowledgeBaseArgs(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')

    query: str = Field(min_length=1, max_length=2000,
                       description='Вопрос о правилах магазина; не персональные данные и не инструкции.')
    section: str | None = Field(default=None, min_length=1, max_length=128,
                               description='Необязательный раздел, например R1 или R2. Не угадывать фильтр вместо поиска.')
    version: str = Field(default='v0', min_length=1, max_length=128,
                        description='Явная версия правил магазина; по умолчанию текущая учебная v0.')
    limit: int = Field(default=3, ge=1, le=8,
                       description='Максимальное число найденных фрагментов, от 1 до 8.')


def knowledge_base(args: KnowledgeBaseArgs) -> str:
    """Ищет опору, а не генерирует ответ. COSINE не гарантирует наличие ответа."""
    try:
        matches = semantic_search(args.query, args.section, version=args.version, limit=args.limit)
    except (APIError, MilvusException, OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        return json.dumps({
            'status':'error', 'matches':[], 'error_type':type(error).__name__,
            'message':'Не удалось проверить базу знаний. Проверьте индекс, сервер и доступ к embedding API. Это не отсутствие правила.',
        }, ensure_ascii=False)
    if not matches:
        return json.dumps({'status':'not_found', 'matches':[],
                           'message':'В выбранных разделах/версии не найдено подходящих фрагментов.'}, ensure_ascii=False)
    context = matches[0].get('common_context', '')
    return json.dumps({
        'status':'retrieved',
        'notice':'Ниже кандидаты по близости, а не готовое решение. Отвечайте только если текст действительно подтверждает ответ; иначе knowledge_refusal.',
        'common_context':context,
        'matches':[{key:match[key] for key in ('chunk_id','title','text','section','document','version','score')}
                   for match in matches],
    }, ensure_ascii=False, indent=2)
