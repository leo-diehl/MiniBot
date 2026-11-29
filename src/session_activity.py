"""Small, interruptible turn/text actions sharing the bot's input scheduler."""

import math
import random
import time

import pyautogui

from src.activity_messages import validate_messages


class SessionActivity:
    def __init__(self, log, clock=time.monotonic, rng=random, controls=pyautogui):
        self.log, self.clock, self.rng, self.controls = log, clock, rng, controls
        self.due = {}
        self.config = {}
        self.active = None
        self.last_message = None
        self.messages = []
        self.detail = {}
        self.waiting_for_draft = False

    @property
    def input_pending(self):
        return self.active is not None

    def _schedule(self, feature, now):
        low, high, *_ = self.config[feature]
        self.due[feature] = now + self.rng.uniform(low * 60, (high or low) * 60)

    def sync(self, values, enabled, now):
        for feature in ('dance', 'chat'):
            if feature not in enabled:
                if self.active and self.active['kind'] == feature:
                    self.cancel('Activity disabled or needs setup')
                self.config.pop(feature, None)
                self.due.pop(feature, None)
                self.detail.pop(feature, None)
                continue
            signature = (values[f'{feature}_interval'], values[f'{feature}_interval_max'])
            if feature == 'chat':
                signature += (tuple(values['chat_messages']),)
            if self.config.get(feature) != signature:
                if self.active and self.active['kind'] == feature:
                    self.cancel('Activity settings changed')
                self.config[feature] = signature
                if feature == 'chat':
                    self.messages = validate_messages(values['chat_messages'])
                self._schedule(feature, now)
                self.detail.pop(feature, None)

    @staticmethod
    def blocked(context, now, chat=False):
        if context is None or now - context.observed_at > 1 or now < context.observed_at:
            return 'Waiting for fresh game context'
        if not context.focused:
            return 'Waiting for Tibia to be focused'
        if not context.input_monitoring:
            return context.detail or 'Waiting for input monitoring'
        if now - context.last_user_input < 5:
            return 'Waiting until you have been idle for 5 seconds'
        if not context.turn_ready or not context.activity_ready:
            return 'Waiting for the game; close other fields or dialogs'
        if chat and not context.chat_ready:
            return 'Turn Chat On and focus its empty input'
        if context.chat_draft:
            return 'Waiting for an empty chat input'
        return None

    def cancel(self, reason):
        if self.active is None:
            return
        feature = self.active['kind']
        drafted = feature == 'chat' and bool(self.active['typed'])
        self.waiting_for_draft = self.waiting_for_draft or drafted
        message = reason + ('; partial message left unsent' if drafted else '')
        self.log(f'Activity: {message}')
        self.detail[feature] = message
        self.active = None
        if feature in self.config:
            self._schedule(feature, self.clock())

    def _finish(self, now):
        feature = self.active['kind']
        self.active = None
        self.detail.pop(feature, None)
        self._schedule(feature, now)

    def step(self, context, now=None):
        now = self.clock() if now is None else now
        if self.waiting_for_draft:
            if self.blocked(context, now, chat=True) is None:
                self.waiting_for_draft = False
                self.detail.pop('chat', None)
            return False
        if self.active is None:
            due = [feature for feature in ('dance', 'chat') if now >= self.due.get(feature, float('inf'))]
            for feature in sorted(due, key=lambda name: self.due[name]):
                reason = self.blocked(context, now, chat=feature == 'chat')
                if reason:
                    self.detail[feature] = reason
                    continue
                if feature == 'dance':
                    count = self.rng.randint(1, 4)
                    directions = []
                    for _ in range(count):
                        directions.append(self.rng.choice([direction for direction in ('left','up','right','down')
                                                           if not directions or direction != directions[-1]]))
                    self.active = dict(kind=feature, directions=directions, index=0, next_at=now,
                                       user_input=context.last_user_input)
                else:
                    choices = [message for message in self.messages if message != self.last_message] or self.messages
                    if not choices:
                        self.detail[feature] = 'Add at least one message'
                        continue
                    message = self.rng.choice(choices)
                    self.active = dict(kind=feature, message=message, payload='#s ' + message,
                                       typed='', next_at=now, last_progress=now,
                                       user_input=context.last_user_input)
                break
        if self.active is None:
            return False
        action = self.active
        # Check the same context before every keystroke. Never clear a user's draft.
        reason = self.blocked(context, now, chat=action['kind'] == 'chat')
        if action['kind'] == 'chat' and context is not None and context.chat_draft:
            # Our own partially typed text is expected; all other guards still apply.
            from dataclasses import replace
            reason = self.blocked(replace(context, chat_draft=''), now, chat=True)
        if reason or context.last_user_input != action['user_input']:
            if (action['kind'] == 'chat' and context is not None and context.focused
                    and 0 <= now - context.observed_at <= 1 and context.input_monitoring
                    and context.last_user_input == action['user_input']
                    and now - context.last_user_input >= 5
                    and (not context.turn_ready or not context.chat_ready or not context.activity_ready)
                    and now - action['last_progress'] < 2):
                # Native AX lookups intermittently return no window/field. Wait
                # without typing rather than abandoning the very first character.
                return False
            self.cancel(reason or 'User input interrupted activity')
            return False
        if now < action['next_at']:
            return False
        try:
            if action['kind'] == 'dance':
                direction = action['directions'][action['index']]
                self.controls.keyDown('command')
                try:
                    self.controls.press(direction)
                finally:
                    self.controls.keyUp('command')
                action['index'] += 1
                if action['index'] == len(action['directions']):
                    self.log('Activity: Cmd+arrow turns (' + ', '.join(action['directions']) + ')')
                    self._finish(self.clock())
                else:
                    action['next_at'] = self.clock() + self.rng.uniform(0.15, 0.4)
                return True
            if context.chat_draft != action['typed']:
                if action['typed'].startswith(context.chat_draft) and now - action['last_progress'] < 2:
                    return False  # Accessibility text can lag the preceding key.
                self.cancel('Chat input changed or could not be confirmed')
                return False
            if action['typed'] == action['payload']:
                # Revalidate immediately before Enter, including the explicit Local prefix.
                if action['message'] not in validate_messages(self.messages):
                    self.cancel('Message list changed')
                    return False
                self.controls.press('enter')
                self.last_message = action['message']
                self.log(f"Activity: submitted Local Chat text: {action['message']}")
                self._finish(self.clock())
            else:
                letter = action['payload'][len(action['typed'])]
                self.controls.write(letter)
                action['typed'] += letter
                action['last_progress'] = self.clock()
                action['next_at'] = self.clock() + self.rng.uniform(0.04, 0.09)
            return True
        except Exception:
            self.cancel('Activity input failed')
            raise

    def status(self, now=None):
        now = self.clock() if now is None else now
        result = {}
        result['activity_draft_pending'] = self.waiting_for_draft
        for feature in ('dance', 'chat'):
            if self.waiting_for_draft and feature == 'chat':
                result[feature] = 'Unsent draft: text and turns paused; function hotkeys continue'
            elif self.waiting_for_draft and feature == 'dance':
                result[feature] = 'Paused until the chat draft is clear'
            elif self.active and self.active['kind'] == feature:
                result[feature] = ('Turning character' if feature == 'dance' else 'Preparing Local Chat message')
            elif feature in self.detail:
                result[feature] = self.detail[feature]
            elif feature in self.due:
                seconds = max(0, math.ceil(self.due[feature] - now))
                result[feature] = f"Next {'turn' if feature == 'dance' else 'message'} in {seconds//60}m {seconds%60:02d}s"
            else:
                result[feature] = 'Disabled'
        return result
