"""Детерминированные команды памяти: не вызывают LLM и не выбирают владельца."""
import re
from dataclasses import dataclass
from typing import Literal

from project import memory
from project.episodes import delete_episodes, get_episodes


@dataclass(frozen=True)
class MemoryCommand:
    action: Literal['view', 'forget_all', 'forget_keys', 'clarify']
    keys: tuple[str, ...] = ()


def parse_memory_command(text: str) -> MemoryCommand | None:
    normalized = re.sub(r'\s+', ' ', text.casefold().replace('ё', 'е')).strip()
    normalized = re.sub(r'^(здравствуйте|привет|добрый день)[!,.\s]+', '', normalized)
    normalized = re.sub(r'^пожалуйста[,\s]+', '', normalized)
    if re.search(r'что (?:ты|вы) обо мне (?:помнишь|помните|знаешь|знаете)', normalized) or re.match(
        r'^(покажи(?:те)? (?:мою )?память|what do you remember about me|show my memory)', normalized
    ):
        return MemoryCommand('view')
    if not re.match(r'^(забудь(?:те)?|удали(?:те)?|сотри(?:те)?|очисти(?:те)?|forget|delete|erase)\b', normalized):
        return None
    # Никаких команд из цитат или пересланных писем: распознаём только начало обращения.
    # При отрицании/сложной формулировке не угадываем область удаления.
    if re.search(r'\b(кроме|но не|except|but not)\b', normalized):
        return MemoryCommand('clarify')
    if re.search(r'\b(все|всю|everything|all)\b', normalized):
        # Не интерпретируем «удали все заказы» как распоряжение удалить память.
        if re.search(r'(заказ|order|аккаунт|account)', normalized) and not re.search(r'(памят|memory|предпочтен|preference)', normalized):
            return MemoryCommand('clarify')
        if re.search(r'(обо мне|памят|предпочтен|данные|все[.!?\s]*$|everything|my memory|all my)', normalized):
            return MemoryCommand('forget_all')
        return MemoryCommand('clarify')
    keys = []
    if re.search(r'(язык|языке|language)', normalized):
        keys.append('preferred_language')
    if re.search(r'(стил|кратк|подробн|brief|detailed|reply.style)', normalized):
        keys.append('reply_style')
    return MemoryCommand('forget_keys', tuple(keys)) if keys else MemoryCommand('clarify')


def handle_memory_command(customer_id: str, command: MemoryCommand) -> str:
    """Вызывается после определения клиента и load_memory; ничего не журналирует."""
    previous = memory.get_facts(customer_id)
    facts = previous or {}
    english = facts.get('preferred_language') == 'en'
    def tr(ru, en):
        return en if english else ru

    if command.action == 'clarify':
        return tr(
            'Уточните, что забыть: язык, стиль ответов или всю память о вас. Заказы в магазине не удаляются.',
            'Please specify what to forget: language, reply style, or all memory about you. Store orders will not be deleted.',
        )
    if command.action == 'view':
        lines = [tr('Вот что сохранено о вас:', 'Here is what is stored about you:')]
        languages = {'ru': tr('русский', 'Russian'), 'en': tr('английский', 'English')}
        styles = {'brief': tr('кратко', 'brief'), 'detailed': tr('подробно', 'detailed')}
        if isinstance(facts.get('preferred_language'), str) and facts['preferred_language'] in languages:
            lines.append(tr('Язык: ', 'Language: ') + languages[facts['preferred_language']])
        if isinstance(facts.get('reply_style'), str) and facts['reply_style'] in styles:
            lines.append(tr('Стиль: ', 'Reply style: ') + styles[facts['reply_style']])
        if len(lines) == 1:
            lines.append(tr('Предпочтения не сохранены.', 'No saved preferences.'))
        try:
            events = get_episodes(customer_id)
        except (OSError, ValueError):
            lines.append(tr('Историю обращений сейчас прочитать не удалось.', 'The request history could not be read.'))
        else:
            lines.append(tr(f'Обращений в журнале: {len(events)}.', f'Recorded requests: {len(events)}.'))
            for event in events[-5:]:
                # Возвращаем сведения только владельцу, а не модели другого диалога.
                when = str(event.get('request_date', ''))[:10]
                outcome = str(event.get('outcome', ''))[:300]
                lines.append(f'{when}: {outcome}')
        return '\n'.join(lines)

    # Консервативно удаляем весь журнал этого клиента даже при забывании одного
    # факта: старые произвольные тексты нельзя надёжно очистить по имени поля.
    # Сначала журнал, затем факты. При сбое никогда не сообщаем полный успех.
    try:
        removed_events = delete_episodes(customer_id)
    except (OSError, ValueError):
        return tr('Удаление не выполнено: не удалось очистить журнал. Попробуйте позже.',
                  'Deletion was not completed: the history could not be cleared. Please retry later.')
    changed = False
    if command.action == 'forget_all':
        changed = previous is not None
        memory.delete_all(customer_id)
    else:
        for key in command.keys:
            changed |= key in facts
            memory.delete_fact(customer_id, key)
    if changed:
        try:
            memory.save_memory()
        except OSError:
            if previous is None:
                memory.delete_all(customer_id)
            else:
                memory.MEMORY[customer_id] = previous
            return tr(
                'Удаление не завершено: факты не удалось сохранить. Журнал уже очищен. Попробуйте ещё раз.',
                'Deletion is incomplete: the facts could not be saved. The history was cleared. Please retry.',
            )
    if command.action == 'forget_all':
        return tr('Память о вас и журнал обращений очищены. Исходные заказы магазина не изменены.',
                  'Your saved memory and request history have been cleared. Store orders were not changed.')
    if not changed and not removed_events:
        return tr('Таких предпочтений и связанных записей в памяти нет.', 'No such preferences or related history were stored.')
    return tr(
        'Указанные предпочтения удалены. Для надёжного забывания очищен весь ваш журнал обращений; остальные предпочтения сохранены.',
        'The selected preferences were removed. Your entire request history was cleared to prevent recovery; other preferences were kept.',
    )
