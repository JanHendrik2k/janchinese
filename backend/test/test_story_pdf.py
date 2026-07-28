import unittest
from unittest.mock import Mock

from story_pdf import FOOTER_LEFT_TEXT, FOOTER_RIGHT_TEXT, generate_story_pdf, _draw_footer, _register_font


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

        pdf.drawString.assert_any_call(54, 26, FOOTER_LEFT_TEXT)
        self.assertEqual('Created with JanChinese', FOOTER_LEFT_TEXT)
        self.assertEqual('JanChinese.com', FOOTER_RIGHT_TEXT)


if __name__ == '__main__':
    unittest.main()
