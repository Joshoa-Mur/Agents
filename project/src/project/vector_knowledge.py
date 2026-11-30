"""Индексация и семантический поиск правил Olist в Milvus.

Цепочка: load_chunks -> тексты -> embed_cached -> строки коллекции -> upsert.
Импорт и запуск без --index/--query не вызывают API и не подключаются к Milvus.
"""

import argparse
import hashlib
import json
import os
from math import isfinite

from pymilvus import DataType, MilvusClient

from project import embeddings
from project.knowledge import load_chunks

COLLECTION_NAME = "olist_rules_emb_v1"
INDEX_NAME = "vector_cosine"
CHUNK_FIELDS = ("chunk_id", "title", "text", "common_context", "section", "document", "version")
STRING_FIELDS = {
    "chunk_id": 512, "title": 1024, "text": 32768, "common_context": 32768,
    "section": 128, "document": 1024, "version": 128,
    "embedding_model": 256, "text_hash": 64,
}


def build_embedding_text(chunk: dict) -> str:
    """Одна строка для embedding-модели: общие условия + полное правило."""
    return chunk["common_context"] + "\n\n" + chunk["text"]


def create_milvus_client() -> MilvusClient:
    """Подключение к локальному Docker. Это не клиент OpenRouter."""
    return MilvusClient(uri=os.getenv("MILVUS_URI", "http://localhost:19530"), timeout=10.0)


def _collection_config(dimension: int) -> dict:
    """Описание пространства векторов: равной длины недостаточно для совместимости."""
    return {
        "embedding_model": embeddings.EMBED_MODEL,
        "pipeline_version": embeddings.PIPELINE_VERSION,
        "requested_dimensions": embeddings.EMBED_DIMENSIONS,
        "dimension": dimension,
    }


def _check_collection(client, collection_name: str, dimension=None) -> None:
    """Не разрешает писать в старую/чужую коллекцию с другим форматом."""
    info = client.describe_collection(collection_name=collection_name)
    fields = {field["name"]: field for field in info["fields"]}
    vector_field = fields.get("vector", {})
    actual_dimension = int(vector_field.get("params", {}).get("dim", 0))
    if actual_dimension <= 0 or (dimension is not None and actual_dimension != dimension):
        raise ValueError("Размерность коллекции не совпадает с векторами. Используйте новую коллекцию.")
    for name, max_length in STRING_FIELDS.items():
        field = fields.get(name, {})
        if field.get("type") != DataType.VARCHAR or int(field.get("params", {}).get("max_length", 0)) < max_length:
            raise ValueError(f"Несовместимое строковое поле коллекции: {name}")
    if (
        info.get("auto_id")
        or not fields["chunk_id"].get("is_primary")
        or vector_field.get("type") != DataType.FLOAT_VECTOR
    ):
        raise ValueError("Коллекция должна иметь строковый primary key chunk_id и FLOAT_VECTOR.")
    try:
        config = json.loads(info.get("description", ""))
    except (TypeError, ValueError):
        config = None
    if config != _collection_config(actual_dimension):
        raise ValueError("Коллекция использует другую модель или подготовку текста. Создайте новую.")
    index = client.describe_index(collection_name=collection_name, index_name=INDEX_NAME)
    if index.get("metric_type") != "COSINE":
        raise ValueError("Для этой коллекции требуется индекс с метрикой COSINE.")


def ensure_collection(client, dimension: int, collection_name: str = COLLECTION_NAME) -> None:
    """Создаёт нашу коллекцию при отсутствии; существующую проверяет, не удаляя."""
    if not collection_name.startswith("olist_rules_"):
        raise ValueError("Используйте отдельное имя коллекции с префиксом olist_rules_.")
    if client.has_collection(collection_name=collection_name):
        _check_collection(client, collection_name, dimension)
    else:
        # Схема — описание колонок. Динамические поля выключены, чтобы ловить опечатки.
        schema = MilvusClient.create_schema(
            auto_id=False, enable_dynamic_field=False,
            description=json.dumps(_collection_config(dimension), sort_keys=True),
        )
        for name, size in STRING_FIELDS.items():
            schema.add_field(name, DataType.VARCHAR, max_length=size, is_primary=(name == "chunk_id"))
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=dimension)
        indexes = MilvusClient.prepare_index_params()
        # FLAT сравнивает со всеми векторами: для девяти правил этого достаточно.
        indexes.add_index(field_name="vector", index_name=INDEX_NAME,
                          index_type="FLAT", metric_type="COSINE")
        client.create_collection(
            collection_name=collection_name, schema=schema, index_params=indexes,
            consistency_level="Strong",
        )
    client.load_collection(collection_name=collection_name)


def _validate_chunks(chunks: list[dict]) -> None:
    if not chunks:
        raise ValueError("Нет фрагментов для индексации.")
    seen = set()
    for chunk in chunks:
        for name in CHUNK_FIELDS:
            value = chunk.get(name)
            if not isinstance(value, str) or (name != "common_context" and not value.strip()):
                raise ValueError(f"Некорректное поле фрагмента: {name}")
            # Milvus ограничивает VARCHAR в байтах, не в символах.
            if len(value.encode("utf-8")) > STRING_FIELDS[name]:
                raise ValueError(f"Поле {name} слишком длинное. Разделите текст, не обрезайте его.")
        if chunk["chunk_id"] in seen:
            raise ValueError("Повторяется chunk_id.")
        seen.add(chunk["chunk_id"])


def index_knowledge(*, client=None, collection_name: str = COLLECTION_NAME) -> dict:
    """Индексирует корпус. API платный только для отсутствующих в кэше текстов.

    Возвращает отчёт по обработанным ID. Удалённые из источника старые записи
    автоматически не удаляются. Чужие коллекции и память клиентов не меняются.
    """
    if not collection_name.startswith("olist_rules_"):
        raise ValueError("Имя коллекции должно начинаться с olist_rules_.")
    chunks = load_chunks()
    _validate_chunks(chunks)
    texts = [build_embedding_text(chunk) for chunk in chunks]
    owns_client = client is None
    if owns_client:
        client = create_milvus_client()
    try:
        # Проверяем доступность и конфигурацию сервера до потенциально платного API.
        if client.has_collection(collection_name=collection_name):
            _check_collection(client, collection_name, embeddings.EMBED_DIMENSIONS)
        vectors = embeddings.embed_cached(texts)
        if len(vectors) != len(chunks):
            raise ValueError("Количество фрагментов и векторов не совпало.")
        embeddings.validate_vectors(vectors, embeddings.EMBED_DIMENSIONS)
        dimension = len(vectors[0])
        ensure_collection(client, dimension, collection_name)

        # zip связывает фрагмент N с вектором N. Текст и источник остаются рядом.
        rows = []
        for chunk, text, vector in zip(chunks, texts, vectors, strict=True):
            rows.append({
                **{name: chunk[name] for name in CHUNK_FIELDS},
                "vector": vector,
                "embedding_model": embeddings.EMBED_MODEL,
                "text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            })
        # upsert обновляет существующий primary key или добавляет новый.
        client.upsert(collection_name=collection_name, data=rows)

        # Проверяем записанные ID и хэши, а не считаем успешный вызов доказательством.
        stored = client.get(collection_name=collection_name, ids=[row["chunk_id"] for row in rows],
                            output_fields=["chunk_id", "text_hash", "embedding_model"],
                            consistency_level="Strong")
        expected = {row["chunk_id"]: (row["text_hash"], row["embedding_model"]) for row in rows}
        actual = {row["chunk_id"]: (row.get("text_hash"), row.get("embedding_model")) for row in stored}
        if actual != expected:
            raise RuntimeError("Не удалось подтвердить запись всех фрагментов в Milvus.")
        return {"collection": collection_name, "indexed_chunks": len(rows),
                "dimension": dimension, "sections": [chunk["section"] for chunk in chunks]}
    finally:
        if owns_client:
            client.close()


def semantic_search(query: str, section: str | None = None, *, version: str = "v0",
                    limit: int = 3, client=None, collection_name: str = COLLECTION_NAME) -> list[dict]:
    """Кандидаты по COSINE с источниками. Близость не доказывает наличие ответа.

    Проверяет индекс до вызова embedding API. Не создаёт коллекцию и не индексирует
    корпус при каждом вопросе. Изменённый источник требует явной переиндексации.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Нужен непустой вопрос.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("limit должен быть от 1 до 20.")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("Укажите версию правил.")
    if section is not None and (not isinstance(section, str) or not section.strip()):
        raise ValueError("Некорректный раздел.")
    if not collection_name.startswith("olist_rules_"):
        raise ValueError("Используйте коллекцию правил olist_rules_.")
    chunks = [chunk for chunk in load_chunks()
              if chunk["version"] == version and (section is None or chunk["section"] == section)]
    if not chunks:
        return []
    expected = {chunk["chunk_id"]: chunk for chunk in chunks}
    hashes = {key: hashlib.sha256(build_embedding_text(chunk).encode("utf-8")).hexdigest()
              for key, chunk in expected.items()}
    owned = client is None
    if owned:
        client = create_milvus_client()
    try:
        if not client.has_collection(collection_name=collection_name):
            raise RuntimeError("Индекс правил не создан. Выполните индексацию с --index.")
        _check_collection(client, collection_name, embeddings.EMBED_DIMENSIONS)
        info = client.describe_collection(collection_name=collection_name)
        dimension = int(next(field for field in info["fields"] if field["name"] == "vector")["params"]["dim"])
        stored = client.get(collection_name=collection_name, ids=list(expected),
                            output_fields=["chunk_id", "text_hash", "embedding_model"],
                            consistency_level="Strong")
        actual = {row["chunk_id"]: row.get("text_hash") for row in stored
                  if row.get("embedding_model") == embeddings.EMBED_MODEL}
        if actual != hashes:
            raise RuntimeError("Индекс устарел или неполон: переиндексируйте правила.")
        client.load_collection(collection_name=collection_name)
        vector = embeddings.embed_cached([query.strip()])[0]
        embeddings.validate_vectors([vector], dimension)
        expression = "version == {active_version} and document in {documents}"
        params = {"active_version": version, "documents": sorted({c["document"] for c in chunks})}
        if section is not None:
            expression += " and section == {requested_section}"
            params["requested_section"] = section
        raw = client.search(
            collection_name=collection_name, data=[vector], anns_field="vector",
            filter=expression, filter_params=params, limit=limit,
            output_fields=list(STRING_FIELDS),
            search_params={"metric_type": "COSINE", "params": {}},
            consistency_level="Strong",
        )
        matches = []
        for hit in raw[0] if raw else []:
            entity = hit["entity"]
            key = entity["chunk_id"]
            if key not in expected or entity.get("text_hash") != hashes[key]:
                raise RuntimeError("Поиск вернул устаревший или неподходящий фрагмент.")
            if any(entity.get(name) != expected[key][name] for name in CHUNK_FIELDS):
                raise RuntimeError("Содержимое индекса не совпало с источником.")
            score = float(hit["distance"])
            if not isfinite(score):
                raise ValueError("Некорректная близость вектора.")
            matches.append({**expected[key], "score": score})
        return matches
    finally:
        if owned:
            client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Подготовка и индексация правил Olist в Milvus.")
    parser.add_argument("--index", action="store_true", help="Записать в Milvus; новые эмбеддинги платные.")
    parser.add_argument("--collection", default=COLLECTION_NAME)
    parser.add_argument("--query", help="Семантический поиск; новые эмбеддинги вопроса платные.")
    parser.add_argument("--section")
    parser.add_argument("--version", default="v0")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    if args.index and args.query:
        parser.error("Выберите --index или --query, не одновременно.")
    if args.index:
        print(json.dumps(index_knowledge(collection_name=args.collection), ensure_ascii=False, indent=2))
    elif args.query:
        print(json.dumps(semantic_search(args.query, args.section, version=args.version,
                                         limit=args.limit, collection_name=args.collection),
                         ensure_ascii=False, indent=2))
    else:
        # Без --index только показываем подготовленные данные, без Docker/API.
        chunks = load_chunks()
        texts = [build_embedding_text(chunk) for chunk in chunks]
        print("Фрагментов:", len(chunks))
        print("Текстов для эмбеддингов:", len(texts))
        for chunk, text in zip(chunks, texts):
            print(f"{chunk['section']}: {len(text)} символов [{chunk['chunk_id']}]")
        print("Для индексации: --index. Для поиска: --query 'ваш вопрос'.")
