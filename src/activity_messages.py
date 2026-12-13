"""Editable chat suggestions, with known spells excluded from automatic text."""

from functools import lru_cache
from pathlib import Path
import re

DEFAULT_MESSAGES = (
    'exrua', 'exur', 'exura garn', 'exrua gran', 'exura vits', 'exura vta',
    'utamo vtia', 'utam vita', 'utani hru', 'utnai hur', 'utani garn hur',
    'utani gran hru', 'utevo lxu', 'utveo lux', 'adori vsi', 'adroi vis',
    'adori gran mrot', 'adroi gran mort', 'exevo falm hur', 'exevo flam hru',
)


@lru_cache(maxsize=1)
def spell_words():
    path = Path(__file__).parent / 'data' / 'tibia_spell_words.txt'
    return tuple(line.strip() for line in path.read_text().splitlines() if line.strip() and not line.startswith('#'))


def is_spell(text):
    # Punctuation must not turn a valid spell into an accepted suggestion.
    variants = {' '.join(re.sub(r'[^a-z ]', replacement, text.lower()).split())
                for replacement in ('', ' ')}
    for formula in spell_words():
        base = formula.split('"', 1)[0].strip()
        if any(words == base or ('"' in formula and words.startswith(base + ' ')) for words in variants):
            return True
    return False


def usable_messages(text):
    """(messages to write, [{'line', 'why'}] of those that are left out) of a text with one message per line."""
    messages, refused = [], []
    for number, line in enumerate(text.split('\n'), 1):
        try:
            messages += [message for message in validate_messages([line]) if message not in messages]
        except ValueError as exc:
            refused.append({'line': number, 'why': str(exc).split(': ', 1)[-1]})
    return messages[:100], refused


def validate_messages(value):
    lines = value.splitlines() if isinstance(value, str) else value
    if not isinstance(lines, (list, tuple)):
        raise ValueError('Enter one message per line')
    messages = []
    for number, line in enumerate(lines, 1):
        if not isinstance(line, str):
            raise ValueError(f'Line {number}: enter text')
        text = ' '.join(line.split()).strip()
        if not text:
            continue
        if len(text) > 80 or not re.fullmatch(r"[a-zA-Z .,!?']+", text):
            raise ValueError(f'Line {number}: use up to 80 English letters, spaces, or simple punctuation')
        try:
            real_spell = is_spell(text)
        except OSError as exc:
            raise ValueError('Spell reference unavailable; occasional text cannot be enabled') from exc
        if real_spell:
            raise ValueError(f'Line {number}: this matches a real spell; use a typo')
        if text not in messages:
            messages.append(text)
    if len(messages) > 100:
        raise ValueError('Use no more than 100 messages')
    return messages
