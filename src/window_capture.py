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


def _all_windows():
    import Quartz as Q
    return Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements,
                                        Q.kCGNullWindowID)


def _bounds(info):
    bounds = info["kCGWindowBounds"]
    return tuple(float(bounds[name]) for name in ("X", "Y", "Width", "Height"))


def windows_over(window, owner=GAME_OWNER, window_list=None):
    """The game's other windows in front of its main one, such as an open menu: GameWindows, the lowest first."""
    found = []
    for info in _all_windows() if window_list is None else window_list:      # front to back
        number = int(info["kCGWindowNumber"])
        if number == window.window_id:
            break
        left, top, width, height = _bounds(info)
        if (info.get("kCGWindowOwnerName") == owner and info.get("kCGWindowAlpha", 1) > 0
                and left < window.left + window.width and left + width > window.left
                and top < window.top + window.height and top + height > window.top):
            found.append(GameWindow(number, left, top, width, height))
    return found[::-1]


def covering(point, owner=GAME_OWNER, window_list=None):
    """The app whose window is in front of the game at this screen point, or None.

    Layers from 20 on are the Dock, the menu bar and see-through helpers over the whole screen.
    """
    x, y = point
    for info in _all_windows() if window_list is None else window_list:
        left, top, width, height = _bounds(info)
        if not (left <= x < left + width and top <= y < top + height) or info.get("kCGWindowAlpha", 1) == 0:
            continue
        if info.get("kCGWindowOwnerName") == owner:
            return None
        if 0 <= info.get("kCGWindowLayer", 0) < 20:
            return info.get("kCGWindowOwnerName") or "another app"
    return None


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


def cached_game_window(clock=time.monotonic, find=find_game_window):
    """The game window, looked up at most once a second."""
    now = clock()
    if _origin_cache["at"] is None or now - _origin_cache["at"] >= _ORIGIN_TTL:
        window = find()
        if window is None:
            raise RuntimeError("Tibia window not found; open the client to capture areas")
        _origin_cache.update(at=now, origin=(window.left, window.top), window=window)
    return _origin_cache.get("window")


def window_origin(clock=time.monotonic, find=find_game_window):
    cached_game_window(clock, find)
    return _origin_cache["origin"]


def capture_window_area(screen_rect, window_id):
    """Capture part of ONE window, in-process, as a PIL image (None if unavailable).

    Unlike the screencapture command (a new process per capture: ~2 s each on
    the MacBook), this asks the window server directly (~15 ms), and it sees
    the game even while another window (a terminal) covers it.
    """
    import Quartz as Q
    image = Q.CGWindowListCreateImage(Q.CGRectMake(*screen_rect), Q.kCGWindowListOptionIncludingWindow,
                                      window_id, Q.kCGWindowImageBoundsIgnoreFraming)
    if image is None:
        return None
    width, height = Q.CGImageGetWidth(image), Q.CGImageGetHeight(image)
    if not width or not height:
        return None
    data = Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(image))
    # 32-bit little-endian pixels with alpha first = bytes in B, G, R, A order.
    return Image.frombuffer("RGBA", (width, height), bytes(data), "raw", "BGRA",
                            Q.CGImageGetBytesPerRow(image), 1).convert("RGB")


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
