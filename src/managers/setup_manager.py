"""User setup manager"""

import src.managers.config_manager
import sys
from pynput import mouse, keyboard


def _mac_escape_pressed():
    """Read Escape's fixed key code without querying the keyboard layout.

    pynput.keyboard.Listener resolves the current input source on its worker
    thread. Recent macOS versions trap in that layout API off the main queue.
    Selection only needs Escape, so no text/key-layout translation is needed.
    """
    from Quartz import CGEventSourceKeyState, kCGEventSourceStateCombinedSessionState
    return bool(CGEventSourceKeyState(kCGEventSourceStateCombinedSessionState, 53))


class SetupManager:
    """Manages all user setup"""

    def __init__(self, region=None):

        self.region = region

    def setup_region(self, key, on_step=None, cancel_event=None):
        """
        One-time setup for selecting the area.
        Saves coordinates to setup.json under key (if given)
        and returns them
        """

        coords = []

        if cancel_event is not None and cancel_event.is_set():
            return None

        if on_step:
            on_step("top_left")

        def on_click(x, y, button, pressed):
            if cancel_event is not None and cancel_event.is_set():
                return False
            if pressed and button == mouse.Button.left:
                coords.append((int(x), int(y)))

                if len(coords) == 1:
                    if on_step:
                        on_step("bottom_right_prompt")

                elif len(coords) == 2:
                    return False  # stop listener

        escape_listener = None
        try:
            if cancel_event is not None and sys.platform != "darwin":
                def on_key(key):
                    if key == keyboard.Key.esc:
                        cancel_event.set()
                        return False
                escape_listener = keyboard.Listener(on_press=on_key)
                escape_listener.start()
            with mouse.Listener(on_click=on_click) as listener:
                if cancel_event is None:
                    listener.join()
                else:
                    while not cancel_event.is_set() and listener.is_alive():
                        if sys.platform == "darwin" and _mac_escape_pressed():
                            cancel_event.set()
                            break
                        listener.join(0.05)
        finally:
            if escape_listener is not None:
                escape_listener.stop()

        if cancel_event is not None and cancel_event.is_set():
            return None

        if len(coords) != 2:
            raise RuntimeError("Could not monitor mouse clicks. Check MiniBot's input-monitoring permissions.")

        x1, y1 = coords[0]
        x2, y2 = coords[1]

        left = min(x1, x2)
        top = min(y1, y2)

        width = abs(x1 - x2)
        height = abs(y1 - y2)

        if width == 0 or height == 0:
            raise ValueError("Select an area with a positive width and height")

        self.region = (left, top, width, height)

        # key=None: caller stores the region itself (e.g. food list rows)
        if key:
            src.managers.config_manager.save_region(self.region, key)

        if on_step:
            on_step("done")

        print(f"[Setup] Done! Region set to: {self.region}")

        return self.region
