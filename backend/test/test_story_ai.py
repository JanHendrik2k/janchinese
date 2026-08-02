import json
import os
import re
import urllib.error
import unittest
from unittest import mock

from exceptions import GenException
from story_ai import (
    _individual_story_requests,
    _single_story_draft,
    _story_pinyin,
    _story_request,
    generate_reading_stories,
)


CLOUDFLARE_ENV = {
    'CLOUDFLARE_ACCOUNT_ID': 'test-account',
    'CLOUDFLARE_API_TOKEN': 'test-token'
}


def _completion_response(content, finish_reason='stop'):
    return {
        'id': 'chatcmpl-test',
        'object': 'chat.completion',
        'model': '@cf/qwen/qwen3-30b-a3b-fp8',
        'choices': [{
            'index': 0,
            'message': {
                'role': 'assistant',
                'content': content
            },
            'finish_reason': finish_reason
        }],
        'usage': {
            'prompt_tokens': 100,
            'completion_tokens': 200,
            'total_tokens': 300
        }
    }


def _request_envelope(body):
    content = body['messages'][1]['content']
    self_contained_json, mode_switch = content.rsplit('\n', 1)
    if mode_switch != '/no_think':
        raise AssertionError('Qwen non-thinking mode switch is missing')
    return json.loads(self_contained_json)


def _request_input(body):
    return _request_envelope(body)['story_request']


def _request_inputs(urlopen):
    inputs = []
    for call in urlopen.call_args_list:
        request = call.args[0]
        body = json.loads(request.data.decode('utf-8'))
        inputs.append(_request_input(body))
    return inputs


def _basic_request(**overrides):
    request = {
        'count': 1,
        'length': 'short',
        'level': 'uploaded',
        'includePinyin': True,
        'includeGlossary': True,
        'includeTranslation': True,
        'characters': [
            {'character': '打', 'pinyin': 'da3', 'definition': 'hit'},
            {'character': '籃', 'pinyin': 'lan2', 'definition': 'basket'},
            {'character': '球', 'pinyin': 'qiu2', 'definition': 'ball'},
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
            {'characters': '打籃球', 'definition': ['play basketball']},
            {'characters': '工作', 'definition': ['work']},
            {'characters': '朋友', 'definition': ['friend']},
            {'characters': '公園', 'definition': ['park']},
            {'characters': '高興', 'definition': ['happy']}
        ]
    }
    request.update(overrides)
    return request


def _dog_request(**overrides):
    request = {
        'count': 1,
        'length': 'short',
        'level': 'uploaded',
        'includePinyin': False,
        'includeGlossary': False,
        'includeTranslation': False,
        'characters': [{'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'}],
        'words': []
    }
    request.update(overrides)
    return request


class FakeResponse:
    def __init__(
        self,
        title='At the Park',
        hanzi='朋友在公園打籃球。大家一起工作。',
        translation='Friends play basketball in the park. Everyone works together.',
        fenced=False,
        additional_stories=0
    ):
        self.title = title
        self.hanzi = hanzi
        self.translation = translation
        self.fenced = fenced
        self.additional_stories = additional_stories

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        stories = [{
                'title': self.title,
                'hanzi': self.hanzi,
                'translation': self.translation
            }]
        for index in range(self.additional_stories):
            stories.append({
                'title': 'Extra Story ' + str(index + 1),
                'hanzi': '貓在家。貓很開心。',
                'translation': ''
            })
        story_json = json.dumps({'stories': stories})
        if self.fenced:
            story_json = '```json\n' + story_json + '\n```'
        return json.dumps(_completion_response(story_json)).encode('utf-8')


class QuotaErrorResponse:
    def close(self):
        pass

    def read(self):
        return json.dumps({
            'success': False,
            'errors': [{
                'message': 'Workers AI quota exceeded.',
                'code': 429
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
        return json.dumps(_completion_response(
            '{"stories": [{"title": "Dog"',
            finish_reason='length'
        )).encode('utf-8')


class TestStoryAi(unittest.TestCase):
    def test_single_story_draft_accepts_common_schema_variations(self):
        story = {'title': 'Dog', 'hanzi': '狗在家。', 'translation': ''}

        self.assertEqual(story, _single_story_draft({'stories': story}))
        self.assertEqual(story, _single_story_draft(story))

    def test_generate_reading_stories_requires_account_id(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(GenException) as caught:
                generate_reading_stories({})
        self.assertIn('CLOUDFLARE_ACCOUNT_ID is not configured', str(caught.exception))

    def test_generate_reading_stories_requires_api_token(self):
        with mock.patch.dict(os.environ, {'CLOUDFLARE_ACCOUNT_ID': 'test-account'}, clear=True):
            with self.assertRaises(GenException) as caught:
                generate_reading_stories({})
        self.assertIn('CLOUDFLARE_API_TOKEN is not configured', str(caught.exception))

    def test_generate_reading_stories_posts_small_qwen_request_and_enriches_locally(self):
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
                result = generate_reading_stories(_basic_request())

        story = result['stories'][0]
        self.assertEqual('At the Park', story['title'])
        self.assertEqual(
            'Friends play basketball in the park. Everyone works together.',
            story['translation']
        )
        self.assertEqual(
            '朋友在公園打籃球。大家一起工作。',
            ''.join(segment['text'] for segment in story['segments'])
        )
        self.assertEqual(
            ['打籃球', '工作', '朋友'],
            story['used_vocab']
        )
        self.assertEqual([], story['missing_vocab'])
        self.assertEqual([], story['quality_warnings'])
        self.assertFalse(re.search(r'[\u3400-\u9fff]', story['pinyin']))
        self.assertIn('Péng yǒu', story['pinyin'])
        self.assertEqual(
            ['打籃球', '工作', '朋友'],
            [entry['term'] for entry in story['glossary']]
        )
        self.assertEqual(
            ['play basketball', 'work', 'friend'],
            [entry['definition'] for entry in story['glossary']]
        )

        request = urlopen.call_args[0][0]
        body = json.loads(request.data.decode('utf-8'))
        request_input = _request_input(body)
        stories_schema = body['response_format']['json_schema']['properties']['stories']
        story_schema = stories_schema['items']
        self.assertEqual(
            'https://api.cloudflare.com/client/v4/accounts/test-account/ai/v1/chat/completions',
            request.full_url
        )
        self.assertEqual('@cf/qwen/qwen3-30b-a3b-fp8', body['model'])
        self.assertEqual(0.4, body['temperature'])
        self.assertEqual(0.8, body['top_p'])
        self.assertEqual(20, body['top_k'])
        self.assertEqual(1.08, body['repetition_penalty'])
        self.assertEqual(0.15, body['frequency_penalty'])
        self.assertEqual(1800, body['max_tokens'])
        self.assertEqual({'title', 'hanzi', 'translation'}, set(story_schema['properties']))
        self.assertEqual(1, stories_schema['minItems'])
        self.assertEqual(1, stories_schema['maxItems'])
        self.assertNotIn('pinyin', story_schema['properties'])
        self.assertNotIn('glossary', story_schema['properties'])
        self.assertEqual(True, request_input['include_translation'])
        self.assertEqual('traditional', request_input['script'])
        self.assertEqual(
            ['打籃球', '工作', '朋友'],
            [item['term'] for item in request_input['required_vocabulary']]
        )
        self.assertEqual(
            ['打籃球', '工作', '朋友'],
            request_input['must_include_exact_text']
        )
        self.assertEqual(
            [['play basketball'], ['work'], ['friend']],
            [item['meanings'] for item in request_input['required_vocabulary']]
        )
        self.assertEqual('short', request_input['length'])
        self.assertEqual('2 to 4 simple Chinese sentences', request_input['sentence_target'])
        self.assertEqual('uploaded', request_input['level'])
        self.assertGreater(len(request_input['allowed_function_words']), 0)
        self.assertNotIn('support_vocabulary', request_input)
        self.assertLess(len(body['messages'][1]['content']), 1000)
        self.assertIn('Do not produce pinyin', body['messages'][0]['content'])
        self.assertEqual('Bearer test-token', request.headers['Authorization'])
        self.assertEqual(105, urlopen.call_args.kwargs['timeout'])
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_maps_quota_error_without_retry(self):
        http_error = urllib.error.HTTPError(
            url='https://api.cloudflare.com/client/v4/accounts/test-account/ai/v1/chat/completions',
            code=429,
            msg='Too Many Requests',
            hdrs=None,
            fp=QuotaErrorResponse()
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', side_effect=http_error) as urlopen:
                with self.assertRaises(GenException) as caught:
                    generate_reading_stories(_dog_request())

        self.assertIn('Cloudflare Workers AI quota or rate limit is exhausted', str(caught.exception))
        self.assertEqual(1, urlopen.call_count)

    def test_easy_extra_request_sends_a_small_rotated_support_bank(self):
        response = FakeResponse(
            title='Dog',
            hanzi='狗在家。狗很開心。',
            translation=''
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                generate_reading_stories(_dog_request(level='easy_extra'))

        body = json.loads(urlopen.call_args[0][0].data.decode('utf-8'))
        request_input = _request_input(body)
        self.assertEqual('2 to 3', request_input['easy_extra_terms_target'])
        self.assertEqual(12, len(request_input['support_vocabulary']))
        self.assertEqual({'term', 'meaning'}, set(request_input['support_vocabulary'][0]))

    def test_required_vocabulary_sends_all_meanings_in_one_request(self):
        response = FakeResponse(
            title='A Good Day',
            hanzi='今天不錯。大家都很開心。',
            translation='Today is pretty good. Everyone is happy.'
        )
        request_args = _dog_request(
            includeTranslation=True,
            characters=[
                {'character': '不', 'pinyin': 'bu4', 'definition': 'not'},
                {'character': '錯', 'pinyin': 'cuo4', 'definition': 'wrong'}
            ],
            words=[{
                'characters': '不錯',
                'definition': ['correct', 'right', 'not bad', 'pretty good']
            }]
        )

        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                result = generate_reading_stories(request_args)

        body = json.loads(urlopen.call_args[0][0].data.decode('utf-8'))
        request_input = _request_input(body)
        self.assertEqual([{
            'term': '不錯',
            'meanings': ['correct', 'right', 'not bad', 'pretty good']
        }], request_input['required_vocabulary'])
        self.assertIn('never default mechanically to the first sense', body['messages'][0]['content'])
        self.assertEqual('Today is pretty good. Everyone is happy.', result['stories'][0]['translation'])
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_maps_connection_error_without_retry(self):
        connection_error = urllib.error.URLError('certificate verification failed')

        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', side_effect=connection_error) as urlopen:
                with self.assertLogs('story_ai', level='WARNING') as logs:
                    with self.assertRaises(GenException) as caught:
                        generate_reading_stories(_dog_request())

        self.assertIn('Cloudflare Workers AI is unavailable', str(caught.exception))
        self.assertIn('certificate verification failed', logs.output[0])
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_maps_read_timeout_without_retry(self):
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch(
                'urllib.request.urlopen',
                side_effect=TimeoutError('read operation timed out')
            ) as urlopen:
                with self.assertLogs('story_ai', level='WARNING') as logs:
                    with self.assertRaises(GenException) as caught:
                        generate_reading_stories(_dog_request())

        self.assertIn('took too long', str(caught.exception))
        self.assertIn('read operation timed out', logs.output[0])
        self.assertEqual(1, urlopen.call_count)

    def test_story_request_uses_legacy_length_vocabulary_budget(self):
        characters = [
            {'character': chr(0x4e00 + index), 'pinyin': 'pinyin', 'definition': 'definition'}
            for index in range(100)
        ]
        request_input = _story_request({
            'count': 1,
            'length': 'long',
            'level': 'uploaded',
            'characters': characters,
            'words': []
        })

        self.assertEqual('long', request_input['length'])
        self.assertEqual(20, request_input['vocabulary_budget_characters'])
        self.assertEqual(11, request_input['vocabulary_budget_terms'])
        self.assertEqual(11, request_input['selected_vocabulary_characters'])
        self.assertEqual(11, request_input['selected_vocabulary_terms'])
        self.assertEqual(1, request_input['story_count'])
        self.assertEqual(11, request_input['story_vocab_groups'][0]['vocabulary_characters'])
        self.assertEqual(11, len(request_input['characters']))

    def test_story_request_accepts_mixed_story_lengths(self):
        characters = [
            {'character': chr(0x4e00 + index), 'pinyin': 'pinyin', 'definition': 'definition'}
            for index in range(30)
        ]
        combined = _story_request({
            'storyLengths': ['short', 'long'],
            'level': 'easy_extra',
            'includeGlossary': True,
            'characters': characters,
            'words': []
        })
        requests = _individual_story_requests(combined)

        self.assertEqual(['short', 'long'], [item['length'] for item in requests])
        self.assertEqual([['short'], ['long']], [item['story_lengths'] for item in requests])
        self.assertEqual(28, sum(item['vocabulary_budget_characters'] for item in requests))
        self.assertEqual(16, sum(item['selected_vocabulary_characters'] for item in requests))
        self.assertLess(
            requests[0]['story_vocab_groups'][0]['vocabulary_characters'],
            requests[1]['story_vocab_groups'][0]['vocabulary_characters']
        )
        self.assertEqual('2 to 3', requests[0]['story_vocab_groups'][0]['easy_extra_terms_target'])
        self.assertEqual('5 to 8', requests[1]['story_vocab_groups'][0]['easy_extra_terms_target'])

    def test_story_request_caps_requested_and_legacy_story_counts_at_five(self):
        explicit = _story_request({
            'storyLengths': ['short', 'medium', 'long', 'short', 'medium', 'long'],
            'characters': [],
            'words': []
        })
        legacy = _story_request({
            'count': 6,
            'length': 'short',
            'characters': [],
            'words': []
        })

        self.assertEqual(['short', 'medium', 'long', 'short', 'medium'], explicit['story_lengths'])
        self.assertEqual(5, explicit['story_count'])
        self.assertEqual(['short', 'short', 'short', 'short', 'short'], legacy['story_lengths'])
        self.assertEqual(5, legacy['story_count'])

    def test_story_request_counts_repeated_source_characters(self):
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
        request_input = _story_request({
            'storyLengths': ['long'],
            'characters': characters,
            'words': words
        })

        self.assertEqual(20, request_input['vocabulary_budget_characters'])
        self.assertEqual(11, request_input['vocabulary_budget_terms'])
        self.assertLessEqual(request_input['selected_vocabulary_characters'], 20)
        self.assertLessEqual(request_input['selected_vocabulary_terms'], 11)
        self.assertEqual(
            request_input['selected_vocabulary_characters'],
            request_input['story_vocab_groups'][0]['vocabulary_characters']
        )
        self.assertLess(len(request_input['required_vocab_terms']), 40)

    def test_story_request_preserves_source_order_when_word_ranges_are_available(self):
        characters = [
            {'character': character, 'pinyin': 'pinyin', 'definition': 'definition'}
            for character in '名字姓姓名生日來'
        ]
        words = [
            {
                'characters': '名字',
                'definition': ['name'],
                'character_begin_index': 0,
                'character_end_index': 1
            },
            {
                'characters': '姓名',
                'definition': ['full name'],
                'character_begin_index': 3,
                'character_end_index': 4
            },
            {
                'characters': '生日',
                'definition': ['birthday'],
                'character_begin_index': 5,
                'character_end_index': 6
            }
        ]

        request_input = _story_request({
            'storyLengths': ['long'],
            'characters': characters,
            'words': words
        })

        self.assertEqual(
            ['名字', '姓', '姓名', '生日', '來'],
            request_input['required_vocab_terms']
        )

    def test_story_request_uses_explicit_randomized_vocabulary_order(self):
        request_input = _story_request({
            'storyLengths': ['short'],
            'characters': [
                {'character': '狗', 'pinyin': 'gǒu', 'definition': 'dog'},
                {'character': '貓', 'pinyin': 'māo', 'definition': 'cat'},
                {'character': '鳥', 'pinyin': 'niǎo', 'definition': 'bird'}
            ],
            'words': [],
            'vocabularyTerms': ['鳥', '狗', 'not uploaded']
        })

        self.assertEqual(['鳥', '狗'], request_input['required_vocab_terms'])

    def test_story_request_balances_tiny_final_long_group(self):
        words = [
            {'characters': '一' * 19, 'definition': ['first group']},
            {'characters': '二' * 19, 'definition': ['second group']},
            {'characters': '三四', 'definition': ['tiny final group']}
        ]
        requests = _individual_story_requests(_story_request({
            'storyLengths': ['long', 'long'],
            'characters': [],
            'words': words
        }))

        self.assertEqual(19, requests[0]['story_vocab_groups'][0]['vocabulary_characters'])
        self.assertEqual(21, requests[1]['story_vocab_groups'][0]['vocabulary_characters'])
        self.assertEqual(
            ['二' * 19, '三四'],
            requests[1]['story_vocab_groups'][0]['required_vocab_terms']
        )

    def test_generate_reading_stories_keeps_concurrent_results_in_story_order(self):
        def response_for_request(request, **kwargs):
            body = json.loads(request.data.decode('utf-8'))
            request_input = _request_input(body)
            term = request_input['required_vocabulary'][0]['term']
            return FakeResponse(
                title='Dog Story' if term == '狗' else 'Cat Story',
                hanzi=term + '在家。' + term + '很開心。',
                translation=''
            )

        request_args = {
            'storyLengths': ['short', 'short'],
            'level': 'uploaded',
            'includePinyin': False,
            'includeGlossary': False,
            'includeTranslation': False,
            'characters': [
                {'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'},
                {'character': '貓', 'pinyin': 'mao1', 'definition': 'cat'}
            ],
            'words': []
        }
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', side_effect=response_for_request) as urlopen:
                result = generate_reading_stories(request_args)

        self.assertEqual(2, urlopen.call_count)
        self.assertEqual(
            ['Dog Story', 'Cat Story'],
            [story['title'] for story in result['stories']]
        )
        self.assertEqual(
            ['short', 'short'],
            [item['length'] for item in _request_inputs(urlopen)]
        )

    def test_generate_reading_stories_removes_exact_duplicate_sentence_locally(self):
        response = FakeResponse(
            title='Dog',
            hanzi='小狗在家。狗很開心。小狗在家。',
            translation=''
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                result = generate_reading_stories(_dog_request())

        story = result['stories'][0]
        self.assertEqual('小狗在家。狗很開心。', ''.join(
            segment['text'] for segment in story['segments']
        ))
        self.assertEqual(
            ['removed 1 repeated complete sentence'],
            story['quality_warnings']
        )
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_compacts_model_paragraph_breaks(self):
        response = FakeResponse(
            title='Dog',
            hanzi='狗在家。\n\n狗很開心。',
            translation='The dog is home.\n\nThe dog is happy.'
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response):
                result = generate_reading_stories(
                    _dog_request(includeTranslation=True)
                )

        story = result['stories'][0]
        self.assertEqual(
            '狗在家。狗很開心。',
            ''.join(segment['text'] for segment in story['segments'])
        )
        self.assertEqual(
            'The dog is home. The dog is happy.',
            story['translation']
        )

    def test_partial_generation_keeps_successful_stories_and_reports_failed_index(self):
        def response_for_request(request, **kwargs):
            body = json.loads(request.data.decode('utf-8'))
            term = _request_input(body)['required_vocabulary'][0]['term']
            if term == '狗':
                return FakeResponse(title='Dog Story', hanzi='狗在家。狗很開心。', translation='')
            return FakeResponse(
                title='Cat Story',
                hanzi='阿阿了了子子在家。阿阿了了子子吃飯。',
                translation=''
            )

        request_args = {
            'storyLengths': ['short', 'short'],
            'level': 'uploaded',
            'includePinyin': False,
            'includeGlossary': False,
            'includeTranslation': False,
            'characters': [
                {'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'},
                {'character': '貓', 'pinyin': 'mao1', 'definition': 'cat'}
            ],
            'words': []
        }
        completed = []
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', side_effect=response_for_request):
                result = generate_reading_stories(
                    request_args,
                    allow_partial=True,
                    on_story_result=lambda index, story, error: completed.append(
                        (index, story, error)
                    )
                )

        self.assertEqual(['Dog Story'], [story['title'] for story in result['stories']])
        self.assertEqual(2, result['failures'][0]['story_index'])
        self.assertIn('basic quality checks', result['failures'][0]['error'])
        self.assertEqual([1, 2], sorted(item[0] for item in completed))

    def test_generate_reading_stories_accepts_fenced_json(self):
        response = FakeResponse(
            title='Dog',
            hanzi='狗在家。狗很開心。',
            translation='',
            fenced=True
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response):
                result = generate_reading_stories(_dog_request())

        self.assertEqual('Dog', result['stories'][0]['title'])

    def test_generate_reading_stories_uses_first_story_when_qwen_returns_extras(self):
        response = FakeResponse(
            title='Dog',
            hanzi='狗在家。狗很開心。',
            translation='',
            additional_stories=2
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                with self.assertLogs('story_ai', level='WARNING'):
                    result = generate_reading_stories(_dog_request())

        self.assertEqual(['Dog'], [story['title'] for story in result['stories']])
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_accepts_one_sentence_length_variance(self):
        response = FakeResponse(
            title='A Dog Day',
            hanzi='狗在家。牠看門。早上牠吃飯。下午牠散步。朋友來了。牠很高興。晚上牠睡覺。',
            translation=''
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                result = generate_reading_stories(_dog_request(length='long'))

        self.assertEqual('A Dog Day', result['stories'][0]['title'])
        self.assertEqual([], result['stories'][0]['quality_warnings'])
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_returns_reasonable_length_variance_as_warning(self):
        response = FakeResponse(
            title='A Dog Day',
            hanzi='狗在家。牠看門。早上牠吃飯。下午牠散步。晚上牠睡覺。',
            translation=''
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                with self.assertLogs('story_ai', level='WARNING'):
                    result = generate_reading_stories(_dog_request(length='long'))

        story = result['stories'][0]
        self.assertEqual([], story['missing_vocab'])
        self.assertEqual([
            'long stories need 7 to 13 sentences; received 5'
        ], story['quality_warnings'])
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_rejects_extreme_length_variance(self):
        response = FakeResponse(
            title='A Dog Day',
            hanzi='狗在家。牠看門。牠睡覺。',
            translation=''
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                with self.assertRaises(GenException) as caught:
                    generate_reading_stories(_dog_request(length='long'))

        self.assertIn('received 3', str(caught.exception))
        self.assertEqual(2, urlopen.call_count)

    def test_generate_reading_stories_replaces_chinese_title(self):
        response = FakeResponse(
            title='今天不錯',
            hanzi='今天不錯。大家都很開心。',
            translation=''
        )
        request_args = _dog_request(
            characters=[{'character': '不', 'pinyin': 'bu4', 'definition': 'not'}],
            words=[{'characters': '不錯', 'definition': ['not bad']}]
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response):
                result = generate_reading_stories(request_args)

        self.assertEqual('Reading Story 1', result['stories'][0]['title'])

    def test_generate_reading_stories_retries_one_rejected_story(self):
        invalid = FakeResponse(title='Dog', hanzi='今天很好。大家很開心。', translation='')
        valid = FakeResponse(title='Dog', hanzi='狗在家。狗很開心。', translation='')
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', side_effect=[invalid, valid]) as urlopen:
                result = generate_reading_stories(_dog_request())

        self.assertEqual('Dog', result['stories'][0]['title'])
        self.assertEqual(2, urlopen.call_count)
        second_request = urlopen.call_args_list[1].args[0]
        second_body = json.loads(second_request.data.decode('utf-8'))
        rejection = _request_envelope(second_body)['previous_attempt_rejected_for'][0]
        self.assertIn('required vocabulary is missing: 狗', rejection)
        self.assertEqual(0.2, second_body['temperature'])
        self.assertEqual('assistant', second_body['messages'][2]['role'])
        self.assertIn('repair_required', second_body['messages'][3]['content'])
        self.assertEqual({
            'title': 'Dog',
            'hanzi': '今天很好。大家很開心。',
            'translation': ''
        }, _request_envelope(second_body)['previous_draft_to_revise'])

    def test_final_attempt_can_omit_one_required_function_word(self):
        response = FakeResponse(
            title='Dog',
            hanzi='狗在家。狗很開心。',
            translation=''
        )
        request_args = _dog_request(characters=[
            {'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'},
            {'character': '了', 'pinyin': 'le5', 'definition': 'particle'}
        ])
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                result = generate_reading_stories(request_args)

        self.assertEqual(['狗'], result['stories'][0]['used_vocab'])
        self.assertEqual(['了'], result['stories'][0]['missing_vocab'])
        self.assertEqual(2, urlopen.call_count)

    def test_generate_reading_stories_returns_usable_best_effort_draft(self):
        response = FakeResponse(
            title='Animals',
            hanzi='狗、貓、鳥和魚在家。大家很開心。牠們一起玩。',
            translation=''
        )
        request_args = _dog_request(length='medium', characters=[
            {'character': '狗', 'pinyin': 'gou3', 'definition': 'dog'},
            {'character': '貓', 'pinyin': 'mao1', 'definition': 'cat'},
            {'character': '鳥', 'pinyin': 'niao3', 'definition': 'bird'},
            {'character': '魚', 'pinyin': 'yu2', 'definition': 'fish'},
            {'character': '牛', 'pinyin': 'niu2', 'definition': 'cow'},
            {'character': '馬', 'pinyin': 'ma3', 'definition': 'horse'}
        ])

        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response) as urlopen:
                with self.assertLogs('story_ai', level='WARNING'):
                    result = generate_reading_stories(request_args)

        self.assertEqual(['狗', '貓', '鳥', '魚'], result['stories'][0]['used_vocab'])
        self.assertEqual(['牛', '馬'], result['stories'][0]['missing_vocab'])
        self.assertEqual(2, urlopen.call_count)

    def test_generate_reading_stories_stops_after_one_quality_retry(self):
        invalid = FakeResponse(
            title='Dog',
            hanzi='阿阿了了子子在家。阿阿了了子子吃飯。',
            translation=''
        )
        request_args = _dog_request(
            characters=[
                {'character': '阿', 'pinyin': 'a1', 'definition': 'prefix'},
                {'character': '了', 'pinyin': 'le5', 'definition': 'particle'},
                {'character': '子', 'pinyin': 'zi3', 'definition': 'child'}
            ]
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=invalid) as urlopen:
                with self.assertRaises(GenException) as caught:
                    generate_reading_stories(request_args)

        self.assertIn('basic quality checks', str(caught.exception))
        self.assertEqual(2, urlopen.call_count)

    def test_generate_reading_stories_does_not_retry_truncated_json(self):
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=TruncatedJsonResponse()) as urlopen:
                with self.assertRaises(GenException) as caught:
                    generate_reading_stories(_dog_request())

        self.assertIn('stopped before finishing', str(caught.exception))
        self.assertEqual(1, urlopen.call_count)

    def test_generate_reading_stories_normalizes_qwen_output_to_requested_script(self):
        response = FakeResponse(
            hanzi='朋友在公园打篮球。大家一起工作。'
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response):
                result = generate_reading_stories(_basic_request())

        hanzi = ''.join(segment['text'] for segment in result['stories'][0]['segments'])
        self.assertEqual('朋友在公園打籃球。大家一起工作。', hanzi)

    def test_generate_reading_stories_normalizes_to_simplified(self):
        request_args = _dog_request(
            characters=[
                {'character': '学', 'pinyin': 'xue2', 'definition': 'study'},
                {'character': '校', 'pinyin': 'xiao4', 'definition': 'school'}
            ],
            words=[{'characters': '学校', 'definition': ['school']}]
        )
        response = FakeResponse(
            title='At School',
            hanzi='我喜歡學校。朋友也喜歡學校。',
            translation=''
        )
        with mock.patch.dict(os.environ, CLOUDFLARE_ENV, clear=True):
            with mock.patch('urllib.request.urlopen', return_value=response):
                result = generate_reading_stories(request_args)

        hanzi = ''.join(segment['text'] for segment in result['stories'][0]['segments'])
        self.assertEqual('我喜欢学校。朋友也喜欢学校。', hanzi)
        self.assertEqual(['学校'], result['stories'][0]['used_vocab'])

    def test_story_pinyin_is_generated_locally_with_tone_marks(self):
        pinyin = _story_pinyin('主題是音樂。朋友一起去學校。')

        self.assertEqual('Zhǔ tí shì yīn yuè。 Péng yǒu yì qǐ qù xué xiào。', pinyin)
        self.assertFalse(re.search(r'[\u3400-\u9fff]', pinyin))

    def test_story_pinyin_keeps_chinese_quotes_attached(self):
        self.assertEqual(
            'Xiǎo míng shuō：「nǐ hǎo！」 Dà jiā xiào le。',
            _story_pinyin('小明說：「你好！」大家笑了。')
        )


if __name__ == '__main__':
    unittest.main()
