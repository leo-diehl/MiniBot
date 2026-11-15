"""
Food order manager

Picks which food hotkey to press, in the user's order,
skipping foods whose hotkey count reads empty.
"""

EMPTY = "empty"
HAS_FOOD = "has food"
UNKNOWN = "unknown"


def food_status(value, digit_count):
    """
    Turns a hotkey count reading into a status.
    No number shown or a 0 means empty. Digits that could not be
    read count as unknown, so the food is still tried rather than skipped.
    """

    if digit_count == 0 or value == 0:
        return EMPTY

    if value is None:
        return UNKNOWN

    return HAS_FOOD


def choose_food(foods, read):
    """
    Returns (index, log) of the first food that is not empty.
    foods: [{"key": str, "region": tuple or None}] in eating order.
    read: function(region) -> (value, details, digit_count).
    Foods without an area cannot be checked and are always used.
    index is None when every food is empty.
    """

    log = []

    for i, food in enumerate(foods):

        if not food.get("region"):
            log.append(f"{food['key']}: no area")
            return i, log

        value, _, digit_count = read(food["region"])

        status = food_status(value, digit_count)

        log.append(
            f"{food['key']}: {value if status == HAS_FOOD else status}"
        )

        if status != EMPTY:
            return i, log

    return None, log
