"""Eat every so often, the first food that is not used up."""

from src import screen_reader
from src.blocks.base import DoWhen, duration
from src.managers.food_manager import choose_food


class Food(DoWhen):
    name = 'food'

    def keys(self, values):
        return [food['key'] for food in values['foods'] if food['key']]

    def every(self, values):
        return values['food_interval'], values['food_interval_max'], None

    def do(self, values):
        bot = self.bot
        foods = [food for food in values['foods'] if food['key']]
        if values['food_read_counts']:
            index, _ = choose_food(foods, lambda region: screen_reader.read_region(region, 'food'))
        else:
            index = 0 if foods else None
        if bot.stop.is_set() or bot.game_wait_reason() is not None:
            return False                # reading the counts took a moment
        if index is None:
            bot.log('Food: no food available')
            return True
        bot.features.eat_food(foods[index]['key'].lower())
        bot.sent(self.name)
        bot.write_log(f"Food: pressed {foods[index]['key']}")
        return True

    def status(self, values, now):
        return {'food': f'Next action in {duration(self.next_at - now)}'}
