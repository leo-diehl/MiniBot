"""Where things are on the game's screen: areas, reference pictures, taught digits and containers.

The Screen page works on one picture of the Tibia window. Everything it says
about an area ("Reads 985") comes from that same picture, so it can be compared
with what is shown. Nothing here sends input, except the two tests.

take() only captures and looks, so it may run on any thread; everything else
belongs to the thread of the App.
"""

import base64
from dataclasses import dataclass
import io
import os
import time

from src import auto_boots, auto_rings, boots_swap, containers, screen_reader, window_capture
from src.managers import config_manager as config
from src.restock import ROLES, Done, Restock, load_roles, role_of, save_role

REGION_KEYS = {'mana': 'mana_region', 'soul': 'soul_region', 'capacity': 'capacity_region', 'ring': 'ring_region',
               'boots': 'boots_region', 'bed': 'bed_region'}
NAMES = {'mana': 'mana', 'soul': 'soul', 'capacity': 'free capacity', 'ring': 'ring slot', 'boots': 'boots slot', 'bed': 'bed'}
NUMBERS = ('mana', 'soul', 'capacity')
FOOD, SLOT = 'food_', 'slot_'        # area ids: food_<id of a food>, slot_<id of an own block>
TEST_COUNTDOWN = 5
TEST_SECONDS = 30


def region_key(area_id):
    """Where the settings keep this area; None for one that belongs to a food."""
    return f'{area_id}_region' if area_id.startswith(SLOT) else REGION_KEYS.get(area_id)


class SetupError(Exception):
    """Something the user has to do first; its text is for them."""


@dataclass(eq=False)
class Picture:
    image: object               # PIL, at the screen's own scale
    scale: int
    width: int                  # window points
    height: int
    containers: list            # [(Container, PIL picture of its header)]
    at: int                     # ms since 1970

    @property
    def signature(self):
        return {'width': self.width, 'height': self.height, 'scale': self.scale}

    def cut(self, region):
        left, top, width, height = (round(v * self.scale) for v in region)
        return self.image.crop((left, top, left + width, top + height))

    def png(self):
        file = io.BytesIO()
        self.image.save(file, 'PNG', compress_level=1)
        return file.getvalue()


def capture():
    """(image, pixels in a point, window) of Tibia as it is now. Another window in front does not matter."""
    window = window_capture.find_game_window()
    if window is None:
        raise SetupError('Tibia is not open, or its window is minimized.')
    image = window_capture.capture_window_area((window.left, window.top, window.width, window.height), window.window_id)
    if image is None:
        raise SetupError('macOS did not give a picture of Tibia. Is MiniBot allowed to record the screen?')
    return image, round(image.width / window.width), window


def capture_with_menus():
    """Like capture(), with what else Tibia shows over its window: a menu can be a window of its own."""
    image, scale, window = capture()
    for over in window_capture.windows_over(window):
        menu = window_capture.capture_window_area((over.left, over.top, over.width, over.height), over.window_id)
        if menu is not None:
            image.paste(menu, (round((over.left - window.left) * scale), round((over.top - window.top) * scale)))
    return image, scale, window


def take():
    """What the areas are set on: the Tibia window as it is now, and the bags that are open."""
    from PIL import Image
    image, scale, window = capture()
    pixels = boots_swap.in_points(image, scale)
    found = [(c, Image.fromarray(pixels[c.top:c.top + 18, max(0, c.left - 147):c.left]))
             for c in containers.find_containers(pixels)]
    return Picture(image, scale, round(window.width), round(window.height), found, round(time.time() * 1000))


def rect(region):
    if not region:
        return None
    x, y, w, h = (region[k] for k in ('left', 'top', 'width', 'height')) if isinstance(region, dict) else region
    return {'x': x, 'y': y, 'w': w, 'h': h}


def _font(area_id):
    return area_id if area_id in NUMBERS else 'food'


def _moved(area_id, region, before, now):
    """The likely place in a window of another size: the game's panels stick to its edges."""
    right, down = now['width'] - before['width'], now['height'] - before['height']
    x, y, w, h = region
    if area_id == 'bed':
        x, y = x + round(right / 2), y + round(down / 2)
    elif area_id.startswith(FOOD):
        y += down
    elif x > before['width'] / 2:
        x += right
    inside = 0 <= x and 0 <= y and x + w <= now['width'] and y + h <= now['height']
    return (x, y, w, h) if inside else None


class ScreenSetup:
    def __init__(self, app):
        self.app = app
        self.picture = None
        self.test = None                # the test that counts down, runs or was done last
        self._test_job = None
        self._test_number = 0
        self._shown = None
        self._roles = load_roles()

    def changed(self):
        """Something it shows is different: work it out again at the next look."""
        self._shown = None

    # --- areas

    def _food(self, area_id):
        return next((food for food in self.app.runtime_settings['foods'] if FOOD + food['id'] == area_id), None)

    def region(self, area_id):
        """(region, window signature) of an area, or (None, None)."""
        values = self.app.runtime_settings
        if region_key(area_id):
            saved = values.get(region_key(area_id))
            return (tuple(saved[k] for k in ('left', 'top', 'width', 'height')), saved.get('window')) if saved else (None, None)
        food = self._food(area_id)
        return (tuple(food['region']), food.get('window')) if food and food.get('region') else (None, None)

    def ids(self):
        values = self.app.runtime_settings
        return [*REGION_KEYS, *(FOOD + food['id'] for food in values['foods']), *self.slots()]

    def slots(self):
        return [SLOT + own_id for own_id in self._slots()]

    def _slots(self):
        """{id: name} of the equipment slots the user added."""
        return {item['id']: item['name'] for item in self.app.runtime_settings['routine']['own'] if item['kind'] == 'slot'}

    def name(self, area_id):
        food = self._food(area_id)
        if food:
            return f"{food.get('name') or food['key']} count"
        return f'{self._slots().get(area_id[len(SLOT):], "")} slot'.strip() if area_id.startswith(SLOT) else NAMES.get(area_id, 'food count')

    def elsewhere(self, area_id):
        """{name of a window size: (region, window)} of this area where it is set for another size, the last used first."""
        found, values = {}, self.app.runtime_settings
        for name, setup in reversed((values.get(config.SETUPS_KEY) or {}).items()):
            if name == values.get(config.ACTIVE_SETUP_KEY):
                continue
            if region_key(area_id):
                saved = setup['areas'].get(region_key(area_id))
                region = saved and tuple(saved[k] for k in ('left', 'top', 'width', 'height'))
            else:
                food = self._food(area_id)
                saved = setup['foods'].get(food['key']) if food else None
                region = saved and saved.get('region') and tuple(saved['region'])
            if region and saved.get('window'):
                found[name] = region, saved['window']
        return found

    def _guess(self, area_id, size):
        """Where an area probably is, from the same area in a window of another size."""
        region, window = self.region(area_id)
        if region and window:
            return _moved(area_id, region, window, size)
        region, window = next(iter(self.elsewhere(area_id).values()), (None, None))
        return region and _moved(area_id, region, window, size)

    def set_area(self, area_id, area):
        if area_id not in self.ids():
            raise SetupError('This area does not exist any more.')
        region = None
        if area is not None:
            if self.picture is None:
                raise SetupError('Take a picture of Tibia first.')
            region = tuple(round(area[k]) for k in ('x', 'y', 'w', 'h'))
            x, y, w, h = region
            if x < 0 or y < 0 or w < 1 or h < 1 or x + w > self.picture.width or y + h > self.picture.height:
                raise SetupError('The frame must be inside the game window.')
        window = self.picture.signature if region else None
        if region_key(area_id):
            saved = region and {**dict(zip(('left', 'top', 'width', 'height'), region)), 'window': window}
            self.app.save({region_key(area_id): saved})
        else:
            foods = [{**food, 'region': list(region) if region else None, 'window': window} if FOOD + food['id'] == area_id
                     else food for food in self.app.runtime_settings['foods']]
            self.app.save({'foods': foods})

    # --- what is seen there

    def _number(self, font, region):
        scale = self.picture.scale
        if not screen_reader.can_read(font, scale):
            return {'ok': False, 'text': 'The digits are not taught yet'}
        value, _, count = screen_reader.read_image(self.picture.cut(region), font, scale)
        if value is not None:
            return {'ok': True, 'text': f'Reads {value}', 'value': value}
        if count == 0:
            return {'ok': font == 'food', 'text': 'No number here' + (', so this food counts as used up' if font == 'food' else '')}
        return {'ok': False, 'text': "Can't read it: is the whole number in the frame, and nothing else?"}

    def reference(self, area_id, region=None):
        """The picture kept of an equipment slot; with a region, only if it was made there."""
        if area_id.startswith(SLOT):
            return auto_rings.load_own_slot(area_id[len(SLOT):], region)
        return (auto_rings.load_empty_slot if area_id == 'ring' else auto_boots.load_worn_boots)(region)

    def _look(self, area_id, region):
        if area_id == 'bed':
            return {'ok': True, 'text': 'Place chosen'}
        if area_id not in ('ring', 'boots') and not area_id.startswith(SLOT):
            return self._number(_font(area_id), region)
        kept = self.reference(area_id, region)
        if kept is None:
            return {'ok': False, 'text': f"Keep a picture of {'worn-out boots' if area_id == 'boots' else 'the empty slot'} here"}
        image = self.picture.cut(region)
        if area_id != 'boots':
            empty = auto_rings.empty_slot_score(image, kept) >= auto_rings.EMPTY_THRESHOLD
            return {'ok': True, 'text': 'The slot is empty' if empty else 'Different: something is in the slot'}
        worn = auto_boots.worn_score(image, kept) >= auto_boots.WORN_THRESHOLD
        return {'ok': True, 'text': 'These are worn out' if worn else 'Different: not the worn boots'}

    def state(self):
        if self._shown is None:
            self._shown = self._state()
        return {**self._shown, 'test': self.test}

    def _state(self):
        picture, areas, seen = self.picture, {}, {}
        for area_id in self.ids():
            region, window = self.region(area_id)
            guess = False
            if picture and (region is None or (window and window != picture.signature)):
                region = self._guess(area_id, picture.signature)
                guess = region is not None
            areas[area_id] = rect(region) and {**rect(region), **({'guess': True} if guess else {})}
            if picture and region:
                seen[area_id] = self._look(area_id, region)
        kept = {}
        for area_id, path in (('ring', auto_rings.TEMPLATE_PATH), ('boots', auto_boots.TEMPLATE_PATH),
                              *((SLOT + own_id, auto_rings.own_slot_path(own_id)) for own_id in self._slots())):
            if os.path.exists(path):
                kept[area_id] = round(os.path.getmtime(path) * 1000)
        scale = picture.scale if picture else 1
        return {
            'size': {'w': picture.width, 'h': picture.height} if picture else None,
            'picture': picture and picture.at, 'scale': scale, 'areas': areas, 'seen': seen, 'kept': kept,
            'missingDigits': {font: self._missing(font, scale) for font in (*NUMBERS, 'food')},
            'bags': [self._bag(number, *found) for number, found in enumerate(picture.containers)] if picture else [],
            'missingRoles': [role for role in ROLES if not self._roles[role]],
        }

    @staticmethod
    def _missing(font, scale):
        """The digits that still have to be taught; none when they were learned from samples."""
        if screen_reader.has_model(font, scale):
            return []
        taught = screen_reader.load_templates(font)
        return [digit for digit in '0123456789' if digit not in taught]

    def _bag(self, number, container, header):
        file = io.BytesIO()
        header.save(file, 'PNG')
        return {'id': str(number), 'title': f'Container {number + 1}', 'slots': len(container.slots),
                'role': role_of(container.title, self._roles) or 'none',
                'picture': 'data:image/png;base64,' + base64.b64encode(file.getvalue()).decode()}

    # --- teaching it

    def _chosen(self, area_id):
        region, window = self.region(area_id)
        if self.picture is None or region is None or window != self.picture.signature:
            raise SetupError('Draw the frame first.')
        return region

    def keep(self, area_id):
        """Keep what is in the slot now as the picture to compare with."""
        region = self._chosen(area_id)
        if area_id.startswith(SLOT):
            auto_rings.save_empty_slot(self.picture.cut(region), region, auto_rings.own_slot_path(area_id[len(SLOT):]))
        else:
            {'ring': auto_rings.save_empty_slot, 'boots': auto_boots.save_worn_boots}[area_id](self.picture.cut(region), region)
        self.app.references_changed()

    def teach(self, area_id, text):
        region, font = self._chosen(area_id), _font(area_id)
        if not text.isascii() or not text.isdigit():
            raise SetupError('Enter the number you see.')
        image = screen_reader.to_single_scale(self.picture.cut(region), self.picture.scale)
        mask = screen_reader.binarize(image, screen_reader.THRESHOLDS[font])
        boxes = screen_reader.split_number_digits(mask, font)
        if len(boxes) != len(text):
            raise SetupError(f"There {'is 1 digit' if len(boxes) == 1 else f'are {len(boxes)} digits'} to see in this frame, "
                             f'but you entered {len(text)}. Is the whole number in it?')
        for digit, box in zip(text, boxes):
            screen_reader.save_template(font, digit, screen_reader.crop_box(mask, box))
        self.app.refresh()

    def set_role(self, bag, role):
        found = self.picture.containers if self.picture else []
        if not bag.isdigit() or int(bag) >= len(found) or role not in (*ROLES, 'none'):
            raise SetupError('This container is not in the picture any more.')
        self._roles = save_role(found[int(bag)][0].title, None if role == 'none' else role)
        self.app.refresh()

    # --- tests that use the mouse in the game

    def start_test(self, what):
        if self.app.bot_running or self.app.starting:
            raise SetupError('Stop the session first. This test uses your mouse.')
        if self.test and not self.test['done']:
            raise SetupError('A test is already on.')
        if what == 'bed' and self.region('bed')[0] is None:
            raise SetupError('Choose the place of the bed first.')
        if what not in ('bed', 'restock'):
            raise SetupError('Unknown test.')
        self._test_number += 1
        self._count_down(what, TEST_COUNTDOWN)

    def _count_down(self, what, count):
        self.test = {'what': what, 'count': count, 'done': False, 'ok': None, 'text': '', 'at': None}
        if count:
            self._test_job = self.app.after(1000, lambda: self._count_down(what, count - 1))
            return
        self._test_job = None
        number = self._test_number
        region = self.region('bed' if what == 'bed' else 'capacity')[0]

        def work():
            try:
                ok, text = (self._try_bed if what == 'bed' else self._try_restock)(region, lambda: number == self._test_number)
            except Exception as exc:
                ok, text = False, str(exc)
            self.app.post(self._test_done, number, what, ok, text)
        self.app.in_background(work)

    def _test_done(self, number, what, ok, text):
        if number == self._test_number:
            self.test = {'what': what, 'count': 0, 'done': True, 'ok': ok, 'text': text, 'at': round(time.time() * 1000)}
            self.app.log(f'Test: {text}')

    def cancel_test(self):
        self._test_number += 1
        if self._test_job is not None:
            self.app.after_cancel(self._test_job)
            self._test_job = None
        if self.test and not self.test['done']:
            self.test = None

    def _try_bed(self, region, wanted):
        if not self.app.game_in_front():
            return False, 'Tibia was not in front, so nothing was clicked.'
        message, image = self.app.feature_manager.test_bed((region[0] + region[2] / 2, region[1] + region[3] / 2))
        return image is not None, message

    def _try_restock(self, region, wanted):
        """Do the first move of a restock for real, and check it."""
        if not self.app.game_in_front():
            return False, 'Tibia was not in front, so nothing was moved.'
        restock, deadline = Restock(), time.monotonic() + TEST_SECONDS

        def drag(start, end):
            if not restock.moves:           # one move only: the step that confirms it also picks the next
                self.app.feature_manager.drag_item(start, end)

        while not restock.moves and restock.result is None and time.monotonic() < deadline and wanted():
            restock.step(region, drag, time.monotonic())
            time.sleep(0.2)
        if restock.moves:
            return True, f'Moved {restock.moves[0]}, and it arrived.'
        return isinstance(restock.result, Done), f'Nothing moved: {restock.status}'
