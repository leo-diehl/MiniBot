"""Log the character out with the game's own shortcut."""

import sys
import time

import pyautogui

TRY_SECONDS = 5             # how long one Cmd+L gets
PATIENT = 24                # tries: Tibia refuses for about a minute after a fight


class Logout:
    def __init__(self, controls=pyautogui):
        self.controls = controls

    def logout(self, reason, game_state=None, platform=sys.platform, sleep=time.sleep,
               attempts=3, to_front=None):
        """Returns True once the game is left (always True off macOS, where it is not checked).
        """
        print(f"[Logout] {reason}")

        if platform != "darwin":
            self.controls.hotkey('ctrl', 'l')
            time.sleep(0.2)
            self.controls.press('enter')
            time.sleep(0.2)
            self.controls.press('enter')
            return True

        # Tibia on macOS ignores Ctrl+L: its "Ctrl+L" logout is Cmd+L, and it
        # logs out at once to the character list (tested live). Never press
        # Enter afterwards: Enter on the character list logs straight back in.
        # Tibia refuses while the character is in a fight, so check and retry.
        if game_state is None:
            from src.incidents import game_state
        for _ in range(attempts):
            if to_front:
                to_front()                  # else another app would get the Cmd+L
                sleep(0.25)
            self.controls.hotkey('command', 'l')
            for _ in range(TRY_SECONDS * 4):
                sleep(0.25)
                state = game_state()
                if state is None or not state['in_game']:
                    return True
        return False
