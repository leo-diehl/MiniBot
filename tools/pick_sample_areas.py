"""Pick extra number areas for digit sample collection (not bot settings).

    .venv/bin/python -m tools.pick_sample_areas [font]

font is the reader font the numbers use: food (hotkey counts, default),
soul or mana. Opens the area picker repeatedly; Save adds an area,
Esc/Cancel finishes. Areas are saved in window points to
debug/digit_samples/areas.json.
"""

import json
import os
import sys
import tkinter as tk

from src.area_picker import AreaPicker
from src.screen_reader import DEBUG_DIR
from src.window_capture import capture_window, find_game_window

AREAS_FILE = os.path.join(DEBUG_DIR, "digit_samples", "areas.json")


def load_areas():
    if not os.path.exists(AREAS_FILE):
        return []
    with open(AREAS_FILE) as f:
        return json.load(f)


def main(font="food"):
    window = find_game_window()
    if window is None:
        raise SystemExit("Tibia window not found")
    shot, scale = capture_window(window)
    areas = load_areas()
    root = tk.Tk()
    root.withdraw()

    def ask():
        AreaPicker(root, shot, done, title=f"{font} sample area {len(areas) + 1}: Save adds it, Esc finishes")

    def done(area):
        if area is None:
            os.makedirs(os.path.dirname(AREAS_FILE), exist_ok=True)
            with open(AREAS_FILE, "w") as f:
                json.dump(areas, f, indent=2)
            print(f"{len(areas)} sample areas saved to {AREAS_FILE}")
            root.destroy()
            return
        region = [round(v / scale) for v in area]
        areas.append({"font": font, "region": region})
        print(f"added {font} area {region}")
        root.after(100, ask)

    ask()
    root.mainloop()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "food")
