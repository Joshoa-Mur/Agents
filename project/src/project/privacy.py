"""Убираем очевидные секреты из письма до передачи модели. Это не DLP-система."""
import re


def _card_match(match):
    value = match.group()
    digits = re.sub(r'\D', '', value)
    if not 13 <= len(digits) <= 19:
        return value
    total = 0
    for index, digit in enumerate(reversed(digits)):
        number = int(digit)
        if index % 2:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return '[номер карты удалён]' if total % 10 == 0 else value


def redact_sensitive(text: str) -> str:
    text = re.sub(r'\bsk-(?:or-v1-|proj-)?[A-Za-z0-9_-]{16,}', '[API-ключ удалён]', text)
    text = re.sub(r'(?i)\bBearer\s+\S+', 'Bearer [удалено]', text)
    text = re.sub(r'(?i)((?:пароль|password|cvv|cvc|api[_ -]?key)\s*[:=]\s*)\S+',
                  r'\1[удалено]', text)
    return re.sub(r'(?<![A-Za-z0-9])(?:\d[ -]?){12,18}\d(?![A-Za-z0-9])', _card_match, text)
