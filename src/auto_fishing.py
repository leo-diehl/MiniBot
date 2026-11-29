"""
Fishing module
"""

import cv2
import numpy as np
import pyautogui
import time
import random
import src.managers.config_manager
from src import screen_reader
from src.window_capture import to_screen

class FishingBot:
    '''AutoFish'''
    def __init__(self, region=None, controls=pyautogui):
        self.controls = controls
        # If region is None, the user must run setup_region()
        self.region = region or src.managers.config_manager.load_region("fishing_region")
        self.tile_size = 32
        self.max_tiles = 12
        self.lower_blue = np.array([90, 50, 50])
        self.upper_blue = np.array([130, 255, 255])

        # State/Memory
        self.cached_tiles = []
        self.last_execution = 0
        self.next_interval = 20
        self.reset()

    def _get_unique_water_tiles(self, image=None):
        if not self.region:
            print("[Error] Region not defined. Run setup_region() first.")
            return []

        screenshot = image if image is not None else screen_reader.capture_region(self.region)
        # Retina captures have 2x pixels; work in points so tiles map to click positions.
        screenshot = screenshot.convert("RGB").resize((self.region[2], self.region[3]))
        img = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.lower_blue, self.upper_blue)

        unique_tiles = []
        # Clicks need screen points: add the window position to the saved area.
        # A passed-in image is a preview that only counts tiles, so it stays in window points.
        reg_x, reg_y, reg_w, reg_h = to_screen(self.region) if image is None else self.region

        for y in range(self.tile_size, reg_h - self.tile_size, self.tile_size):
            for x in range(self.tile_size, reg_w - self.tile_size, self.tile_size):
                checks = [
                    mask[y:y+self.tile_size, x:x+self.tile_size],
                    mask[y-self.tile_size:y, x:x+self.tile_size],
                    mask[y+self.tile_size:y+(self.tile_size*2), x:x+self.tile_size],
                    mask[y:y+self.tile_size, x-self.tile_size:x],
                    mask[y:y+self.tile_size, x+self.tile_size:x+(self.tile_size*2)]
                ]

                water_threshold = self.tile_size**2 * 0.95
                is_safe = all(a.size > 0 and cv2.countNonZero(a) > water_threshold for a in checks)

                if is_safe:
                    unique_tiles.append((x + reg_x + 16, y + reg_y + 16))
                    if len(unique_tiles) >= self.max_tiles:
                        return unique_tiles

        return unique_tiles

    def reset(self):
        """Reset the scheduler without sleeping or issuing input."""
        self.cached_tiles = []
        self.cycle_tiles = []
        self.target = None
        self.active_key = None
        self.click_at = 0
        self.next_cast = 0
        self.next_cycle = 0
        self.status = "Waiting to fish"

    @property
    def input_pending(self):
        """The selected rod owns input until its water click or cancellation."""
        return self.target is not None

    def cancel(self, clear_cursor=False):
        if self.input_pending and clear_cursor:
            self.controls.press("esc")
        self.target = None
        self.cycle_tiles = []
        self.active_key = None
        self.status = "Fishing stopped"

    def step(self, hotkey, should_continue, now=None):
        """Perform at most one input; the scheduler can run other features between casts."""
        now = time.monotonic() if now is None else now
        if not should_continue():
            self.cancel()
            return None
        if self.input_pending:
            if hotkey != self.active_key:
                # Finish the already selected rod before adopting an edited hotkey.
                hotkey = self.active_key
            if now < self.click_at:
                return None
            pyautogui.click(self.target)
            self.target = None
            self.next_cast = now + random.uniform(1.6, 2.2)
            self.status = "Waiting between casts"
            if not self.cycle_tiles:
                self.last_execution = now
                self.next_interval = random.uniform(15, 35)
                self.next_cycle = self.next_cast + self.next_interval
                self.status = "Cycle complete"
            return "cast"
        if now < self.next_cast:
            return None
        if not self.cycle_tiles:
            if now < self.next_cycle:
                self.status = f"Next fishing cycle in {max(1, int(self.next_cycle - now))}s"
                return None
            if not self.cached_tiles:
                self.status = "Scanning for water"
                self.cached_tiles = self._get_unique_water_tiles()
                if not should_continue():
                    self.cancel()
                    return None
                if not self.cached_tiles:
                    self.next_cycle = now + 10
                    self.status = "No water found; retrying in 10s"
                    return "no_water"
            self.cycle_tiles = list(self.cached_tiles)
            random.shuffle(self.cycle_tiles)
        if not hotkey or not should_continue():
            return None
        self.target = self.cycle_tiles.pop()
        self.active_key = hotkey
        self.controls.press(hotkey.lower())
        self.click_at = now + random.uniform(0.2, 0.4)
        self.status = "Selecting water"
        return "rod"
