"""Fill Tibia's password from the macOS Keychain on the login screen.

The password is saved once, by you, in the Keychain:
    security add-generic-password -U -s "MiniBot Tibia" -a tibia -w
It is never written to setup.json or any log. It reaches Tibia through the
accessibility API (the field's value is set directly), not as key presses, so
the keyboard trace in session.log never sees it either.

Tibia's screens, as the accessibility API shows them (checked live):
- character list: no text fields;
- login screen: two text fields, the remembered email, then the password.

A dropped connection leaves a "Connection lost" box over that screen. Enter
does not press its Ok (2026-12-11: 23 Enters in 30 min, the box still there),
so close_dialog clicks it. The box is found by the letters of its Ok button.
The character list has the same button but takes Enter, so it is left alone.
"""

import os
import subprocess

import cv2
import numpy as np
from PIL import Image

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
TEXT_CUTOFF = 130
MATCH_THRESHOLD = 0.85

KEYCHAIN_SERVICE = 'MiniBot Tibia'
KEYCHAIN_ACCOUNT = 'tibia'


def read_password(run=subprocess.run):
    """The saved password, or None when none is saved."""
    try:
        result = run(['security', 'find-generic-password', '-s', KEYCHAIN_SERVICE, '-a', KEYCHAIN_ACCOUNT, '-w'],
                     capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    password = result.stdout.rstrip('\n') if result.returncode == 0 else ''
    return password or None


def _text_fields(pid):
    import HIServices as AX
    app = AX.AXUIElementCreateApplication(pid)
    AX.AXUIElementSetMessagingTimeout(app, 1.0)

    def attr(element, name):
        error, value = AX.AXUIElementCopyAttributeValue(element, name, None)
        return value if error == 0 else None

    fields = []

    def walk(element, depth=0):
        if depth > 14:
            return
        if attr(element, 'AXRole') == 'AXTextField':
            fields.append(element)
        for child in attr(element, 'AXChildren') or []:
            walk(child, depth + 1)

    for window in attr(app, 'AXWindows') or []:
        walk(window)
    return fields


def fill_password(pid, read=read_password, fields=_text_fields):
    """On the login screen, put the saved password in its field.

    Returns 'filled', 'not login screen' (character list, dialog, game),
    'no password saved' or 'could not fill'.
    """
    found = fields(pid)
    if len(found) != 2:
        return 'not login screen'
    password = read()
    if password is None:
        return 'no password saved'
    import HIServices as AX
    field = found[1]
    AX.AXUIElementSetAttributeValue(field, 'AXFocused', True)
    error = AX.AXUIElementSetAttributeValue(field, 'AXValue', password)
    return 'filled' if error == 0 else 'could not fill'


def _find(pixels, name):
    """(score, centre) of a picture's letters in the window, one pixel per point."""
    def letters(rgb):
        return ((cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) > TEXT_CUTOFF) * 255).astype(np.uint8)

    with Image.open(os.path.join(DATA, name)) as image:
        template = np.asarray(image.convert('RGB'))
    height, width = template.shape[:2]
    if pixels.shape[0] < height or pixels.shape[1] < width:
        return 0.0, None
    _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(letters(pixels), letters(template), cv2.TM_CCOEFF_NORMED))
    return float(score), (x + width / 2, y + height / 2)


def find_dialog_ok(pixels):
    """Centre of the Ok button of a message box, in window points; None without one."""
    if _find(pixels, 'select_character_title.png')[0] >= MATCH_THRESHOLD:
        return None
    score, center = _find(pixels, 'dialog_ok.png')
    return center if score >= MATCH_THRESHOLD else None


def _click(x, y):
    import pyautogui
    from src.window_capture import find_game_window
    window = find_game_window()
    if window is None:
        raise RuntimeError('Tibia window not found')
    pyautogui.click(window.left + x, window.top + y)


def close_dialog(capture=None, click=_click):
    """Click Ok on a message box over the login screen. True when there was one."""
    if capture is None:
        from src.boots_swap import capture_game as capture
    center = find_dialog_ok(capture())
    if center is None:
        return False
    click(*center)
    return True
