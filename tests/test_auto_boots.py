import pytest
from PIL import Image

from src.auto_boots import BootsWatch, load_worn_boots, save_worn_boots


def test_saved_image_is_only_used_for_its_own_area(tmp_path):
    path = str(tmp_path / 'boots.png')
    save_worn_boots(Image.new('RGB', (64, 64), (1, 2, 3)), (10, 20, 32, 32), path=path)
    assert load_worn_boots((10, 20, 32, 32), path=path).getpixel((0, 0)) == (1, 2, 3)
    assert load_worn_boots((11, 20, 32, 32), path=path) is None
    assert load_worn_boots(None, path=str(tmp_path / 'missing.png')) is None


def test_no_image_never_reports_worn():
    watch = BootsWatch(capture=lambda r: Image.new('RGB', (64, 64)), load=lambda r: None)
    assert not watch.check((0, 0, 32, 32), 0)
    assert 'capture it again' in watch.status


@pytest.mark.skipif(load_worn_boots() is None, reason='worn boots not captured on this machine')
def test_the_real_worn_boots_image_matches_itself_only():
    image = load_worn_boots()
    region = (0, 0, image.width // 2, image.height // 2)    # captured on a Retina screen
    watch = BootsWatch(capture=lambda r: image, load=lambda r: image)
    assert not watch.check(region, 0) and watch.check(region, 10)
    assert not watch.empty
    dark = Image.new('RGB', image.size, (40, 40, 40))
    watch = BootsWatch(capture=lambda r: dark, load=lambda r: image)
    assert not watch.check(region, 0) and not watch.check(region, 10)
