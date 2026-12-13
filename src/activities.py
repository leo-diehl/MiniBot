"""What can be switched on: the one list for the settings, the bot and the interface.

A new activity is one line here, its block (src/blocks) with a place in
BotRunner.blocks, and its line in web/src/state/useActivities.ts. This module
only knows names.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Activity:
    name: str                   # "<name>_enabled" in the settings, and the name of its block
    label: str
    page: str = None            # what the interface calls it, where that differs
    block: str = None           # the kind of block a phase runs it with, if there is nothing to choose for it
    mac_only: bool = False


ACTIVITIES = (
    Activity('rune', 'Casting', page='cast'),
    Activity('restock', 'Restocking'),
    Activity('boots', 'Soft boots'),
    Activity('food', 'Food', block='food'),
    Activity('ring', 'Ring'),
    Activity('dance', 'Turns', block='dance', mac_only=True),
    Activity('chat', 'Text', block='chat', mac_only=True),
    Activity('relog', 'Reconnect', mac_only=True),
    Activity('listen', 'Listening', mac_only=True),
)
NAMES = {activity.name: activity.label for activity in ACTIVITIES}
SWITCHES = {activity.page or activity.name: activity.name for activity in ACTIVITIES}
"""What the interface calls them: what they are in the settings."""
SIMPLE_BLOCKS = tuple(activity.block for activity in ACTIVITIES if activity.block)
"""Blocks a phase has or has not."""
MAC_ONLY = tuple(activity.name for activity in ACTIVITIES if activity.mac_only)
