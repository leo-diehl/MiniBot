"""Window lookup and window-point to screen-point conversion"""

from src import window_capture
from src.window_capture import GameWindow, find_game_window, to_screen, window_origin


def info(number, owner, layer, x, y, w, h):
    return {"kCGWindowNumber": number, "kCGWindowOwnerName": owner, "kCGWindowLayer": layer,
            "kCGWindowBounds": {"X": x, "Y": y, "Width": w, "Height": h}}


def test_picks_largest_normal_game_window():
    windows = [
        info(1, "Tibia", 0, 0, 30, 300, 200),        # small dialog
        info(2, "Tibia", 0, 0, 30, 2560, 1410),      # main window
        info(3, "Tibia", 25, 0, 0, 3000, 2000),      # overlay layer, ignored
        info(4, "Safari", 0, 0, 0, 4000, 3000),      # other app, ignored
    ]
    assert find_game_window(window_list=windows) == GameWindow(2, 0, 30, 2560, 1410)


def test_no_game_window():
    assert find_game_window(window_list=[info(4, "Safari", 0, 0, 0, 10, 10)]) is None


def test_to_screen_adds_window_position():
    assert to_screen((2394, 282, 30, 10), origin=(0, 30)) == (2394, 312, 30, 10)
    assert to_screen((10, 20, 5, 5), origin=(476.0, -1112.0)) == (486, -1092, 5, 5)


def test_window_origin_is_cached_for_a_second(monkeypatch):
    monkeypatch.setattr(window_capture, "_origin_cache", {"at": None, "origin": None})
    calls = []

    def find():
        calls.append(1)
        return GameWindow(1, 50, 60, 100, 100)

    now = [0.0]
    assert window_origin(clock=lambda: now[0], find=find) == (50, 60)
    now[0] = 0.5
    window_origin(clock=lambda: now[0], find=find)
    assert len(calls) == 1
    now[0] = 1.2
    window_origin(clock=lambda: now[0], find=find)
    assert len(calls) == 2


def test_missing_window_raises(monkeypatch):
    monkeypatch.setattr(window_capture, "_origin_cache", {"at": None, "origin": None})
    try:
        window_origin(find=lambda: None)
    except RuntimeError as exc:
        assert "Tibia window not found" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def test_picker_ignores_saved_area_outside_the_capture():
    """An area saved on a bigger window must not zoom the picker into empty space."""
    import tkinter as tk
    from PIL import Image
    from src.area_picker import AreaPicker
    root = tk.Tk()
    root.withdraw()
    try:
        outside = AreaPicker(root, Image.new("RGB", (100, 50)), lambda area: None, initial=(4786, 562, 64, 22))
        inside = AreaPicker(root, Image.new("RGB", (100, 50)), lambda area: None, initial=(10, 10, 5, 5))
        assert outside.selection is None
        assert inside.selection == (10, 10, 5, 5)
    finally:
        root.destroy()
