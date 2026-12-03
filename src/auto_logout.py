"""
Autologger module

"""

import sys

import cv2
import numpy as np
import pyautogui
import time
import src.managers.config_manager
from src import screen_reader


def green_bar_pixels(image):
    """Read-only battle-list detection, also used by the setup preview."""
    img = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([40, 100, 100]), np.array([70, 255, 255]))
    return cv2.countNonZero(mask)

class Autologger:
    '''Autologout when health bar appears in battlelist'''
    def __init__(self, region=None, controls=pyautogui):
        self.controls = controls
        # Load saved battlelist region from setup.json
        self.region = region or src.managers.config_manager.load_region("battlelist_region")

        # HSV values for green health bars
        self.lower_green = np.array([40, 100, 100])
        self.upper_green = np.array([70, 255, 255])

    def scan_for_danger(self):
        """
        Returns True if a green health bar is detected
        in the battle list.
        """

        screenshot = screen_reader.capture_region(self.region)

        green_pixels = green_bar_pixels(screenshot)

        # Ignore tiny noise
        if green_pixels > 15:
            print(f"[Autologger] Danger detected ({green_pixels} green pixels)")
            return True

        return False

    def logout(self, reason="PLAYER DETECTED", game_state=None, platform=sys.platform, sleep=time.sleep,
               attempts=3):
        """Logout when player is detected or the logout timer runs out.

        Returns True once the game is left (always True off macOS, where it is not checked).
        """
        print(f"[!!!] {reason} - LOGGING OUT IMMEDIATELY")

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
            self.controls.hotkey('command', 'l')
            for _ in range(20):
                sleep(0.25)
                state = game_state()
                if state is None or not state['in_game']:
                    return True
        return False
