import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from threading import Lock


SESSION_COOKIE_NAME = 'cwg_session'
SESSION_MAX_AGE_SECONDS = 180 * 24 * 60 * 60


class AnonymousSessionManager:
    def __init__(self, secret):
        self.secret = secret.encode('utf-8')

    def get_session_id(self, cookie_value):
        if cookie_value == None or '.' not in cookie_value:
            return self.create_session_id(), True

        session_id, signature = cookie_value.rsplit('.', 1)
        if not _valid_token(session_id):
            return self.create_session_id(), True

        expected = self._signature(session_id)
        if not hmac.compare_digest(signature, expected):
            return self.create_session_id(), True

        return session_id, False

    def create_session_id(self):
        return secrets.token_urlsafe(24)

    def cookie_value(self, session_id):
        return session_id + '.' + self._signature(session_id)

    def _signature(self, session_id):
        digest = hmac.new(
            self.secret,
            session_id.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return digest


class RateLimitExceeded(Exception):
    def __init__(self, retry_after):
        self.retry_after = retry_after


class SlidingWindowRateLimiter:
    def __init__(self):
        self.lock = Lock()
        self.hits = defaultdict(deque)

    def check(self, key, limit, window_seconds):
        now = time.time()
        cutoff = now - window_seconds
        with self.lock:
            values = self.hits[key]
            while len(values) > 0 and values[0] <= cutoff:
                values.popleft()

            if len(values) >= limit:
                retry_after = max(1, int(window_seconds - (now - values[0])) + 1)
                raise RateLimitExceeded(retry_after)

            values.append(now)


def _valid_token(value):
    if len(value) < 24 or len(value) > 96:
        return False
    for character in value:
        if not (character.isalnum() or character in '-_'):
            return False
    return True
