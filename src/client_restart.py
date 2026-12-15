"""Restart Tibia through its launcher: the way out when the client can't get back into the game.

2026-12-15: a client update came with the server save. The old client could not
reach the world ("Failed to establish connection to the game server"), and from
11:16 it showed an empty screen with nothing to press: 67 Enters until 12:15 did
nothing. Opening the launcher at 19:06 installed the update and started the new
client, which logged in at once. The launcher starts the client by itself, a
moment after it is ready (its log: 2026-12-06 without an update, 2026-12-08 and
2026-12-15 with one), so nothing has to be pressed in it.

Which version is published can't be asked: the update server answers programs
with a bot check. So the restart is not tied to an update; it is the next step
whenever logging back in does not work for a while.

Only while the character is out of the game: quitting the client in the game
drops the session. That is why nothing else in MiniBot ever opens Tibia.
"""

import subprocess

LAUNCHER = '/Applications/Tibia.app'
CLIENT = 'com.tibia.client'


def _app(pid):
    import AppKit
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None
    return app if app is not None and app.bundleIdentifier() == CLIENT else None


class Client:
    """What the relogger does with the Tibia app itself."""

    def quit(self, pid, force=False):
        app = _app(pid)
        if app is not None:
            app.forceTerminate() if force else app.terminate()

    def gone(self, pid):
        app = _app(pid)
        return app is None or bool(app.isTerminated())

    def open_launcher(self):
        subprocess.run(['open', LAUNCHER], check=True, timeout=30, capture_output=True)

    def to_front(self):
        from src.incidents import bring_game_to_front
        return bring_game_to_front()
