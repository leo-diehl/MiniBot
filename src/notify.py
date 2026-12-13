"""Send a notification to your phone, through Pushover (pushover.net).

The only file that knows the service: another one needs the same send() and Notice.
What leaves the Mac is the text of the block, as you wrote it, and nothing else.

The two keys are saved once, by you, in the Keychain:
    security add-generic-password -U -s "MiniBot Pushover" -a user -w
    security add-generic-password -U -s "MiniBot Pushover" -a token -w
They are never written to setup.json or any log, so no error that may hold an
address is logged: the address of a receipt has the token in it.

An urgent one is repeated by Pushover, also when this Mac is gone by then, until
you confirm it, it is called off with over(), or EXPIRE seconds have passed.
"""

import json
import subprocess
import threading
import time
from urllib import error, parse, request

from src.session_log import write_session_log

API = 'https://api.pushover.net/1/'
KEYCHAIN_SERVICE = 'MiniBot Pushover'
REPEAT, EXPIRE = 30, 600        # seconds; 30 is the least Pushover takes
TEST_EXPIRE = 120
TRIES_AFTER = (0, 5, 15, 40)    # seconds to wait before each try
ASK_SECONDS = 10                # between two looks whether you confirmed it; 5 is the least
LOOK_AGAIN = 3                  # keys that are missing: you may be saving them right now
LONGEST = 200

_keys, _keys_at = None, float('-inf')


class NotSent(Exception):
    """Its text is for the user. `final`: another try would fail too."""

    def __init__(self, text, final=False):
        super().__init__(text)
        self.final = final


def _saved(account):
    try:
        result = subprocess.run(['security', 'find-generic-password', '-s', KEYCHAIN_SERVICE, '-a', account, '-w'],
                                capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


def keys(again=False):
    """{'user', 'token'}, or None when one of them is not saved."""
    global _keys, _keys_at
    if again or _keys is None and time.monotonic() - _keys_at >= LOOK_AGAIN:
        found = {account: _saved(account) for account in ('user', 'token')}
        _keys, _keys_at = found if all(found.values()) else None, time.monotonic()
    return _keys


def _ask(path, data=None):
    """The answer of Pushover. The one place that uses the network."""
    body = parse.urlencode(data).encode() if data is not None else None
    try:
        with request.urlopen(request.Request(API + path, body), timeout=10) as answer:
            return json.load(answer)
    except error.HTTPError as exc:
        try:
            said = ', '.join(json.load(exc)['errors'])
        except Exception:
            said = f'error {exc.code}'
        raise NotSent(f'Pushover refused it: {said}', final=400 <= exc.code < 500 and exc.code != 429) from None
    except Exception:
        raise NotSent('Pushover could not be reached. Is this Mac online?') from None


class Notice:
    """One notification. `state`: 'sending', 'sent', 'seen' (you confirmed it) or 'failed', and then `why`."""

    def __init__(self, text, urgent, expire=EXPIRE):
        self.text, self.urgent, self.expire = text[:LONGEST], urgent, expire
        self.state, self.why = 'sending', None
        self._receipt, self._over = None, threading.Event()

    def over(self):
        """There is no more need for it: stop repeating."""
        self._over.set()

    def send(self):
        """One try. NotSent when it failed."""
        found = keys()
        if found is None:
            raise NotSent('The Pushover keys are not in the Keychain', final=True)
        urgent = {'priority': 2, 'retry': REPEAT, 'expire': self.expire} if self.urgent else {}
        self._receipt = _ask('messages.json', {**found, 'message': self.text, **urgent}).get('receipt')
        self.state = 'sent'

    def deliver(self):
        """Until it is sent, and an urgent one until it is confirmed or called off. Takes minutes: on its own thread."""
        for wait in TRIES_AFTER:
            if self._over.wait(wait):
                return                          # over before it was sent
            try:
                self.send()
                break
            except NotSent as exc:
                self.why = str(exc)
                if exc.final:
                    break
        if self.state != 'sent':
            self.state = 'failed'
            write_session_log(f'Notification not sent: {self.why}')
            return
        if self._receipt:
            self.follow()

    def follow(self):
        until = time.monotonic() + self.expire
        token = (keys() or {}).get('token')
        while time.monotonic() < until:
            over = self._over.wait(ASK_SECONDS)
            try:
                if over:
                    _ask(f'receipts/{self._receipt}/cancel.json', {'token': token})
                    return
                if _ask(f'receipts/{self._receipt}.json?' + parse.urlencode({'token': token})).get('acknowledged'):
                    self.state = 'seen'
                    return
            except NotSent:
                if over:
                    time.sleep(ASK_SECONDS)     # try to call it off again


def send(text, urgent):
    """Send it in the background. Returns its Notice."""
    notice = Notice(text, urgent)
    threading.Thread(target=notice.deliver, name='notify', daemon=True).start()
    return notice


def send_test(text, urgent):
    """Send it now, and wait for the answer. NotSent when it failed."""
    keys(again=True)
    notice = Notice(text, urgent, TEST_EXPIRE)
    notice.send()
    return notice
