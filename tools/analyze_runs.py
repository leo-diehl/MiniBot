"""Summarise bot runs from debug/session.log*: casts, gaps without casts, and why.

    .venv/bin/python -m tools.analyze_runs [since HH:MM]
"""
import glob
import json
import os
import re
import sys
from datetime import datetime

from src.screen_reader import DEBUG_DIR

STAMP = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) (.*)$")


def lines():
    files = sorted(glob.glob(os.path.join(DEBUG_DIR, "session.log*")), key=os.path.getmtime)
    for path in files:
        with open(path, errors="ignore") as f:
            for raw in f:
                m = STAMP.match(raw.rstrip("\n"))
                if m:
                    yield datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(3)


def runs(since):
    run = None
    for t, msg in lines():
        if t < since:
            continue
        if msg == "Bot running":
            if run:
                yield run
            run = {"start": t, "events": []}
        elif run is not None:
            run["events"].append((t, msg))
            if msg.startswith("Bot stopped"):
                yield run
                run = None
    if run:
        yield run


def summarise(run):
    ev = run["events"]
    casts = [t for t, m in ev if m.startswith("Runes:") or m.startswith("Alternate spell:")]
    end = ev[-1][0] if ev else run["start"]
    print(f"\n=== run {run['start']:%H:%M:%S} - {end:%H:%M:%S} ({(end - run['start']).seconds // 60} min): {len(casts)} casts")
    points = [run["start"]] + casts + [end]
    gaps = sorted(((b - a).seconds, a, b) for a, b in zip(points, points[1:]))[::-1]
    for seconds, a, b in gaps[:4]:
        if seconds < 90:
            break
        print(f"  gap {seconds // 60}m{seconds % 60:02d}s without a cast: {a:%H:%M:%S} -> {b:%H:%M:%S}")
        notable, snaps, focus_away = [], [], 0
        for t, m in ev:
            if not (a <= t <= b):
                continue
            if m.startswith("Scheduler:"):
                try:
                    d = json.loads(m[len("Scheduler: "):])
                except ValueError:
                    continue
                snaps.append((t, d))
            elif m.startswith("Game focus:") and "game=False" in m:
                focus_away += 1
            elif not m.startswith(("Ring detection", "Keyboard:", "Game focus:", "Food: pressed")):
                notable.append((t, m))
        for t, m in notable[:12]:
            print(f"    {t:%H:%M:%S} {m[:150]}")
        if focus_away:
            print(f"    (focus left Tibia {focus_away} times)")
        for t, d in snaps[:: max(1, len(snaps) // 4)][:5]:
            mana, soul = d.get("mana", {}), d.get("soul", {})
            print(f"    {t:%H:%M:%S} mana={mana.get('value')} fault={mana.get('fault')} await={bool(mana.get('awaiting_cast'))} "
                  f"soul={soul.get('state')}:{soul.get('value')} wait={d.get('game_wait')} activity={d.get('activity')} "
                  f"draft={d.get('draft_pending')} rune_due={d.get('next_actions_in_seconds', {}).get('rune')}")


if __name__ == "__main__":
    since = datetime.strptime(f"2026-11-30 {sys.argv[1] if len(sys.argv) > 1 else '19:30'}", "%Y-%m-%d %H:%M")
    for run in runs(since):
        summarise(run)
