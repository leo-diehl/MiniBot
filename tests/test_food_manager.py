"""Food order manager unit testing"""

from src.managers.food_manager import choose_food, food_status, EMPTY, HAS_FOOD, UNKNOWN


def reader(readings):
    """Returns a fake read function keyed by region"""
    return lambda region: readings[region]


def test_food_status():
    """Tests count readings map to statuses"""
    assert food_status(87, 2) == HAS_FOOD
    assert food_status(0, 1) == EMPTY
    assert food_status(None, 0) == EMPTY
    assert food_status(None, 2) == UNKNOWN


def test_choose_first_food_with_count():
    """Tests the first food in order is used while it lasts"""
    foods = [{"key": "9", "region": "a"}, {"key": "8", "region": "b"}]

    index, _ = choose_food(foods, reader({"a": (87, "", 2), "b": (20, "", 2)}))

    assert index == 0


def test_choose_skips_empty_food():
    """Tests an empty food is skipped for the next one"""
    foods = [{"key": "9", "region": "a"}, {"key": "8", "region": "b"}]

    index, log = choose_food(foods, reader({"a": (0, "", 1), "b": (20, "", 2)}))

    assert index == 1
    assert log == ["9: empty", "8: 20"]


def test_choose_tries_unreadable_food():
    """Tests an unreadable count is still tried, not skipped"""
    foods = [{"key": "9", "region": "a"}, {"key": "8", "region": "b"}]

    index, _ = choose_food(foods, reader({"a": (None, "", 2), "b": (20, "", 2)}))

    assert index == 0


def test_choose_all_empty():
    """Tests None when every food is empty"""
    foods = [{"key": "9", "region": "a"}, {"key": "8", "region": "b"}]

    index, _ = choose_food(foods, reader({"a": (0, "", 1), "b": (None, "", 0)}))

    assert index is None


def test_choose_food_without_area_is_used():
    """Tests a food with no area is pressed without checking"""
    index, _ = choose_food([{"key": "9", "region": None}], reader({}))

    assert index == 0
