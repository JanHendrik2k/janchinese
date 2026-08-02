import json
import unittest
import urllib.parse
from unittest import mock

from app_security import CaptchaRejected, CaptchaUnavailable, TurnstileVerifier


class FakeHttpResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self, limit):
        return self.payload


class TestTurnstileVerifier(unittest.TestCase):
    def setUp(self):
        self.verifier = TurnstileVerifier(
            'server-secret',
            'generate_reading_stories',
            ['worksheets.example'],
            timeout_seconds=3
        )

    def test_verify_posts_token_and_checks_action_and_hostname(self):
        response = json.dumps({
            'success': True,
            'action': 'generate_reading_stories',
            'hostname': 'worksheets.example'
        }).encode('utf-8')

        with mock.patch(
            'app_security.urllib.request.urlopen',
            return_value=FakeHttpResponse(response)
        ) as urlopen:
            result = self.verifier.verify('captcha-token', '203.0.113.4')

        self.assertTrue(result['success'])
        verification_request = urlopen.call_args.args[0]
        form_values = urllib.parse.parse_qs(verification_request.data.decode('utf-8'))
        self.assertEqual(['server-secret'], form_values['secret'])
        self.assertEqual(['captcha-token'], form_values['response'])
        self.assertEqual(['203.0.113.4'], form_values['remoteip'])
        self.assertEqual(3, urlopen.call_args.kwargs['timeout'])

    def test_verify_rejects_failed_tokens_without_exposing_token(self):
        response = json.dumps({
            'success': False,
            'error-codes': ['timeout-or-duplicate']
        }).encode('utf-8')

        with mock.patch(
            'app_security.urllib.request.urlopen',
            return_value=FakeHttpResponse(response)
        ):
            with self.assertRaises(CaptchaRejected) as raised:
                self.verifier.verify('sensitive-token')

        self.assertEqual('timeout-or-duplicate', raised.exception.reason)
        self.assertNotIn('sensitive-token', str(raised.exception))

    def test_verify_rejects_wrong_action_or_hostname(self):
        wrong_action = json.dumps({
            'success': True,
            'action': 'different_action',
            'hostname': 'worksheets.example'
        }).encode('utf-8')
        wrong_hostname = json.dumps({
            'success': True,
            'action': 'generate_reading_stories',
            'hostname': 'attacker.example'
        }).encode('utf-8')

        with mock.patch(
            'app_security.urllib.request.urlopen',
            return_value=FakeHttpResponse(wrong_action)
        ):
            with self.assertRaises(CaptchaRejected) as action_error:
                self.verifier.verify('captcha-token')

        with mock.patch(
            'app_security.urllib.request.urlopen',
            return_value=FakeHttpResponse(wrong_hostname)
        ):
            with self.assertRaises(CaptchaRejected) as hostname_error:
                self.verifier.verify('captcha-token')

        self.assertEqual('action-mismatch', action_error.exception.reason)
        self.assertEqual('hostname-mismatch', hostname_error.exception.reason)

    def test_verify_fails_closed_when_provider_response_is_invalid(self):
        with mock.patch(
            'app_security.urllib.request.urlopen',
            return_value=FakeHttpResponse(b'not-json')
        ):
            with self.assertRaises(CaptchaUnavailable):
                self.verifier.verify('captcha-token')

    def test_verify_rejects_missing_or_oversized_tokens_without_network(self):
        with mock.patch('app_security.urllib.request.urlopen') as urlopen:
            with self.assertRaises(CaptchaRejected):
                self.verifier.verify(None)
            with self.assertRaises(CaptchaRejected):
                self.verifier.verify('x' * 2049)

        urlopen.assert_not_called()


if __name__ == '__main__':
    unittest.main()
