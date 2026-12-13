"""The end of a session: train in bed or log out, then put the Mac to sleep when the phase says so."""

from src.blocks.base import region_tuple


class Ending:
    def __init__(self, bot):
        self.bot = bot

    def run(self, values, message, reason, kind):
        bot = self.bot
        bot.stop.set()
        bot.log(message)
        bot.record.end(message.split('. ')[0], 'Logging out.')
        bot.incident(reason, kind)
        if bot.relogger is None or bot.relogger.in_game:
            if self._train_in_bed(values):
                bot.record.ended['character'] = 'Training in bed.'
            elif bot.features.timed_logout() is False:
                bot.record.ended['character'] = 'Tibia still shows the game: check whether your character logged out.'
                bot.log('Logout: Tibia still shows the game after 2 minutes of trying')
                bot.incident(f'{reason}: logout did not leave the game', 'logout_failed')
            else:
                bot.record.ended['character'] = 'Logged out.'
        else:   # the logout keys would press Enter on the login screen and log in
            bot.record.ended['character'] = 'Your character was already logged out.'
            bot.log('Already out of the game: no logout keys needed')
        if bot.phase.sleep:
            bot.log('Waiting for the logout, then putting the Mac to sleep')
            try:
                bot.log(bot.features.sleep_computer())
            except Exception as exc:
                bot.report_error('ending', exc, bot.clock())

    def _train_in_bed(self, values):
        """Offline training in bed instead of Cmd+L, when chosen; False means use Cmd+L."""
        bot, bed = self.bot, region_tuple(values.get('bed_region'))
        if not bot.phase.bed:
            return False
        if not bed:
            bot.log('Bed: no bed selected; logging out without training')
            return False
        if bot.guard_game_focus and not bot.get_context().focused:
            bot.log('Bed: Tibia is not in front; logging out without training')
            return False
        try:
            if bot.features.bed_logout((bed[0] + bed[2] / 2, bed[1] + bed[3] / 2), bot.log):
                return True
        except Exception as exc:
            bot.report_error('ending', exc, bot.clock())
        bot.log('Bed: could not start offline training; logging out normally')
        bot.incident('Offline training in bed did not start; logged out with Cmd+L', 'bed_failed')
        return False
