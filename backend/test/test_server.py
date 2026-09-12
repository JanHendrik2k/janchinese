import io
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from unittest import mock

import server
from app_security import CaptchaRejected, CaptchaUnavailable, SESSION_COOKIE_NAME
from generator import CHARACTERS_FILE, WORDS_FILE


class TestServerApi(unittest.TestCase):
    def setUp(self):
        self.data_dir = tempfile.TemporaryDirectory()
        root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
        self.test_config = {
            'TESTING': True,
            'MAKEMEAHANZI_PATH': os.path.join(root_dir, 'makemeahanzi'),
            'CEDICT_PATH': os.path.join(root_dir, 'cedict'),
            'CWG_DATA_DIR': self.data_dir.name,
            'CWG_ERROR_LOG_FILE': os.path.join(self.data_dir.name, 'errors.log'),
            'CWG_SESSION_SECRET': 'test-session-secret',
            'CWG_CORS_ORIGINS': ['http://127.0.0.1:8000'],
            'CWG_SECURE_COOKIES': False,
            'CWG_COOKIE_SAMESITE': 'Lax',
            'CWG_WORKSHEET_TTL_SECONDS': 3600,
        }
        self.app = server.create_app(self.test_config)

    def tearDown(self):
        self.data_dir.cleanup()

    def test_generate_infos_returns_opaque_id_and_anonymous_cookie(self):
        client = self.app.test_client()

        response = client.post(
            '/generate_infos',
            json={'characters': '你好'},
            headers={'Origin': 'http://127.0.0.1:8000'}
        )

        self.assertEqual(201, response.status_code)
        payload = response.get_json()
        worksheet_id = payload['id']
        self.assertNotIn('/', worksheet_id)
        self.assertNotIn('\\', worksheet_id)
        self.assertEqual(2, len(payload['characters']))
        self.assertIn(SESSION_COOKIE_NAME + '=', response.headers['Set-Cookie'])
        self.assertIn('HttpOnly', response.headers['Set-Cookie'])
        self.assertIn('SameSite=Lax', response.headers['Set-Cookie'])
        self.assertEqual('true', response.headers['Access-Control-Allow-Credentials'])

    def test_generated_worksheet_is_bound_to_anonymous_session(self):
        first_client = self.app.test_client()
        second_client = self.app.test_client()

        response = first_client.post('/generate_infos', json={'characters': '你好'})
        worksheet_id = response.get_json()['id']

        unauthorized = second_client.get('/retrieve_sheet?id=' + worksheet_id)

        self.assertEqual(404, unauthorized.status_code)

    def test_generate_sheet_rejects_filesystem_paths_as_ids(self):
        client = self.app.test_client()

        response = client.post('/generate_sheet', json={
            'id': '/tmp/should-not-be-trusted',
            'guide': 'cross',
            'stroke_order_color': 'black',
            'title': 'Vocabulary'
        })

        self.assertEqual(404, response.status_code)

    def test_generate_sheet_and_retrieve_pdf_with_session_cookie(self):
        client = self.app.test_client()
        response = client.post('/generate_infos', json={'characters': '(你好)'})
        payload = response.get_json()
        self.assertEqual('nǐ hǎo', payload['words'][0]['pinyin'])
        self.assertEqual(0, payload['words'][0]['character_begin_index'])
        self.assertEqual(1, payload['words'][0]['character_end_index'])

        sheet_payload = {
            'id': payload['id'],
            'guide': 'cross',
            'stroke_order_color': 'black',
            'title': 'Vocabulary'
        }
        for index, info in enumerate(payload['characters']):
            sheet_payload['pinyin' + str(index)] = info['pinyin']
            sheet_payload['definition' + str(index)] = info['definition']
        for word_index, word in enumerate(payload['words']):
            sheet_payload['word' + str(word_index) + 'pinyin'] = 'edited pinyin'
            for definition_index, definition in enumerate(word['definition']):
                sheet_payload['word' + str(word_index) + 'definition' + str(definition_index)] = definition

        generated = client.post('/generate_sheet', json=sheet_payload)
        downloaded = client.get('/retrieve_sheet?id=' + payload['id'])

        self.assertEqual(200, generated.status_code)
        self.assertEqual(200, downloaded.status_code)
        self.assertEqual(b'%PDF', downloaded.data[:4])

        worksheet_dir = os.path.join(
            self.data_dir.name,
            'worksheets',
            payload['id']
        )
        with open(os.path.join(worksheet_dir, WORDS_FILE), encoding='utf8') as word_file:
            saved_word = json.loads(word_file.readline())
        self.assertEqual('edited pinyin', saved_word['pinyin'])

    def test_tracking_records_counts_without_vocabulary_text(self):
        client = self.app.test_client()

        response = client.post('/generate_infos', json={'characters': '你好'})

        self.assertEqual(201, response.status_code)
        connection = sqlite3.connect(os.path.join(self.data_dir.name, 'cwg.sqlite3'))
        try:
            row = connection.execute(
                "SELECT metadata_json FROM events WHERE event_type = 'infos_generated'"
            ).fetchone()
        finally:
            connection.close()

        self.assertNotEqual(None, row)
        metadata_json = row[0]
        self.assertIn('"characters": 2', metadata_json)
        self.assertNotIn('你好', metadata_json)

    def test_generated_count_persists_across_app_restart(self):
        self.app.config['CWG_STORE'].track_event(
            'sheet_generated',
            'test-session',
            None
        )

        restarted_app = server.create_app(self.test_config)
        response = restarted_app.test_client().get('/retrieve_count')

        self.assertEqual(200, response.status_code)
        self.assertEqual({'count': '1'}, response.get_json())

    def test_client_event_rate_limit_returns_429(self):
        client = self.app.test_client()

        with mock.patch.dict(server.RATE_LIMITS, {'client_event': ((2, 60), (20, 60))}):
            self.assertEqual(200, client.post('/client_event', json={'event': 'app_loaded'}).status_code)
            self.assertEqual(200, client.post('/client_event', json={'event': 'app_loaded'}).status_code)
            limited = client.post('/client_event', json={'event': 'app_loaded'})

        self.assertEqual(429, limited.status_code)
        self.assertIn('Retry-After', limited.headers)

    def test_worksheet_files_are_stored_server_side(self):
        client = self.app.test_client()

        response = client.post('/generate_infos', json={'characters': '你好'})
        worksheet_id = response.get_json()['id']
        worksheet_dir = os.path.join(self.data_dir.name, 'worksheets', worksheet_id)

        self.assertTrue(os.path.exists(os.path.join(worksheet_dir, CHARACTERS_FILE)))
        self.assertTrue(os.path.exists(os.path.join(worksheet_dir, WORDS_FILE)))

    def test_story_generation_fails_closed_without_captcha_configuration(self):
        client = self.app.test_client()

        with mock.patch('server.generate_reading_stories') as generate_stories:
            config_response = client.get('/story_captcha_config')
            story_response = client.post('/generate_reading_stories', json={
                'captchaToken': 'unverified-token'
            })

        self.assertEqual(503, config_response.status_code)
        self.assertEqual(503, story_response.status_code)
        self.assertIn('not configured', story_response.get_json()['error'])
        generate_stories.assert_not_called()

    def test_story_captcha_config_exposes_only_public_widget_settings(self):
        verifier = mock.Mock()
        self._configure_story_captcha(verifier)

        response = self.app.test_client().get('/story_captcha_config')

        self.assertEqual(200, response.status_code)
        self.assertEqual({
            'provider': 'turnstile',
            'siteKey': 'test-site-key',
            'action': server.STORY_CAPTCHA_ACTION
        }, response.get_json())
        self.assertNotIn('test-secret-key', response.get_data(as_text=True))

    def test_story_generation_rejects_failed_captcha_before_ai_call(self):
        verifier = mock.Mock()
        verifier.verify.side_effect = CaptchaRejected('invalid-input-response')
        self._configure_story_captcha(verifier)

        with mock.patch('server.generate_reading_stories') as generate_stories:
            response = self.app.test_client().post('/generate_reading_stories', json={
                'captchaToken': 'bad-token'
            })

        self.assertEqual(403, response.status_code)
        self.assertIn('verification failed', response.get_json()['error'].lower())
        generate_stories.assert_not_called()

    def test_story_generation_fails_closed_when_captcha_provider_is_unavailable(self):
        verifier = mock.Mock()
        verifier.verify.side_effect = CaptchaUnavailable('provider timeout')
        self._configure_story_captcha(verifier)

        with mock.patch('server.generate_reading_stories') as generate_stories:
            response = self.app.test_client().post('/generate_reading_stories', json={
                'captchaToken': 'token'
            })

        self.assertEqual(503, response.status_code)
        self.assertIn('temporarily unavailable', response.get_json()['error'])
        generate_stories.assert_not_called()

    def test_story_generation_verifies_captcha_before_ai_and_drops_token(self):
        verifier = mock.Mock()
        self._configure_story_captcha(verifier)
        story_result = {'stories': [{'title': 'A protected story'}]}
        payload = {
            'characters': [
                {'character': '你', 'pinyin': 'nǐ', 'definition': 'you'}
            ],
            'words': [],
            'storyLengths': ['short'],
            'level': 'uploaded',
            'includePinyin': True,
            'includeGlossary': True,
            'includeTranslation': False,
            'captchaToken': 'valid-token'
        }

        client = self.app.test_client()
        with mock.patch('server.generate_reading_stories', return_value=story_result) as generate_stories:
            response = client.post(
                '/generate_reading_stories',
                json=payload,
                headers={'CF-Connecting-IP': '203.0.113.9'}
            )

        self.assertEqual(202, response.status_code)
        queued = response.get_json()
        self.assertEqual('queued', queued['status'])
        self.assertEqual(1, queued['storyCount'])
        job_response = client.get('/reading_story_jobs/' + queued['jobId'])
        self.assertEqual(200, job_response.status_code)
        job = job_response.get_json()
        self.assertEqual('completed', job['status'])
        self.assertEqual('A protected story', job['stories'][0]['title'])
        self.assertEqual(1, job['stories'][0]['story_index'])
        verifier.verify.assert_called_once_with('valid-token', '203.0.113.9')
        safe_args = generate_stories.call_args.args[0]
        self.assertNotIn('captchaToken', safe_args)
        self.assertEqual('你', safe_args['characters'][0]['character'])

    def test_story_generation_preserves_word_character_ranges(self):
        verifier = mock.Mock()
        self._configure_story_captcha(verifier)
        payload = {
            'characters': [
                {'character': '姓', 'pinyin': 'xìng', 'definition': 'surname'},
                {'character': '名', 'pinyin': 'míng', 'definition': 'name'}
            ],
            'words': [{
                'characters': '姓名',
                'pinyin': 'xìng míng',
                'definition': ['full name'],
                'character_begin_index': 0,
                'character_end_index': 1
            }],
            'vocabularyTerms': ['姓名'],
            'storyLengths': ['short'],
            'captchaToken': 'valid-token'
        }

        with mock.patch('server.generate_reading_stories', return_value={'stories': []}) as generate_stories:
            response = self.app.test_client().post('/generate_reading_stories', json=payload)

        self.assertEqual(202, response.status_code)
        safe_word = generate_stories.call_args.args[0]['words'][0]
        self.assertEqual(0, safe_word['character_begin_index'])
        self.assertEqual(1, safe_word['character_end_index'])
        self.assertEqual(['姓名'], generate_stories.call_args.args[0]['vocabularyTerms'])

    def test_story_job_keeps_successes_when_another_story_fails(self):
        verifier = mock.Mock()
        self._configure_story_captcha(verifier)
        ready_story = {
            'title': 'Ready Story',
            'segments': [{'text': '狗在家。', 'bold': True, 'vocab': '狗'}],
            'used_vocab': ['狗'],
            'missing_vocab': [],
            'quality_warnings': []
        }

        def generate_stories(request_args, cedict_path, allow_partial=False, on_story_result=None):
            self.assertTrue(allow_partial)
            on_story_result(1, ready_story, None)
            on_story_result(2, None, 'Story 2 failed its quality checks')
            return {
                'stories': [ready_story],
                'failures': [{
                    'story_index': 2,
                    'error': 'Story 2 failed its quality checks'
                }]
            }

        client = self.app.test_client()
        with mock.patch('server.generate_reading_stories', side_effect=generate_stories):
            queued_response = client.post('/generate_reading_stories', json={
                'characters': [
                    {'character': '狗', 'pinyin': 'gǒu', 'definition': 'dog'},
                    {'character': '貓', 'pinyin': 'māo', 'definition': 'cat'}
                ],
                'words': [],
                'storyLengths': ['short', 'short'],
                'captchaToken': 'valid-token'
            })

        self.assertEqual(202, queued_response.status_code)
        job_id = queued_response.get_json()['jobId']
        job_response = client.get('/reading_story_jobs/' + job_id)
        job = job_response.get_json()

        self.assertEqual(200, job_response.status_code)
        self.assertEqual('partial', job['status'])
        self.assertEqual(2, job['completedCount'])
        self.assertEqual(1, job['stories'][0]['story_index'])
        self.assertEqual(2, job['failures'][0]['story_index'])
        self.assertEqual([], job['pendingStoryIndexes'])
        self.assertEqual(
            404,
            self.app.test_client().get('/reading_story_jobs/' + job_id).status_code
        )

    def _configure_story_captcha(self, verifier):
        self.app.config.update({
            'TURNSTILE_SITE_KEY': 'test-site-key',
            'TURNSTILE_SECRET_KEY': 'test-secret-key',
            'CWG_TURNSTILE_VERIFIER': verifier,
            'CWG_TRUST_PROXY_HEADERS': True
        })

    def test_anki_export_speaks_simplified_hanzi_for_traditional_cards(self):
        client = self.app.test_client()

        response = client.post('/generate_anki_apkg', json={
            'title': 'Traditional vocabulary',
            'characters': [
                {'character': '不', 'pinyin': 'bù', 'definition': 'not'},
                {'character': '錯', 'pinyin': 'cuò', 'definition': 'wrong'},
            ],
            'words': [
                {'characters': '不錯', 'pinyin': 'bù cuò', 'definition': ['not bad']},
            ],
        })

        self.assertEqual(200, response.status_code)
        with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
            collection_bytes = archive.read('collection.anki2')
        with tempfile.NamedTemporaryFile(suffix='.anki2', delete=False) as collection:
            collection.write(collection_bytes)
            collection_path = collection.name
        try:
            connection = sqlite3.connect(collection_path)
            try:
                fields = connection.execute(
                    "SELECT flds FROM notes WHERE flds LIKE '不錯%'"
                ).fetchone()[0].split('\x1f')
            finally:
                connection.close()
        finally:
            os.remove(collection_path)

        self.assertEqual('不錯', fields[0])
        self.assertEqual('bù cuò', fields[1])
        self.assertEqual('不错', fields[6])


if __name__ == '__main__':
    unittest.main()
