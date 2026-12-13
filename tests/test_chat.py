"""Tibia's chat: what a line says, and which lines are new. The lines are as the real game wrote them."""

import time

from PIL import Image, ImageDraw
import pytest

from src.chat import Conversation, Look, Message, Row, after, colour_kind, parse

ME = 'Orla Venn'
NOW = time.mktime((2026, 12, 13, 18, 31, 20, 0, 0, -1))


def look(*lines, me=ME):
    return Look(me, tuple(Row(line, (185, 1036 + 14 * n, 1170, 14)) for n, line in enumerate(lines)))


def conversation(kind='near'):
    return Conversation(colour=lambda row: kind, wall=lambda: NOW)


CAST = '18:30 Orla Venn [60]: adori gran mort'


@pytest.mark.parametrize('line, name, level, text', [
    ('18:09 Tarn Hollis [685]: hi, is this house yours', 'Tarn Hollis', 685, 'hi, is this house yours'),
    ("18:09 Al'dee of the North [12]: are you there?", "Al'dee of the North", 12, 'are you there?'),
    ('Tarn Hollis [685]: no time stamps', 'Tarn Hollis', 685, 'no time stamps'),
    ('18:09:12 Tarn Hollis [685]: 10:30 : ok', 'Tarn Hollis', 685, '10:30 : ok'),
    ('18:09 GM Tibor: Hello, please answer.', 'GM Tibor', None, 'Hello, please answer.'),
])
def test_somebody_says_something(line, name, level, text):
    found = parse(line, ME)
    assert (found.name, found.level, found.text, found.mine, found.spell) == (name, level, text, False, False)
    assert found.staff == name.startswith('GM ')


@pytest.mark.parametrize('line', [
    '18:15 Using one of 27 brown mushrooms...', '18:15 Loot of a rat: nothing.', '18:15 You see a door.', '',
    '11:56 Welcome to the help channel. In this channel you can ask questions about Tibia.'])
def test_the_game_itself_is_nobody(line):
    assert parse(line, ME) is None


def test_spells_and_your_own_lines_are_known_as_such():
    assert parse(CAST, ME).mine and parse(CAST, ME).spell
    assert parse('18:30 Tarn Hollis [685]: exura vita', ME).spell
    assert not parse('18:30 Orla Venn [60]: adroi gran mort', ME).spell


@pytest.mark.parametrize('before, now, new', [
    ('abcd', 'abcd', ''), ('abcd', 'cdef', 'ef'), ('abcd', 'abcde', 'e'), ('cd', 'abcde', 'e'), ('abcdef', 'ef', ''),
    ('aa', 'aaa', 'a'), ('aa', 'aa', ''), ('xaa', 'aa', ''), ('xab', 'abab', 'ab'), ('abcd', 'wxyz', None), ('a', 'ba', '')])
def test_which_lines_are_new(before, now, new):
    found = after(list(before), list(now))
    assert found == (None if new is None else list(new))


def test_only_what_comes_after_the_first_look_is_new():
    c = conversation('private')
    old, hello = '18:29 Tarn Hollis [685]: old', '18:31 Tarn Hollis [685]: are you there?'
    assert c.new(look(old, CAST)) == []
    assert c.new(look(old, CAST)) == []
    assert c.new(look(CAST, hello)) == [Message('Tarn Hollis', 'are you there?', 685, False, 'private', 18 * 60 + 31)]
    assert c.new(look(CAST, hello)) == []


def test_a_first_message_in_an_empty_chat():
    c = conversation()
    assert c.new(look()) == []
    assert [m.text for m in c.new(look('18:31 Tarn Hollis [685]: hi'))] == ['hi']


def test_people_in_another_tab_do_not_write_to_you():
    c = conversation()
    local, help_ = look('18:20 Tarn Hollis [685]: hello', CAST), look('18:31 Wick Amber [284]: Hi', '18:31 Pell Marrow [416]: anyone?')
    c.new(local)
    assert c.new(help_) == [] and c.other_tab
    back = look('18:20 Tarn Hollis [685]: hello', CAST, '18:31 Tarn Hollis [685]: are you there?')
    assert [m.text for m in c.new(back)] == ['are you there?'] and not c.other_tab


def test_started_on_another_tab_a_cast_tells_which_one_is_local_chat():
    c = conversation()
    c.new(look('18:20 Wick Amber [284]: Hi'))
    assert c.new(look('18:05 Tarn Hollis [685]: long ago')) == [] and c.other_tab
    found = c.new(look('18:05 Tarn Hollis [685]: long ago', '18:30 Tarn Hollis [685]: now', CAST))
    assert [m.text for m in found] == ['now', 'adori gran mort'] and not c.other_tab


def test_another_character_starts_over():
    c = conversation()
    c.new(look(CAST))
    assert c.new(look('18:31 Tarn Hollis [685]: hi', me='Somebody Else')) == []


@pytest.mark.parametrize('colour, kind', [((240, 240, 0), 'near'), ((96, 248, 248), 'private'), ((160, 160, 255), 'sent'),
                                          ((248, 96, 96), None), ((90, 90, 90), None)])
def test_the_colour_says_who_it_was_for(colour, kind):
    image = Image.new('RGB', (300, 28), (70, 70, 72))
    ImageDraw.Draw(image).text((4, 4), 'Tarn Hollis [685]: hi there', fill=colour)
    assert colour_kind(image) == kind


def test_without_its_colour_it_is_still_a_message():
    def broken(row):
        raise RuntimeError('Tibia window not found')
    c = Conversation(colour=broken, wall=lambda: NOW)
    c.new(look(CAST))
    assert c.new(look(CAST, '18:31 Tarn Hollis [685]: hi'))[0].kind is None
