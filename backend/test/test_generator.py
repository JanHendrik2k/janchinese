import os
import unittest
import tempfile
import json

from generator import Generator, WORDS_FILE, CHARACTERS_FILE, component_info
from exceptions import GenException
from word_manager import Word

# TODO: test the Generator.__init__ separately
class TestGen(unittest.TestCase):
    def setUp(self):
        self.makemeahanzi_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../makemeahanzi'));
        self.cedict_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../cedict'));

    def test_generate_infos_no_words(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '你好';
            g = Generator(self.makemeahanzi_path)
            g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                            wd, characters);
            self.__assert_correct_info_files(wd, 2, 0);

    def test_generate_infos_one_word(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '(你好)';
            g = Generator(self.makemeahanzi_path)
            g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                            wd, characters);
            self.__assert_correct_info_files(wd, 2, 1);

    def test_generate_infos_two_words(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '(你好)(高興）';
            g = Generator(self.makemeahanzi_path)
            g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                            wd, characters);
            self.__assert_correct_info_files(wd, 4, 2);

    def test_generate_infos_ignores_whitespace(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '你 好\n(高 興）';
            g = Generator(self.makemeahanzi_path)
            g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                            wd, characters);
            self.__assert_correct_info_files(wd, 4, 1);

    def test_generate_infos_unknown_character(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '你好ř';
            with self.assertRaises(GenException):
                g = Generator(self.makemeahanzi_path)
                g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                                wd, characters);

    # expected: word with empty definition list
    def test_generate_infos_unknown_word(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '(你好號號)';
            g = Generator(self.makemeahanzi_path)
            g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                            wd, characters);
            self.__assert_correct_info_files(wd, 4, 1);

    def test_generate_infos_includes_radical_definition(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '打';
            g = Generator(self.makemeahanzi_path)
            g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                            wd, characters);

            with open(os.path.join(wd, CHARACTERS_FILE), 'r') as f:
                character_info = json.loads(f.readline());

            self.assertEqual('扌', character_info['radical']);
            self.assertEqual(['shǒu'], character_info['radical_pinyin']);
            self.assertEqual('hand', character_info['radical_definition']);
            self.assertEqual('扌', character_info['components'][0]['character']);
            self.assertEqual('shǒu', character_info['components'][0]['pinyin']);
            self.assertEqual('hand', character_info['components'][0]['definition']);
            self.assertEqual('丁', character_info['components'][1]['character']);
            self.assertEqual('dīng', character_info['components'][1]['pinyin']);
            self.assertEqual('male adult', \
                    character_info['components'][1]['definition']);

    def test_component_detail_text_separates_pinyin_and_definition(self):
        g = Generator(self.makemeahanzi_path)

        text = g._component_detail_text(component_info('扌', 'shǒu', 'hand'));

        self.assertEqual('扌 shǒu: hand', text);

    def test_generate_infos_from_pleco_export(self):
        with tempfile.TemporaryDirectory() as wd:
            pleco_export = '你好\tni3hao3\thello; hi\n' + \
                            '姓\txing4\tsurname; family name\n';
            g = Generator(self.makemeahanzi_path)
            warnings = g.generate_infos_from_pleco_export( \
                            self.makemeahanzi_path, wd, pleco_export);
            self.assertEqual([], warnings);
            self.__assert_correct_info_files(wd, 3, 1);

            with open(os.path.join(wd, CHARACTERS_FILE), 'r') as f:
                character_infos = [json.loads(line) for line in f.readlines()];
            self.assertEqual('你', character_infos[0]['character']);
            self.assertEqual(['ni3'], character_infos[0]['pinyin']);
            self.assertEqual('好', character_infos[1]['character']);
            self.assertEqual(['hao3'], character_infos[1]['pinyin']);
            self.assertEqual('姓', character_infos[2]['character']);
            self.assertEqual(['xing4'], character_infos[2]['pinyin']);
            self.assertEqual('surname; family name', \
                    character_infos[2]['definition']);

            with open(os.path.join(wd, WORDS_FILE), 'r') as f:
                word_infos = [json.loads(line) for line in f.readlines()];
            self.assertEqual(0, word_infos[0]['character_begin_index']);
            self.assertEqual(1, word_infos[0]['character_end_index']);
            self.assertEqual('nǐ hǎo', word_infos[0]['pinyin']);
            self.assertEqual(['hello', 'hi'], word_infos[0]['definition']);

    def test_spanning_translation_ignores_overlong_definition(self):
        g = Generator(self.makemeahanzi_path)
        word = Word(4, 5, ['this annotation is intentionally too long to fit ' + \
                'into the narrow page-spanning translation area']);

        translations = g._get_spanning_translations([], [word]);

        self.assertEqual('', translations[word].top_translation);

    def test_generate_infos_from_pleco_export_too_many_characters(self):
        with tempfile.TemporaryDirectory() as wd:
            pleco_export = '你' * 6001 + '\tni3\tdefinition\n';
            with self.assertRaises(GenException):
                g = Generator(self.makemeahanzi_path)
                g.generate_infos_from_pleco_export(self.makemeahanzi_path, \
                        wd, pleco_export);

    def test_generate_infos_invalid_makemeahanzi_path(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '你好';
            with self.assertRaises(Exception):
                g = Generator('i_dont_exist')
                g.generate_infos('i_dont_exist', self.cedict_path, \
                            wd, characters);

    def test_generate_infos_invalid_cedict_path(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '你好';
            with self.assertRaises(Exception):
                g = Generator(self.makemeahanzi_path)
                g.generate_infos(self.makemeahanzi_path, 'i_dont_exist', \
                            wd, characters);

    def test_generate_infos_no_characters(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '';
            with self.assertRaises(GenException):
                g = Generator(self.makemeahanzi_path)
                g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                                wd, characters);

    def test_generate_infos_too_many_characters(self):
        with tempfile.TemporaryDirectory() as wd:
            characters = '號' * 101;
            with self.assertRaises(GenException):
                g = Generator(self.makemeahanzi_path)
                g.generate_infos(self.makemeahanzi_path, self.cedict_path, \
                            wd, characters);

    def __assert_correct_info_files(self, working_directory, \
                                    expected_number_of_characters, \
                                    expected_number_of_words):
        wd = working_directory;
        self.__assert_correct_infos_file(os.path.join(wd, CHARACTERS_FILE), \
                                            expected_number_of_characters);
        self.__assert_correct_infos_file(os.path.join(wd, WORDS_FILE), \
                                            expected_number_of_words);

    def __assert_correct_infos_file(self, file_path, expected_number_of_infos):
        cnt = 0;
        with open(file_path, 'r') as f:
            while 1:
                line = f.readline();
                if line == '':
                    break;
                cnt += 1;
        self.assertEqual(expected_number_of_infos, cnt);

if __name__ == '__main__':
    unittest.main();
