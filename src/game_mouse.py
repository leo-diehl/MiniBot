"""Drag an item in the game window."""

import sys
import time

import pyautogui

# From the centre of an equipment slot to the centre of the backpack slot, in points.
# The inventory panel has one fixed layout. An item dropped there goes into the main backpack.
BACKPACK_FROM = {'boots': (37, -93), 'ring': (74, -71)}


def slot_and_backpack(slot, region):
    """(centre of this equipment slot, centre of the backpack slot) in window points."""
    left, top, width, height = region
    x, y = left + width / 2, top + height / 2
    return (x, y), (x + BACKPACK_FROM[slot][0], y + BACKPACK_FROM[slot][1])


def drag(start, end, native=None, sleep=time.sleep, steps=20):
    """Drag from one screen point to another, then put the pointer back.

    macOS needs real "dragged" events between press and release, or Tibia sees
    a click. The button is always released, at the end point once it got there.
    """
    pyautogui.failSafeCheck()
    if native is None and sys.platform != 'darwin':
        position = pyautogui.position()
        pyautogui.moveTo(*start)
        pyautogui.dragTo(*end, duration=0.4, button='left')
        pyautogui.moveTo(*position)
        return
    if native is None:
        import Quartz as native
    q = native

    def post(kind, point):
        q.CGEventPost(q.kCGHIDEventTap, q.CGEventCreateMouseEvent(None, kind, point, q.kCGMouseButtonLeft))

    position = q.CGEventGetLocation(q.CGEventCreate(None))
    at = start
    post(q.kCGEventMouseMoved, start)
    sleep(0.15)
    post(q.kCGEventLeftMouseDown, start)
    try:
        sleep(0.12)
        for step in range(1, steps + 1):
            point = tuple(a + (b - a) * step / steps for a, b in zip(start, end))
            post(q.kCGEventLeftMouseDragged, point)
            at = point
            sleep(0.015)
        sleep(0.12)
    except BaseException:
        at = start          # interrupted: drop the item where it was, never halfway (on the floor)
        raise
    finally:
        post(q.kCGEventLeftMouseUp, at)
    sleep(0.1)
    post(q.kCGEventMouseMoved, (position.x, position.y))
