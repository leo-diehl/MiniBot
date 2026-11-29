"""
Unit tests for SetupManager.

These tests verify:
- region selection via simulated mouse clicks
- config saving behavior
- optional callback handling (on_step)
- robustness when callbacks are not provided

All pynput mouse input is fully mocked to ensure deterministic tests.
"""

import pytest
from unittest.mock import patch
from src.managers.setup_manager import SetupManager


# ==================================================
# Fake mouse module used to replace pynput
# ==================================================
class FakeMouse:
    """
    Simulates pynput.mouse module for unit testing.

    This avoids OS-level mouse hooks and ensures deterministic behavior.
    """

    class Button:
        """Button"""
        left = "left"

    class Listener:
        """
        Fake listener that simulates two user clicks:
        - top-left corner
        - bottom-right corner
        """

        def __init__(self, on_click=None):
            self.on_click = on_click

        def __enter__(self):
            # Simulate first click (top-left)
            self.on_click(10, 20, FakeMouse.Button.left, True)

            # Simulate second click (bottom-right)
            self.on_click(110, 220, FakeMouse.Button.left, True)

            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def join(self):
            """Join function"""
            # No blocking required in tests
            pass


# ==================================================
# TEST 1: Full setup flow with callback
# ==================================================
def test_setup_region_saves_region():
    """
    Ensures:
    - region is calculated correctly
    - config is saved
    - on_step callback is triggered in correct order
    """

    manager = SetupManager()
    steps = []

    def on_step(step):
        steps.append(step)

    with patch("src.managers.setup_manager.mouse", FakeMouse), \
         patch("src.managers.config_manager.save_region") as mock_save:

        manager.setup_region("test_region", on_step=on_step)

    # Validate calculated region
    assert manager.region == (10, 20, 100, 200)

    # Validate config save
    mock_save.assert_called_once_with(
        (10, 20, 100, 200),
        "test_region"
    )

    # Validate UI step flow
    assert steps == ["top_left", "bottom_right_prompt", "done"]


# ==================================================
# TEST 2: Setup without callback (headless mode)
# ==================================================
def test_setup_region_without_callback():
    """
    Ensures setup works even when no on_step callback is provided.
    """

    manager = SetupManager()

    with patch("src.managers.setup_manager.mouse", FakeMouse), \
         patch("src.managers.config_manager.save_region") as mock_save:

        manager.setup_region("test_region")

    assert manager.region == (10, 20, 100, 200)
    mock_save.assert_called_once()


# ==================================================
# TEST 3: Edge case safety (defensive behavior)
# ==================================================
def test_setup_region_safe_execution_flow():
    """
    Ensures function does not crash under minimal conditions.

    This verifies:
    - listener still runs
    - region is still computed
    - no dependency on external callback or UI
    """

    manager = SetupManager()

    with patch("src.managers.setup_manager.mouse", FakeMouse), \
         patch("src.managers.config_manager.save_region"):

        try:
            manager.setup_region("test_region")
        except Exception as e:
            pytest.fail(f"SetupManager crashed unexpectedly: {e}")

    assert manager.region == (10, 20, 100, 200)


def test_escape_cancels_selection_without_saving():
    import threading
    from types import SimpleNamespace
    from unittest.mock import Mock
    cancel = threading.Event()
    escape = object()
    keyboard_listener = Mock()
    def listener(on_press):
        keyboard_listener.start.side_effect = lambda: on_press(escape)
        return keyboard_listener
    fake_keyboard = SimpleNamespace(Key=SimpleNamespace(esc=escape), Listener=listener)
    old = (1, 2, 30, 40)
    manager = SetupManager(region=old)
    with patch('src.managers.setup_manager.mouse', FakeMouse), \
         patch('src.managers.setup_manager.sys.platform', 'linux'), \
         patch('src.managers.setup_manager.keyboard', fake_keyboard), \
         patch('src.managers.config_manager.save_region') as save:
        assert manager.setup_region('ring_region', cancel_event=cancel) is None
    assert manager.region == old
    save.assert_not_called()
    keyboard_listener.stop.assert_called_once()


def test_macos_escape_does_not_start_keyboard_layout_listener():
    import threading
    from unittest.mock import MagicMock
    cancel = threading.Event()
    manager = SetupManager(region=(1, 2, 30, 40))
    mouse_listener = MagicMock()
    mouse_listener.__enter__.return_value = mouse_listener
    mouse_listener.is_alive.return_value = True

    with patch('src.managers.setup_manager.sys.platform', 'darwin'), \
         patch('src.managers.setup_manager.mouse.Listener', return_value=mouse_listener), \
         patch('src.managers.setup_manager.keyboard.Listener') as keyboard_listener, \
         patch('src.managers.setup_manager._mac_escape_pressed', return_value=True) as escape, \
         patch('src.managers.config_manager.save_region') as save:
        assert manager.setup_region('ring_region', cancel_event=cancel) is None

    escape.assert_called_once()
    keyboard_listener.assert_not_called()
    save.assert_not_called()
    assert manager.region == (1, 2, 30, 40)


def test_macos_click_selection_saves_without_keyboard_listener():
    import threading
    from unittest.mock import MagicMock
    cancel = threading.Event()
    manager = SetupManager()

    class MacMouse(FakeMouse):
        class Listener(FakeMouse.Listener):
            def is_alive(self):
                return False

    with patch('src.managers.setup_manager.sys.platform', 'darwin'), \
         patch('src.managers.setup_manager.mouse', MacMouse), \
         patch('src.managers.setup_manager.keyboard.Listener') as keyboard_listener, \
         patch('src.managers.config_manager.save_region') as save:
        assert manager.setup_region('ring_region', cancel_event=cancel) == (10, 20, 100, 200)

    keyboard_listener.assert_not_called()
    save.assert_called_once_with((10, 20, 100, 200), 'ring_region')
