'''
MiniBot features

'''

import random
import subprocess
import time
import pyautogui
from src.auto_logout import PATIENT, Logout
from src.incidents import bring_game_to_front

class FeatureManager:
    '''Mangages all features'''
    def __init__(self, controls=pyautogui):
        self.controls = controls
        self.logout_bot = Logout(controls=controls)
        self.last_food_time = 0
        self.last_rune_time = 0

    def get_food_setup(self):
        "Assign hotkey to AutoFood function"
        return input("Please type in the hotkey assigned to your food: ")

    def get_rune_setup(self):
        "Assign hotkey to RuneMaker function"
        return input("Please type in the hotkey assigned to the rune: ")

    def get_food_interval(self):
        "Set time interval for eating food"
        return int(input("Please type in the time interval for eating food: "))

    def get_rune_interval(self):
        "Set time interval for making rune"
        return int(input("Please type in the time interval for making rune: "))

    def eat_food(self, key):
        '''AutoEat feature'''
        self.controls.press(key)

    def make_rune(self, key):
        """Presses rune hotkey"""
        key = str(key).strip().lower()
        keys = [part.strip() for part in key.split("+")]
        if len(keys) == 1:
            self.controls.press(keys[0])
        else:
            self.controls.hotkey(*keys)

    def to_front(self):
        """Tibia in front of the other apps. Returns whether it worked."""
        return bring_game_to_front()

    def random_interval(self, low, high):
        """Returns a random interval between low and high seconds"""
        if high <= low:
            return low
        return random.uniform(low, high)

    def timer_expired(self, start_time, minutes, now):
        """Returns True when the bot has run for the given minutes"""
        return now - start_time >= minutes * 60

    def timed_logout(self):
        """Logs out when the logout timer runs out; True once out of the game."""
        return self.logout_bot.logout("LOGOUT TIMER REACHED", attempts=PATIENT, to_front=bring_game_to_front)

    def _bed_tools(self):
        from src.window_capture import capture_window, find_game_window
        window = find_game_window()
        if window is None:
            raise RuntimeError('Tibia window not found')

        def click(x, y, button):
            pyautogui.click(window.left + x, window.top + y, button=button)

        return click, lambda: capture_window(window)

    def bed_logout(self, bed, log):
        """Use the bed at `bed` (window points) and train Magic offline; True once out of the game."""
        from src import bed_training, incidents
        click, capture = self._bed_tools()
        return bed_training.train_in_bed(bed, log, click, self.controls.press, capture, incidents.game_state)

    def drag_item(self, start, end):
        """Drag between two window points."""
        from src.game_mouse import drag
        from src.window_capture import find_game_window
        window = find_game_window()
        if window is None:
            raise RuntimeError('Tibia window not found')
        drag(*((window.left + x, window.top + y) for x, y in (start, end)))

    def click_window(self, x, y, button, held=()):
        """Click in the game, at a part (0 to 1) of its window's width and height."""
        from src.game_mouse import click
        from src.window_capture import covering, find_game_window
        window = find_game_window()
        if window is None:
            raise RuntimeError('Tibia is not open, or its window is minimized')
        # Not on the very edge: a pointer in a corner of the screen stops all input (pyautogui's fail-safe).
        at = [start + min(max(part * length, 2), length - 3)
              for start, length, part in ((window.left, window.width, x), (window.top, window.height, y))]
        other = covering(at)
        if other:
            raise RuntimeError(f'Nothing was clicked: a window of {other} covers that place on the Mac')
        click(tuple(at), button, held, self.controls)

    def test_bed(self, bed):
        """Open the training dialog and close it again: (message, dialog image or None)."""
        from src import bed_training
        click, capture = self._bed_tools()
        position = pyautogui.position()
        try:
            return bed_training.test_bed(bed, click, self.controls.press, capture)
        finally:
            pyautogui.moveTo(*position)

    def sleep_computer(self, wait_for_logout=30, game_state=None, sleep=time.sleep, run=subprocess.run,
                       clock=time.monotonic):
        """Wait for Tibia to leave the game, then put the Mac to sleep.

        Sleeps even if the logout is not confirmed in time: a sleeping Mac drops
        the connection anyway. Returns a sentence for the activity log.
        """
        if game_state is None:
            from src.incidents import game_state
        deadline = clock() + wait_for_logout
        while True:
            try:
                state = game_state()
            except Exception:
                state = None
            if state is None or not state['in_game']:
                confirmed = True
                break
            if clock() >= deadline:
                confirmed = False
                break
            sleep(1)
        # pmset sleepnow: built into macOS, no administrator rights needed.
        run(['pmset', 'sleepnow'], check=True, capture_output=True, timeout=15)
        return ('Mac put to sleep after the logout' if confirmed else
                f'Mac put to sleep; Tibia still showed the game after {wait_for_logout} s (logout not confirmed)')
