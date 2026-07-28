import json
import os
import urllib.error
import unittest
from unittest import mock

from exceptions import GenException
from story_ai import generate_reading_stories


class FakeResponse:
    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps({
            'candidates': [{
                'content': {
                    'parts': [{
                        'text': json.dumps({
                            'stories': [{
                                'title': 'At the Park',
                                'segments': [
                                    {'text': '小明的 ', 'bold': False, 'vocab': ''},
                                    {'text': '名字', 'bold': True, 'vocab': '名字'},
                                    {'text': ' 很好聽。', 'bold': False, 'vocab': ''}
                                ],
                                'used_vocab': ['名字'],
                                'pinyin': '名字: ming zi',
                                'translation': 'Xiao Ming has a nice name.',
                                'glossary': [{
                                    'term': '名字',
                                    'pinyin': 'ming zi',
                                    'definition': 'name'
                                }]
                            }]
                        })
                    }]
                },
                'finishReason': 'STOP'
            }]
        }).encode('utf-8')


class QuotaErrorResponse:
    def close(self):
        pass

    def read(self):
        return json.dumps({
            'error': {
                'message': 'Quota exceeded for quota metric.',
                'status': 'RESOURCE_EXHAUSTED',
                'code': 429
            }
        }).encode('utf-8')


class FencedJsonResponse:
    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        story_json = json.dumps({
            'stories': [{
                'title': 'Dog',
                'segments': [{'text': '狗很好。', 'bold': True, 'vocab': '狗'}],
                'used_vocab': ['狗'],
                'pinyin': '',
                'translation': '',
                'glossary': []
            }]
        })
        return json.dumps({
            'candidates': [{
                'content': {
                    'parts': [{'text': '```json\n' + story_json + '\n```'}]
                },
                'finishReason': 'STOP'
            }]
        }).encode('utf-8')


class ChineseTitleResponse:
    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps({
            'candidates': [{
                'content': {
                    'parts': [{
                        'text': json.dumps({
                            'stories': [{
                                'title': '今天不錯',
                                'segments': [{'text': '今天不錯。', 'bold': True, 'vocab': '不錯'}],
                                'used_vocab': ['不錯'],
                                'pinyin': '',
                                'translation': '',
                                'glossary': []
                            }]
                        })
                    }]
                },
                'finishReason': 'STOP'
            }]
        }).encode('utf-8')


class TooManyStoriesResponse:
    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        stories = []
        for index in range(5):
            stories.append({
                'title': 'Story ' + str(index + 1),
                'segments': [{'text': '狗很好。', 'bold': True, 'vocab': '狗'}],
                'used_vocab': ['狗'],
                'pinyin': '',
                'translation': '',
                'glossary': []
            })
        return json.dumps({
            'candidates': [{
                'content': {
                    'parts': [{'text': json.dumps({'stories': stories})}]
                },
                'finishReason': 'STOP'
            }]
        }).encode('utf-8')


class TruncatedJsonResponse:
    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps({
            'candidates': [{
                'content': {
                    'parts': [{'text': '{"stories": [{"title": "狗"'}]
                },
                'finishReason': 'MAX_TOKENS'
            }]
        }).encode('utf-8')


class TestStoryAi(unittest.TestCase):
    def test_generate_reading_stories_requires_api_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(GenException) as caught:
                generate_reading_stories({})
        self.assertIn('GEMINI_API_KEY is not configured', str(caught.exception))

    def test_generate_reading_stories_posts_structured_request(self):
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                result = generate_reading_stories({
                    'count': 1,
                    'length': 'short',
                    'level': 'uploaded',
                    'includePinyin': True,
                    'includeGlossary': True,
                    'includeTranslation': True,
                    'characters': [
                        {'character': '打', 'pinyin': 'da3', 'definition': 'hit'},
                        {'character': '篮', 'pinyin': 'lan2', 'definition': 'basket'},
                        {'character': '球', 'pinyin': 'qiu2', 'definition': 'ball'},
                        {'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'},
                        {'character': '工', 'pinyin': 'gong1', 'definition': 'work'},
                        {'character': '作', 'pinyin': 'zuo4', 'definition': 'do'},
                        {'character': '朋', 'pinyin': 'peng2', 'definition': 'friend'},
                        {'character': '友', 'pinyin': 'you3', 'definition': 'friend'},
                        {'character': '公', 'pinyin': 'gong1', 'definition': 'public'},
                        {'character': '園', 'pinyin': 'yuan2', 'definition': 'garden'},
                        {'character': '高', 'pinyin': 'gao1', 'definition': 'tall'},
                        {'character': '興', 'pinyin': 'xing4', 'definition': 'happy'}
                    ],
                    'words': [
                        {'characters': '打篮球', 'definition': ['play basketball']},
                        {'characters': '工作', 'definition': ['work']},
                        {'characters': '朋友', 'definition': ['friend']},
                        {'characters': '公園', 'definition': ['park']},
                        {'characters': '高興', 'definition': ['happy']}
                    ]
                })

        self.assertEqual('At the Park', result['stories'][0]['title'])
        self.assertEqual('Xiao Ming has a nice name.', result['stories'][0]['translation'])
        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])
        self.assertIn('/models/gemini-3.1-flash-lite:generateContent', request.full_url)
        self.assertEqual('application/json', body['generationConfig']['responseMimeType'])
        self.assertEqual('object', body['generationConfig']['responseJsonSchema']['type'])
        self.assertGreater(body['generationConfig']['maxOutputTokens'], 2600)
        self.assertIn('translation', body['generationConfig']['responseJsonSchema']['properties']['stories']['items']['properties'])
        self.assertEqual(True, request_input['include_translation'])
        self.assertEqual(10, request_input['vocabulary_budget_characters'])
        self.assertEqual(9, request_input['selected_vocabulary_characters'])
        self.assertEqual(['打篮球', '工作', '朋友', '公園'], request_input['required_vocab_terms'])
        self.assertEqual(1, request_input['story_count'])
        self.assertEqual(['打篮球', '工作', '朋友', '公園'], request_input['story_vocab_groups'][0]['required_vocab_terms'])
        self.assertEqual(['short'], request_input['story_lengths'])
        self.assertEqual('short', request_input['story_vocab_groups'][0]['length'])
        self.assertEqual(['打篮球', '工作', '朋友', '公園'], [word['characters'] for word in request_input['words']])
        self.assertNotIn('高興', [word['characters'] for word in request_input['words']])
        self.assertEqual('uploaded', request_input['level_policy']['mode'])
        self.assertGreater(len(request_input['function_word_bank']), 0)
        self.assertGreater(len(request_input['easy_extra_word_bank']), 0)
        self.assertIn('short English only', body['systemInstruction']['parts'][0]['text'])
        self.assertIn('systemInstruction', body)
        self.assertIn('contents', body)
        self.assertEqual('test-key', request.headers['X-goog-api-key'])

    def test_generate_reading_stories_maps_quota_error(self):
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', side_effect=urllib.error.HTTPError(
                url='https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent',
                code=429,
                msg='Too Many Requests',
                hdrs=None,
                fp=QuotaErrorResponse()
            )):
                with self.assertRaises(GenException) as caught:
                    generate_reading_stories({
                        'count': 1,
                        'length': 'short',
                        'level': 'uploaded',
                        'includePinyin': True,
                        'includeGlossary': True,
                        'includeTranslation': False,
                        'characters': [],
                        'words': []
                    })

        self.assertIn('Gemini API quota or rate limit is exhausted', str(caught.exception))

    def test_generate_reading_stories_uses_legacy_length_vocabulary_budget(self):
        characters = [
            {'character': chr(0x4e00 + index), 'pinyin': 'pinyin', 'definition': 'definition'}
            for index in range(100)
        ]

        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                generate_reading_stories({
                    'count': 1,
                    'length': 'long',
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': characters,
                    'words': []
                })

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])

        self.assertEqual('long', request_input['length'])
        self.assertEqual(50, request_input['vocabulary_budget_characters'])
        self.assertEqual(50, request_input['selected_vocabulary_characters'])
        self.assertEqual(1, request_input['story_count'])
        self.assertEqual(50, request_input['story_vocab_groups'][0]['vocabulary_characters'])
        self.assertEqual(50, len(request_input['characters']))
        self.assertGreaterEqual(body['generationConfig']['maxOutputTokens'], 2600)

    def test_generate_reading_stories_accepts_mixed_story_lengths(self):
        characters = [
            {'character': chr(0x4e00 + index), 'pinyin': 'pinyin', 'definition': 'definition'}
            for index in range(30)
        ]

        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                generate_reading_stories({
                    'storyLengths': ['short', 'long'],
                    'level': 'easy_extra',
                    'includePinyin': False,
                    'includeGlossary': True,
                    'includeTranslation': False,
                    'characters': characters,
                    'words': []
                })

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])

        self.assertEqual('mixed', request_input['length'])
        self.assertEqual(['short', 'long'], request_input['story_lengths'])
        self.assertEqual(60, request_input['vocabulary_budget_characters'])
        self.assertEqual(30, request_input['selected_vocabulary_characters'])
        self.assertEqual(2, request_input['story_count'])
        self.assertEqual('short', request_input['story_vocab_groups'][0]['length'])
        self.assertEqual('long', request_input['story_vocab_groups'][1]['length'])
        self.assertLess(
            request_input['story_vocab_groups'][0]['vocabulary_characters'],
            request_input['story_vocab_groups'][1]['vocabulary_characters']
        )
        self.assertEqual('easy_extra', request_input['level_policy']['mode'])
        self.assertEqual('2 to 3', request_input['story_vocab_groups'][0]['easy_extra_terms_target'])
        self.assertEqual('5 to 8', request_input['story_vocab_groups'][1]['easy_extra_terms_target'])
        self.assertIn('easy_extra_word_bank', request_input)

    def test_generate_reading_stories_caps_requested_story_lengths_at_four(self):
        characters = [
            {'character': chr(0x4e00 + index), 'pinyin': 'pinyin', 'definition': 'definition'}
            for index in range(30)
        ]

        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                generate_reading_stories({
                    'storyLengths': ['short', 'medium', 'long', 'short', 'medium', 'long'],
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': characters,
                    'words': []
                })

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])

        self.assertEqual(4, request_input['story_count'])
        self.assertEqual(['short', 'medium', 'long', 'short'], request_input['story_lengths'])

    def test_generate_reading_stories_uses_story_mix_vocabulary_budget(self):
        characters = [
            {'character': chr(0x4e00 + index), 'pinyin': 'pinyin', 'definition': 'definition'}
            for index in range(30)
        ]

        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                generate_reading_stories({
                    'storyLengths': ['short'],
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': characters,
                    'words': []
                })

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])

        self.assertEqual(10, request_input['vocabulary_budget_characters'])
        self.assertEqual(10, request_input['selected_vocabulary_characters'])
        self.assertEqual(10, len(request_input['required_vocab_terms']))
        self.assertEqual(10, request_input['story_vocab_groups'][0]['vocabulary_characters'])
        self.assertEqual(10, len(request_input['characters']))

    def test_generate_reading_stories_counts_repeated_source_characters(self):
        text = '今天天氣晴朗我準備和家人一起去市中心參觀博物館下午再到河邊散步晚上選一家舒適的餐廳品當地特色美食'
        characters = [
            {'character': character, 'pinyin': 'pinyin', 'definition': 'definition'}
            for character in text
        ]
        words = [
            {'characters': '晴朗', 'definition': ['sunny']},
            {'characters': '準備', 'definition': ['prepare']},
            {'characters': '參觀', 'definition': ['visit']},
            {'characters': '散步', 'definition': ['walk']},
            {'characters': '舒適', 'definition': ['comfortable']}
        ]

        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                generate_reading_stories({
                    'storyLengths': ['long'],
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': characters,
                    'words': words
                })

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])

        self.assertEqual(50, request_input['vocabulary_budget_characters'])
        self.assertEqual(48, request_input['selected_vocabulary_characters'])
        self.assertEqual(48, request_input['story_vocab_groups'][0]['vocabulary_characters'])
        self.assertEqual(40, len(request_input['required_vocab_terms']))

    def test_generate_reading_stories_caps_legacy_auto_groups_at_four(self):
        characters = [
            {'character': chr(0x4e00 + index), 'pinyin': 'pinyin', 'definition': 'definition'}
            for index in range(80)
        ]

        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                generate_reading_stories({
                    'count': 6,
                    'length': 'short',
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': characters,
                    'words': []
                })

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])

        self.assertEqual(40, request_input['vocabulary_budget_characters'])
        self.assertEqual(4, request_input['story_count'])
        self.assertEqual(['short', 'short', 'short', 'short'], request_input['story_lengths'])

    def test_generate_reading_stories_balances_tiny_final_long_group(self):
        words = [
            {'characters': '一' * 49, 'definition': ['first group']},
            {'characters': '二' * 49, 'definition': ['second group']},
            {'characters': '三四', 'definition': ['tiny final group']}
        ]

        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                generate_reading_stories({
                    'storyLengths': ['long', 'long'],
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': [],
                    'words': words
                })

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = json.loads(body['contents'][0]['parts'][0]['text'])

        self.assertEqual(2, request_input['story_count'])
        self.assertEqual(49, request_input['story_vocab_groups'][0]['vocabulary_characters'])
        self.assertEqual(51, request_input['story_vocab_groups'][1]['vocabulary_characters'])
        self.assertEqual(['二' * 49, '三四'], request_input['story_vocab_groups'][1]['required_vocab_terms'])

    def test_generate_reading_stories_accepts_fenced_json(self):
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FencedJsonResponse()):
                result = generate_reading_stories({
                    'count': 1,
                    'length': 'short',
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': [{'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'}],
                    'words': []
                })

        self.assertEqual('Dog', result['stories'][0]['title'])

    def test_generate_reading_stories_replaces_chinese_title(self):
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=ChineseTitleResponse()):
                result = generate_reading_stories({
                    'count': 1,
                    'length': 'short',
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': [{'character': '不', 'pinyin': 'bu4', 'definition': 'not'}],
                    'words': [{'characters': '不錯', 'definition': ['not bad']}]
                })

        self.assertEqual('Reading Story 1', result['stories'][0]['title'])

    def test_generate_reading_stories_trims_extra_returned_stories(self):
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=TooManyStoriesResponse()):
                result = generate_reading_stories({
                    'storyLengths': ['short', 'medium', 'long', 'short', 'medium'],
                    'level': 'uploaded',
                    'includePinyin': False,
                    'includeGlossary': False,
                    'includeTranslation': False,
                    'characters': [{'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'}],
                    'words': []
                })

        self.assertEqual(4, len(result['stories']))

    def test_generate_reading_stories_reports_truncated_json(self):
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=TruncatedJsonResponse()):
                with self.assertRaises(GenException) as caught:
                    generate_reading_stories({
                        'count': 1,
                        'length': 'short',
                        'level': 'uploaded',
                        'includePinyin': True,
                        'includeGlossary': True,
                        'includeTranslation': True,
                        'characters': [{'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'}],
                        'words': []
                    })

        self.assertIn('stopped before finishing', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
