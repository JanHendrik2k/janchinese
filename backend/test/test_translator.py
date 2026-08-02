import unittest

from exceptions import GenException
from translator import Translator


class TestTranslator(unittest.TestCase):
    CEDICT_PATH = '../cedict'

    def test_lookup_returns_contextual_pinyin_and_definition(self):
        translator = Translator(self.CEDICT_PATH)

        entry = translator.lookup('音樂')

        self.assertEqual('yīn yuè', entry.pinyin)
        self.assertIn('music', entry.definition)

    def test_lookup_supports_simplified_headwords(self):
        translator = Translator(self.CEDICT_PATH)

        entry = translator.lookup('长大')

        self.assertEqual('zhǎng dà', entry.pinyin)
        self.assertIn('to grow up', entry.definition)

    def test_to_simplified_converts_words_and_preserves_punctuation(self):
        translator = Translator(self.CEDICT_PATH)

        self.assertEqual('不错！', translator.to_simplified('不錯！'))

    def test_lookup_rejects_unknown_words(self):
        translator = Translator(self.CEDICT_PATH)

        with self.assertRaises(GenException):
            translator.lookup('你好號號')


if __name__ == '__main__':
    unittest.main()
