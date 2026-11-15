"""Screen reader unit testing"""

from unittest.mock import patch
from PIL import Image
from src.screen_reader import capture_region


def test_capture_region_keeps_full_resolution():
    """Tests capture uses screencapture -R and keeps Retina size"""

    def fake_run(args, check):
        Image.new("RGB", (40, 20)).save(args[-1])

    with patch("src.screen_reader.subprocess.run", side_effect=fake_run) as mock_run:
        im = capture_region((5, 10, 20, 10))

        assert mock_run.call_args[0][0][:4] == ["screencapture", "-x", "-R", "5,10,20,10"]
        assert im.size == (40, 20)
