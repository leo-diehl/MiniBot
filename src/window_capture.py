"""Find the Tibia window and capture it as an image.

macOS terms used here:
- Window server: the macOS process that owns every on-screen window. It
  hands out window IDs and bounds through CGWindowListCopyWindowInfo.
- Points vs pixels: window bounds are in points. A Retina (2x) screen draws
  each point with 2x2 pixels, so a capture can be larger than its bounds.
  scale = captured pixel width / window point width.
"""

import os
import subprocess
import tempfile
import time
from dataclasses import dataclass

from PIL import Image

GAME_OWNER = "Tibia"


@dataclass(frozen=True)
class GameWindow:
    window_id: int
    left: float      # points, top-left of the screen = (0, 0)
    top: float
    width: float
    height: float


def find_game_window(owner=GAME_OWNER, window_list=None):
    """Return the largest normal on-screen window owned by the game, or None.

    Layer 0 is the normal window level; menus, tooltips and overlays use
    other layers. The game's main window is the biggest one it owns.
    """

    if window_list is None:
        import Quartz as Q
        window_list = Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements,
            Q.kCGNullWindowID)

    candidates = []
    for info in window_list:
        if info.get("kCGWindowOwnerName") != owner or info.get("kCGWindowLayer") != 0:
            continue
        bounds = info["kCGWindowBounds"]
        candidates.append(GameWindow(int(info["kCGWindowNumber"]), float(bounds["X"]), float(bounds["Y"]),
                                     float(bounds["Width"]), float(bounds["Height"])))

    return max(candidates, key=lambda w: w.width * w.height, default=None)


def capture_window(window):
    """Capture only this window's content (no shadow), even if covered.

    Returns (image, scale). The window server composites each window
    separately, which is why another window on top does not show up.
    """

    fd, path = tempfile.mkstemp(".png")
    os.close(fd)
    try:
        # -l: capture by window ID, -o: no drop shadow, -x: no shutter sound
        subprocess.run(["screencapture", "-x", "-o", "-l", str(window.window_id), path], check=True)
        with Image.open(path) as image:
            image.load()
            image = image.convert("RGB")
    finally:
        os.unlink(path)

    return image, image.width / window.width


def window_signature(window=None, scale=None):
    """{"width", "height", "scale"} of the game window: what saved areas depend on.

    Without a known scale, capture one point at the window corner: on a 2x
    (Retina) screen that point comes back as 2x2 pixels.
    """
    window = window or find_game_window()
    if window is None:
        return None
    if scale is None:
        from src.screen_reader import capture_screen_region
        scale = capture_screen_region((round(window.left), round(window.top), 1, 1)).width
    return {"width": round(window.width), "height": round(window.height), "scale": scale}


def describe_signature(signature):
    return f"{signature['width']}x{signature['height']} at {signature['scale']:g}x" if signature else "unknown size"


# Saved areas are window points: (0, 0) is the window's top-left corner,
# title bar included. Captures and clicks need screen points, so they add
# the window's current position. Looking the window up costs a call to the
# window server; one lookup per second is plenty for a window that stays put.
_ORIGIN_TTL = 1.0
_origin_cache = {"at": None, "origin": None}


def window_origin(clock=time.monotonic, find=find_game_window):
    now = clock()
    if _origin_cache["at"] is None or now - _origin_cache["at"] >= _ORIGIN_TTL:
        window = find()
        if window is None:
            raise RuntimeError("Tibia window not found; open the client to capture areas")
        _origin_cache.update(at=now, origin=(window.left, window.top))
    return _origin_cache["origin"]


def to_screen(region, origin=None):
    """Window-point area (left, top, width, height) -> screen-point area."""
    left, top, width, height = region
    ox, oy = origin if origin is not None else window_origin()
    return (round(ox + left), round(oy + top), width, height)


if __name__ == "__main__":
    from datetime import datetime
    from src.screen_reader import DEBUG_DIR

    window = find_game_window()
    if window is None:
        raise SystemExit("Tibia window not found. Is the client open and on screen?")
    image, scale = capture_window(window)
    os.makedirs(DEBUG_DIR, exist_ok=True)
    out = os.path.join(DEBUG_DIR, f"window_{datetime.now():%Y%m%d_%H%M%S}.png")
    image.save(out)
    print(window)
    print(f"captured {image.width}x{image.height} px, scale {scale:g} -> {out}")
