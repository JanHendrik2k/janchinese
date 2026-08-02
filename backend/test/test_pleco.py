import unittest

from exceptions import GenException
from pleco import parse_pleco_export


class TestPleco(unittest.TestCase):
    def test_parse_pleco_export(self):
        text = '\ufeff名字\tming2zi5\tnoun name; given name\n' + \
            '姓\txing4\tsurname; family name\n'

        data = parse_pleco_export(text)

        self.assertEqual('名字姓', data.characters)
        self.assertEqual(1, len(data.words))
        self.assertEqual(0, data.words[0].character_begin_index)
        self.assertEqual(1, data.words[0].character_end_index)
        self.assertEqual('míng zi', data.words[0].pinyin)
        self.assertEqual(['noun name', 'given name'], data.words[0].definition)
        self.assertEqual('ming2', data.character_overrides[0].pinyin)
        self.assertEqual('', data.character_overrides[0].definition)
        self.assertEqual('zi5', data.character_overrides[1].pinyin)
        self.assertEqual('', data.character_overrides[1].definition)
        self.assertEqual('xing4', data.character_overrides[2].pinyin)
        self.assertEqual('surname; family name', data.character_overrides[2].definition)

    def test_parse_pleco_export_reuses_single_character_definitions(self):
        text = '狗\tgou3\tdog\n' + \
            '小狗\txiao3gou3\tpuppy; doggie\n'

        data = parse_pleco_export(text)

        self.assertEqual('狗小狗', data.characters)
        self.assertEqual('gou3', data.character_overrides[0].pinyin)
        self.assertEqual('dog', data.character_overrides[0].definition)
        self.assertEqual('xiao3', data.character_overrides[1].pinyin)
        self.assertEqual('', data.character_overrides[1].definition)
        self.assertEqual('gou3', data.character_overrides[2].pinyin)
        self.assertEqual('dog', data.character_overrides[2].definition)
        self.assertEqual('xiǎo gǒu', data.words[0].pinyin)
        self.assertEqual(['puppy', 'doggie'], data.words[0].definition)

    def test_parse_pleco_export_splits_separated_pinyin(self):
        data = parse_pleco_export('看电影\tkan4 dian4ying3\tsee a film\n')

        self.assertEqual('kàn diàn yǐng', data.words[0].pinyin)
        self.assertEqual('kan4', data.character_overrides[0].pinyin)
        self.assertEqual('dian4', data.character_overrides[1].pinyin)
        self.assertEqual('ying3', data.character_overrides[2].pinyin)

    def test_parse_pleco_export_ignores_category_headings(self):
        data = parse_pleco_export('// Lesson 4\n姓\txing4\tsurname\n')

        self.assertEqual('姓', data.characters)
        self.assertEqual('xing4', data.character_overrides[0].pinyin)

    def test_parse_pleco_export_rejects_line_without_pinyin(self):
        with self.assertRaises(GenException):
            parse_pleco_export('名字\n')

    def test_parse_pleco_export_accepts_missing_definition(self):
        data = parse_pleco_export('還要\thai2 yao4\n')

        self.assertEqual('還要', data.characters)
        self.assertEqual(1, len(data.words))
        self.assertEqual([], data.words[0].definition)
        self.assertEqual([
            'Line 1: no definition found, using available defaults...'
        ], data.warnings)

    def test_parse_pleco_export_skips_non_hanzi_lines(self):
        data = parse_pleco_export('ABC\tabc\tletters\n姓\txing4\tsurname\n')

        self.assertEqual('姓', data.characters)
        self.assertEqual(1, len(data.warnings))

    def test_parse_pleco_export_warns_for_long_words(self):
        data = parse_pleco_export('一二三四五六七八九十百\tyi1\tlong phrase\n')

        self.assertEqual('一二三四五六七八九十百', data.characters)
        self.assertEqual(0, len(data.words))
        self.assertEqual(1, len(data.warnings))

    def test_parse_pleco_export_skips_unavailable_characters(self):
        data = parse_pleco_export(
            '齣\tchu1\tmeasure word\n嘗\tchang2\ttaste\n',
            lambda character: character != '齣'
        )

        self.assertEqual('嘗', data.characters)
        self.assertEqual(['Line 1: 齣 is not available, skipping...'], \
                data.warnings)
        self.assertEqual('chang2', data.character_overrides[0].pinyin)


if __name__ == '__main__':
    unittest.main();
