import hashlib
import hmac
import json
import secrets
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from threading import Lock

import certifi


SESSION_COOKIE_NAME = 'cwg_session'
SESSION_MAX_AGE_SECONDS = 180 * 24 * 60 * 60
TURNSTILE_SITEVERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'
MAX_TURNSTILE_TOKEN_LENGTH = 2048
MAX_TURNSTILE_RESPONSE_BYTES = 64 * 1024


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


class CaptchaRejected(Exception):
    def __init__(self, reason='rejected'):
        self.reason = reason


class CaptchaUnavailable(Exception):
    pass


class TurnstileVerifier:
    def __init__(
        self,
        secret_key,
        expected_action,
        expected_hostnames=None,
        timeout_seconds=10,
        siteverify_url=TURNSTILE_SITEVERIFY_URL
    ):
        self.secret_key = secret_key
        self.expected_action = expected_action
        self.expected_hostnames = set(expected_hostnames or [])
        self.timeout_seconds = timeout_seconds
        self.siteverify_url = siteverify_url

    def verify(self, token, remote_ip=None):
        if not isinstance(token, str) or len(token) == 0:
            raise CaptchaRejected('missing-input-response')
        if len(token) > MAX_TURNSTILE_TOKEN_LENGTH:
            raise CaptchaRejected('invalid-input-response')

        form_values = {
            'secret': self.secret_key,
            'response': token
        }
        if remote_ip:
            form_values['remoteip'] = remote_ip

        encoded = urllib.parse.urlencode(form_values).encode('utf-8')
        verification_request = urllib.request.Request(
            self.siteverify_url,
            data=encoded,
            headers={
                'Accept': 'application/json',
                'Content-Type': 'application/x-www-form-urlencoded',
                'User-Agent': 'cwg-turnstile-verifier/1.0'
            },
            method='POST'
        )

        try:
            context = ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(
                verification_request,
                timeout=self.timeout_seconds,
                context=context
            ) as response:
                raw_response = response.read(MAX_TURNSTILE_RESPONSE_BYTES + 1)
            if len(raw_response) > MAX_TURNSTILE_RESPONSE_BYTES:
                raise CaptchaUnavailable('Turnstile returned an oversized response')
            result = json.loads(raw_response.decode('utf-8'))
        except CaptchaUnavailable:
            raise
        except (OSError, socket.timeout, UnicodeDecodeError, json.JSONDecodeError,
                urllib.error.URLError) as error:
            raise CaptchaUnavailable('Turnstile validation request failed') from error

        if not isinstance(result, dict):
            raise CaptchaUnavailable('Turnstile returned an invalid response')
        if result.get('success') is not True:
            raise CaptchaRejected(_turnstile_rejection_reason(result))
        if result.get('action') != self.expected_action:
            raise CaptchaRejected('action-mismatch')
        if self.expected_hostnames and result.get('hostname') not in self.expected_hostnames:
            raise CaptchaRejected('hostname-mismatch')

        return result


def _valid_token(value):
    if len(value) < 24 or len(value) > 96:
        return False
    for character in value:
        if not (character.isalnum() or character in '-_'):
            return False
    return True


def _turnstile_rejection_reason(result):
    error_codes = result.get('error-codes')
    if not isinstance(error_codes, list) or len(error_codes) == 0:
        return 'rejected'
    reason = error_codes[0]
    if not isinstance(reason, str) or len(reason) > 80:
        return 'rejected'
    return reason
