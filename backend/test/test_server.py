import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

import server
from app_security import SESSION_COOKIE_NAME
from generator import CHARACTERS_FILE, WORDS_FILE


class TestServerApi(unittest.TestCase):
    def setUp(self):
        self.data_dir = tempfile.TemporaryDirectory()
        root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
        self.app = server.create_app({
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
        })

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
            for definition_index, definition in enumerate(word['definition']):
                sheet_payload['word' + str(word_index) + 'definition' + str(definition_index)] = definition

        generated = client.post('/generate_sheet', json=sheet_payload)
        downloaded = client.get('/retrieve_sheet?id=' + payload['id'])

        self.assertEqual(200, generated.status_code)
        self.assertEqual(200, downloaded.status_code)
        self.assertEqual(b'%PDF', downloaded.data[:4])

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


if __name__ == '__main__':
    unittest.main()
