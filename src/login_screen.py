"""Fill Tibia's password from the macOS Keychain on the login screen.

The password is saved once, by you, in the Keychain:
    security add-generic-password -U -s "MiniBot Tibia" -a tibia -w
It is never written to setup.json or any log. It reaches Tibia through the
accessibility API (the field's value is set directly), not as key presses, so
the keyboard trace in session.log never sees it either.

Tibia's screens, as the accessibility API shows them (checked live):
- character list: no text fields;
- login screen: two text fields, the remembered email, then the password.
"""

import subprocess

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
