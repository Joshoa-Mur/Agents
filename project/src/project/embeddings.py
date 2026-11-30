"""Получение, проверка и дисковое кэширование эмбеддингов.

Импорт не вызывает API. Локальный JSON-кэш рассчитан на последовательные запуски.
"""

import hashlib
import json
import os
import tempfile
import time
from math import isfinite
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from project.usage import ledger
from project.budget import CURRENT_BUDGET

ROOT = Path(__file__).resolve().parents[2]
EMBED_MODEL = "openai/text-embedding-3-small"
PIPELINE_VERSION = "rules-text-v1"
EMBED_DIMENSIONS = None  # None — стандартная размерность выбранной модели.
CACHE_PATH = ROOT / "data" / "knowledge" / "embedding_cache.json"


def create_embedding_client() -> OpenAI:
    """Создаёт клиента при вызове, а не при импорте файла."""
    load_dotenv(ROOT / ".env")
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("Не найден ключ API OpenRouter")
    return OpenAI(
        api_key=key,
        base_url="https://openrouter.ai/api/v1",
        timeout=60.0,
        max_retries=0,
    )


def _validate_texts(texts: list[str]) -> None:
    if not isinstance(texts, list):
        raise ValueError("Ожидался список текстов")
    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("Входные тексты должны быть непустыми строками")


def validate_vectors(vectors: list[list[float]], expected_dimension=None) -> None:
    """Проверяет и API-ответ, и данные с диска. Пустой batch допустим."""
    if not isinstance(vectors, list):
        raise ValueError("Ожидался список векторов")
    dimension = expected_dimension
    for vector in vectors:
        if not isinstance(vector, list) or not vector:
            raise ValueError("Получен пустой или некорректный вектор")
        if dimension is None:
            dimension = len(vector)
        if len(vector) != dimension:
            raise ValueError("У векторов неодинаковая или неожиданная размерность")
        for number in vector:
            if isinstance(number, bool) or not isinstance(number, (int, float)):
                raise ValueError("Вектор содержит нечисловое значение")
            try:
                finite = isfinite(number)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError("Вектор содержит NaN, бесконечность или слишком большое число")
        if not any(number != 0 for number in vector):
            raise ValueError("Получен нулевой вектор: cosine не определён")


def embed_text(texts: list[str]) -> list[list[float]]:
    """Всегда обращается к API для непустого корректного списка текстов."""
    _validate_texts(texts)
    if not texts:
        return []
    parameters = {"model": EMBED_MODEL, "input": texts, "encoding_format": "float"}
    if EMBED_DIMENSIONS is not None:
        parameters["dimensions"] = EMBED_DIMENSIONS
    started = time.perf_counter()
    budget = CURRENT_BUDGET.get()
    reserved = budget.reserve(parameters) if budget else None
    try:
        with create_embedding_client() as client:
            response = client.embeddings.create(**parameters)
    except Exception:
        if budget:
            budget.settle(reserved)
        raise
    usage = getattr(response, "usage", None)
    if hasattr(usage, "model_dump"):
        usage = usage.model_dump()
    if budget:
        budget.settle(reserved, usage if isinstance(usage, dict) else {})
    ledger.add("embedding", EMBED_MODEL, usage if isinstance(usage, dict) else {},
               time.perf_counter() - started)
    items = sorted(response.data, key=lambda item: item.index)
    indices = [item.index for item in items]
    if (
        any(isinstance(index, bool) or not isinstance(index, int) for index in indices)
        or indices != list(range(len(texts)))
    ):
        raise ValueError("Получены неожиданные индексы результатов")
    vectors = [item.embedding for item in items]
    validate_vectors(vectors, EMBED_DIMENSIONS)
    return vectors


def make_cache_key(text: str) -> str:
    payload = {
        "text": text,
        "model": EMBED_MODEL,
        "pipeline_version": PIPELINE_VERSION,
        "dimensions": EMBED_DIMENSIONS,
    }
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _load_cache() -> dict:
    if not CACHE_PATH.exists():
        return {}
    with CACHE_PATH.open(encoding="utf-8") as file:
        cache = json.load(file)
    if not isinstance(cache, dict):
        raise ValueError("Некорректный кэш: ожидался словарь")
    for key, vector in cache.items():
        if not isinstance(key, str):
            raise ValueError("Некорректный ключ кэша")
        # В одном файле могут быть разные модели/размерности под разными ключами.
        # Каждый вектор проверяем отдельно; совместимость текущего batch — ниже.
        validate_vectors([vector])
    return cache


def _save_cache(cache: dict) -> None:
    """Не заменяет старый файл, пока новая запись не завершилась успешно."""
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=CACHE_PATH.parent,
            prefix="embeddings-", suffix=".tmp", delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(cache, file, ensure_ascii=False, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, CACHE_PATH)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def embed_cached(texts: list[str]) -> list[list[float]]:
    """Возвращает векторы в порядке texts; API вызывается только для cache miss."""
    _validate_texts(texts)
    if not texts:
        return []
    cache = _load_cache()
    keys = [make_cache_key(text) for text in texts]
    cached_vectors = [cache[key] for key in dict.fromkeys(keys) if key in cache]
    validate_vectors(cached_vectors, EMBED_DIMENSIONS)

    missing = {}
    for key, text in zip(keys, texts):
        if key not in cache:
            missing[key] = text
    if missing:
        new_vectors = embed_text(list(missing.values()))
        if len(new_vectors) != len(missing):
            raise ValueError("Количество новых векторов не совпало с количеством текстов")
        validate_vectors(new_vectors, EMBED_DIMENSIONS)
        for key, vector in zip(missing, new_vectors):
            cache[key] = vector

    vectors = [cache[key] for key in keys]
    validate_vectors(vectors, EMBED_DIMENSIONS)
    if missing:
        _save_cache(cache)
    # Повторяющиеся тексты не делят один изменяемый список в результате.
    return [vector.copy() for vector in vectors]


if __name__ == "__main__":
    vectors = embed_cached([
        "При опоздании компенсируется доставка.",
        "Товар можно вернуть в течение семи дней.",
    ])
    print("Векторов:", len(vectors))
    print("Размерности:", [len(vector) for vector in vectors])
    print("Первые пять чисел:", vectors[0][:5])
    print("Файл кэша:", CACHE_PATH)
