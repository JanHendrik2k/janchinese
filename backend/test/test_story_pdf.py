import re
import unittest
from unittest.mock import MagicMock, Mock

from story_pdf import CONTENT_TOP, FOOTER_LEFT_TEXT, FOOTER_RIGHT_TEXT, \
        FOOTER_Y, StoryRenderer, generate_story_pdf, _draw_footer, \
        _compact_hanzi_whitespace, _compact_prose_whitespace, _register_font, \
        _segments
from worksheet_pdf import PAGE_MARGIN


class TestStoryPdf(unittest.TestCase):
    def test_generate_story_pdf(self):
        pdf = generate_story_pdf('Vocabulary Stories', [{
            'title': '在公園',
            'segments': [
                {'text': '小明的 ', 'bold': False},
                {'text': '名字', 'bold': True, 'vocab': '名字'},
                {'text': ' 很好聽。', 'bold': False}
            ],
            'used_vocab': ['名字'],
            'pinyin': '名字: ming zi',
            'translation': 'Xiao Ming has a nice name.',
            'glossary': [{
                'term': '名字',
                'pinyin': 'ming zi',
                'definition': 'name'
            }]
        }])

        self.assertEqual(b'%PDF', pdf.getvalue()[:4])

    def test_draw_footer_uses_janchinese_branding(self):
        _register_font()
        pdf = Mock()

        _draw_footer(pdf)

        pdf.drawString.assert_any_call(PAGE_MARGIN, FOOTER_Y, FOOTER_LEFT_TEXT)
        self.assertEqual('Created with JanChinese', FOOTER_LEFT_TEXT)
        self.assertEqual('JanChinese.com', FOOTER_RIGHT_TEXT)

    def test_long_story_is_paginated(self):
        pdf = generate_story_pdf('Reading Stories', [{
            'title': 'A long reading',
            'segments': [{
                'text': '今天我們一起學中文。' * 180,
                'bold': False
            }],
            'used_vocab': ['今天'],
            'pinyin': '',
            'translation': '',
            'glossary': []
        }])

        page_markers = re.findall(rb'/Type\s*/Page(?!s)', pdf.getvalue())
        self.assertGreater(len(page_markers), 1)

    def test_story_divider_is_omitted_at_top_of_page(self):
        pdf = MagicMock()
        renderer = StoryRenderer(pdf, 'Reading Stories', [{}], 1)
        renderer.y = CONTENT_TOP

        renderer._draw_story_divider()

        pdf.line.assert_not_called()

    def test_story_divider_is_drawn_between_stories(self):
        pdf = MagicMock()
        renderer = StoryRenderer(pdf, 'Reading Stories', [{}], 1)
        renderer.y = CONTENT_TOP - 120

        renderer._draw_story_divider()

        pdf.line.assert_called_once()

    def test_model_paragraph_breaks_are_compacted_for_pdf_sections(self):
        story = {
            'segments': [{
                'text': '第一句。\n\n第二句。',
                'bold': False
            }]
        }

        self.assertEqual('第一句。第二句。', _segments(story)[0]['text'])
        self.assertEqual(
            'First sentence. Second sentence.',
            _compact_prose_whitespace('First sentence.\n\nSecond sentence.')
        )
        self.assertEqual('第一句。第二句。', _compact_hanzi_whitespace(
            '第一句。\n\n第二句。'
        ))


if __name__ == '__main__':
    unittest.main()
