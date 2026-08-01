import os
import unittest
from unittest.mock import MagicMock

from exceptions import GenException
from generator import Generator, character_info
from word_manager import Word
from worksheet_pdf import MODEL_CELLS, PRACTICE_CELLS, WorksheetRenderer, \
        page_ranges, select_stroke_steps, word_summaries_for_range


class TestWorksheetPdf(unittest.TestCase):
    def setUp(self):
        self.makemeahanzi_path = os.path.abspath(os.path.join(
                os.path.dirname(__file__), '../../makemeahanzi'))

    def test_page_ranges_fit_five_characters_per_page(self):
        self.assertEqual([(0, 5), (5, 10), (10, 11)], page_ranges(11))
        self.assertEqual([(0, 5)], page_ranges(5))

    def test_stroke_steps_keep_endpoints_and_actual_numbers(self):
        steps = select_stroke_steps(25)

        self.assertEqual(12, len(steps))
        self.assertEqual(1, steps[0])
        self.assertEqual(25, steps[-1])
        self.assertEqual(steps, sorted(set(steps)))

    def test_stroke_steps_include_every_short_character_step(self):
        self.assertEqual([1, 2, 3, 4], select_stroke_steps(4))

    def test_word_summary_reconstructs_characters_and_pinyin(self):
        characters = [
                self._character('你', 'nǐ'),
                self._character('好', 'hǎo'),
                self._character('嗎', 'ma')]
        word = Word(0, 1, ['hello', 'hi'])

        summaries = word_summaries_for_range(characters, [word], 1, 3)

        self.assertEqual([{
                'characters': '你好',
                'pinyin': 'nǐ hǎo',
                'definition': 'hello, hi'
        }], summaries)

    def test_word_summary_is_repeated_on_every_intersecting_page(self):
        characters = [self._character(str(index), str(index))
                for index in range(6)]
        word = Word(4, 5, ['cross-page meaning'])

        first_page = word_summaries_for_range(characters, [word], 0, 5)
        second_page = word_summaries_for_range(characters, [word], 5, 6)

        self.assertEqual('cross-page meaning', first_page[0]['definition'])
        self.assertEqual(first_page, second_page)

    def test_practice_grid_starts_with_model_then_ten_practice_cells(self):
        pdf = MagicMock()
        renderer = WorksheetRenderer(pdf, 'font', 'cross', None, None,
                'Program', 'example.com')

        renderer._draw_practice_grid('model.png', 0)

        self.assertEqual(1, MODEL_CELLS)
        self.assertEqual(10, PRACTICE_CELLS)
        self.assertEqual(11, pdf.rect.call_count)
        pdf.drawImage.assert_called_once()

    def test_invalid_stroke_order_color_is_rejected(self):
        generator = Generator(self.makemeahanzi_path)

        with self.assertRaises(GenException):
            generator._worksheet_stroke_color('orange')

    def _character(self, character, pinyin):
        return character_info(character, character, [pinyin], [pinyin],
                '', [], '')


if __name__ == '__main__':
    unittest.main()
