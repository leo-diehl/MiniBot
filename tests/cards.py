"""The settings of older versions, as a short way to write down a routine in a test."""

from src.routine import active_flow, carry_over


def flow_from_cards(values, switched_on):
    return active_flow(carry_over(values), switched_on)


class Cards(dict):
    """Settings whose routine follows them, so a test can change "rune_soul_minimum" in the middle of a session."""

    def __getitem__(self, key):
        if key != 'routine' or self.get('routine') is not None:
            return super().__getitem__(key)
        source = repr(sorted((k, v) for k, v in self.items() if k != 'routine'))
        if getattr(self, '_source', None) != source:
            self._source, self._routine = source, carry_over(self)
        return self._routine
