"""Подготовка правил и базовый поиск по словам. Нет LLM, эмбеддингов и Milvus."""

import argparse
import json
import re
from pathlib import Path

KNOWLEDGE_PATH = Path(__file__).resolve().parents[2] / "rules" / "refund.md"

# Эти слова сами по себе не помогают выбрать правило. Это не словарь синонимов.
STOP_WORDS = set(
    "а без в во вы да для до если же за и из или к как какой какая какие когда "
    "ли мне мой мы на не но о об от по при про с со то у что это я "
    "a an and are at can do for how i in is it of on or the to what when with".split()
)
SERVICE_SECTIONS = {
    "Кто что делает": "routing",
    "Известные ограничения v0": "limitations",
    "Примеры для тестов и бенчмарка": "examples",
}


def read_rules() -> str:
    """Читает документ; отсутствие/недоступность файла не маскируется пустым ответом."""
    text = KNOWLEDGE_PATH.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Документ правил пуст.")
    return text


def split_rules(text: str, *, document: str = "rules/refund.md", version: str | None = None) -> list[dict]:
    """Сохраняет все разделы ## и общие условия перед ними, добавляет метаданные."""
    if not text.strip():
        return []
    sections = []
    common_lines = []
    current_title = None
    current_lines = []
    fence = None

    for line in text.splitlines():
        # Заголовок в блоке кода не начинает новый раздел Markdown.
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        was_fenced = fence is not None
        if marker:
            if fence is None:
                fence = marker.group(1)
            elif marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence):
                fence = None
        heading = None if was_fenced or marker else re.match(
            r"^ {0,3}##[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", line
        )
        if heading:
            if current_title is not None:
                sections.append({"title": current_title, "text": "\n".join(current_lines).strip()})
            current_title = heading.group(1).strip()
            current_lines = [line]
        elif current_title is None:
            common_lines.append(line)
        else:
            current_lines.append(line)

    if current_title is not None:
        sections.append({"title": current_title, "text": "\n".join(current_lines).strip()})
    else:
        # Непустой документ без ## тоже не должен исчезнуть.
        sections = [{"title": "Документ", "text": text.strip()}]
        common_lines = []

    common_context = "\n".join(common_lines).strip()
    if version is None:
        header = next((line for line in text.splitlines() if line.startswith("# ")), "")
        match = re.search(r"\((v[\w.-]+)\)", header)
        version = match.group(1) if match else "unversioned"
    document_id = re.sub(r"[^\w-]+", "-", str(Path(document).with_suffix(""))).strip("-")
    seen_ids = set()
    for section in sections:
        title = section["title"]
        rule = re.match(r"^(R\d+)\.", title)
        section_id = rule.group(1) if rule else SERVICE_SECTIONS.get(title)
        if section_id is None:
            section_id = re.sub(r"[^\w]+", "-", title.casefold()).strip("-") or "document"
        chunk_id = f"{document_id}-{version}-{section_id}"
        if chunk_id in seen_ids:
            raise ValueError(f"Повторяется идентификатор раздела: {section_id}")
        seen_ids.add(chunk_id)
        section.update({
            "section": section_id, "document": document, "version": version,
            "chunk_id": chunk_id, "common_context": common_context,
        })
    return sections


def load_chunks() -> list[dict]:
    """Подготовка источника; при векторном поиске вызывается на этапе индексации."""
    return split_rules(read_rules())


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+(?:_[^\W_]+)*", text.casefold().replace("ё", "е"))
    return set(words) - STOP_WORDS


def search_chunks(chunks: list[dict], query: str, *, section: str | None = None,
                  version: str | None = None, limit: int = 3) -> list[dict]:
    """Простой рейтинг пересечений слов. score — не вероятность правильного ответа."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Запрос должен быть непустой строкой.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("limit должен быть целым числом от 1 до 20.")
    query_words = _tokens(query)
    if not query_words:
        return []
    ranked = []
    for chunk in chunks:
        # Фильтры применяются ДО ранжирования, а не после отбора top-k.
        if section is not None and chunk["section"] != section:
            continue
        if version is not None and chunk["version"] != version:
            continue
        title_hits = query_words & _tokens(chunk["title"])
        text_hits = query_words & _tokens(chunk["text"])
        common_hits = query_words & _tokens(chunk.get("common_context", ""))
        score = 3 * len(title_hits) + len(text_hits) + len(common_hits)
        if score:
            ranked.append({**chunk, "score": score,
                           "matched_words": sorted(title_hits | text_hits | common_hits)})
    # При равном счёте предпочитаем само правило таблицам маршрутизации/примеров.
    ranked.sort(key=lambda item: (-item["score"],
                                  not bool(re.fullmatch(r"R\d+", item["section"])),
                                  item["chunk_id"]))
    return ranked[:limit]


def search_knowledge(query: str, section: str | None = None, *,
                     version: str | None = None, limit: int = 3) -> list[dict]:
    """Лексический baseline. Позже здесь можно подключить отдельный векторный backend."""
    return search_chunks(load_chunks(), query, section=section, version=version, limit=limit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Правила Olist: фрагменты и поиск по словам без API.")
    parser.add_argument("--query")
    parser.add_argument("--section")
    parser.add_argument("--version")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    if args.query is None:
        for chunk in load_chunks():
            print(f"{chunk['section']}: {chunk['title']} [{chunk['chunk_id']}]")
    else:
        print(json.dumps(search_knowledge(args.query, args.section, version=args.version,
                                          limit=args.limit), ensure_ascii=False, indent=2))
