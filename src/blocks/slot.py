"""Keep an equipment slot filled, or empty: it looks at the slot and presses a hotkey.

Ring (src/blocks/ring.py) is the one that also watches the runes. OwnSlot is one
that the user made, an amulet for example: a name, a hotkey and an area.
"""

import threading

from src.auto_rings import RingBot, load_own_slot
from src.blocks.base import Keep, region_tuple
from src.game_mouse import slot_and_backpack


class Slot(Keep):
    title = 'Rings'              # how its lines in the log begin
    what = 'the ring'

    def __init__(self, bot, slot):
        super().__init__(bot)
        self.slot = slot                 # RingBot: looks at the slot and presses the hotkeys
        self.slot.reset()
        self.retry = threading.Event()   # whatever kept it from going on may be over
        self.stalled = False             # it should be off now

    # --- what it is about

    def hotkey(self, values):
        raise NotImplementedError

    def off_hotkey(self, values):
        raise NotImplementedError

    def region(self, values):
        raise NotImplementedError

    def should_be_off(self, values, now):
        raise NotImplementedError

    def off_changed(self, values, now):
        """It has to come off now, or may go on again: tell it."""

    def mouse_way_off(self, values):
        """(slot, backpack) to drag it off without a hotkey, or None when it stays on."""
        return None

    # --- the same for all

    def sync(self, values, now):
        if not self.bot.enabled(self.name, values) or self.retry.is_set():
            self.slot.reset()
            self.retry.clear()

    def forget_pictures(self):
        self.retry.set()

    def keys(self, values):
        return [self.hotkey(values)]

    def coming(self, values, now):
        """The slot was seen empty and is being filled: runes wait for it."""
        return self.bot.enabled(self.name, values) and not self.stalled and self.slot.coming(now)

    def act(self, values, now):
        if not self.bot.enabled(self.name, values):
            return False
        stalled = self.should_be_off(values, now)
        if stalled != self.stalled:
            self.stalled = stalled
            self.slot.empty_frames = self.slot.nonempty_frames = 0
            self.slot.removals.reset()
            self.off_changed(values, now)
            return True
        return self._take_off(values, now) if self.stalled else self._put_on(values, now)

    def _may_go_on(self):
        """Asked again between looking at the slot and pressing the key."""
        bot = self.bot
        return not bot.stop.is_set() and bot.switch(self.name, bot.get_settings()) and bot.game_wait_reason() is None

    def _take_off(self, values, now):
        bot, key = self.bot, self.off_hotkey(values)
        drag_off = None
        if not key:
            way = self.mouse_way_off(values)
            if way is None or bot.draft_wait_reason(None, values) is not None:
                return False
            drag_off = lambda: bot.features.drag_item(*way)
        try:
            if self.slot.remove_cycle(key, self.region(values), self._may_go_on, now=now, drag_off=drag_off):
                bot.sent(self.name)
                bot.log(f"{self.title}: {f'pressed {key}' if key else 'dragged'} to take {self.what} off "
                        f"(attempt {self.slot.removals})")
                return True
            bot.errors.pop(self.name, None)
        except Exception as exc:
            bot.report_error(self.name, exc, now)
        return False

    def _put_on(self, values, now):
        bot, was_paused, key = self.bot, self.slot.paused, self.hotkey(values)
        try:
            sent = self.slot.run_cycle(key, self.region(values), self._may_go_on, now=now)
            bot.errors.pop(self.name, None)
            if self.slot.paused and not was_paused:
                bot.log(self.slot.status)
                if self.slot.equips.rounds == 1:        # once: the next pauses only say the same again
                    bot.incident(f'{self.title} paused: {self.slot.status}', 'rings_paused')
            elif was_paused and not self.slot.paused:
                bot.log(f'{self.title}: trying again after the pause')
            if sent:
                bot.sent(self.name)
                bot.log(f'{self.title}: equip attempt {self.slot.equips}, pressed {key}')
                return True
        except Exception as exc:
            bot.report_error(self.name, exc, now)
        return False

    def waiting_matters(self, values):
        return super().waiting_matters(values) and not self.slot.paused


class OwnSlot(Slot):
    """One that the user made; `item` is its entry in routine['own']."""

    def __init__(self, bot, item):
        name = item['name']
        super().__init__(bot, RingBot(controls=bot.features.controls, name=name, load=lambda region: load_own_slot(item['id'], region)))
        self.name, self.item = f"own:{item['id']}", item

    @property
    def title(self):
        return self.item['name']

    what = 'it'

    def hotkey(self, values):
        return self.item['hotkey']

    def off_hotkey(self, values):
        return self.item.get('offHotkey') or ''

    def region(self, values):
        return region_tuple(values.get(f"slot_{self.item['id']}_region"))

    def should_be_off(self, values, now):
        return self.bot.phase.keeps(self.item['id']) == 'off'

    def off_changed(self, values, now):
        self.bot.log(f"{self.bot.phase.label}: {self.title} {'comes off' if self.stalled else 'goes on again'}")

    def mouse_way_off(self, values):
        return way_to_backpack(self.region(values), values)

    def status(self, values, now):
        if self.bot.phase.keeps(self.item['id']) is None:
            return {self.name: f'Left alone in this phase ({self.bot.phase.label})'}
        return {self.name: self.slot.status, f'{self.name}_paused': self.slot.paused}


def way_to_backpack(region, values):
    """From the middle of this slot to the backpack slot, which is found from the ring or boots slot; or None."""
    for known in ('ring', 'boots'):
        other = region_tuple(values.get(f'{known}_region'))
        if region and other:
            left, top, width, height = region
            return (left + width / 2, top + height / 2), slot_and_backpack(known, other)[1]
    return None
