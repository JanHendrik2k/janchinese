import io
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile

from anki_apkg import (
    convert_numbered_pinyin,
    generate_anki_apkg,
    generate_anki_apkg_from_details,
    parse_detail_anki_notes,
    parse_pleco_anki_notes,
)
from exceptions import GenException


class TestAnkiApkg(unittest.TestCase):
    CEDICT_PATH = '../cedict'

    def test_convert_numbered_pinyin_preserves_word_spacing(self):
        self.assertEqual('nǐ hǎo', convert_numbered_pinyin('ni3 hao3'))
        self.assertEqual('lǜ', convert_numbered_pinyin('lv4'))

    def test_parse_pleco_anki_notes_formats_fields_and_examples(self):
        notes = parse_pleco_anki_notes(
            '你好\tni3 hao3\thello; hi\n' +
            '中國\tzhong1 guo2\tChina 中國大陸 zhōngguó dàlù Chinese mainland\n' +
            '//Category heading\n'
        )

        self.assertEqual(2, len(notes))
        self.assertEqual('你好', notes[0].hanzi)
        self.assertEqual('nǐ hǎo', notes[0].pinyin)
        self.assertEqual('hello; hi', notes[0].definition)
        self.assertEqual('China', notes[1].definition)
        self.assertIn('<details>', notes[1].examples)
        self.assertIn('中國大陸', notes[1].examples)

    def test_parse_pleco_anki_notes_keeps_pinyin_exceptions_in_examples(self):
        notes = parse_pleco_anki_notes(
            '可笑\tke3xiao4\t' +
            'adjective 1 laughable; ridiculous; ludicrous; absurd; funny ' +
            '可笑不自量 kěxiào bù zìliàng ridiculously overrate oneself ' +
            '他说的话我觉得很可笑。 Tā shuō de huà wǒ juéde hěn kěxiào. What he said struck me as ridiculous. ' +
            '2 amusing; funny 可笑的剧情 kěxiào de jùqíng amusing plot\n'
        )

        self.assertEqual(
            '<i style="color: #9F8170;">SV</i> laughable; ridiculous; ludicrous; absurd; funny<br>\n' +
            'amusing; funny<br>\n',
            notes[0].definition
        )
        self.assertIn('Tā shuō de huà wǒ juéde hěn kěxiào.', notes[0].examples)
        self.assertIn('kěxiào de jùqíng', notes[0].examples)
        self.assertNotIn('<small>\nTā shuō\n', notes[0].examples)

    def test_parse_detail_anki_notes_builds_word_and_character_cards(self):
        notes = parse_detail_anki_notes({
            'characters': [
                {'character': '你', 'pinyin': 'nǐ', 'definition': 'you'},
                {'character': '好', 'pinyin': 'hǎo', 'definition': 'good'},
            ],
            'words': [
                {'characters': '你好', 'definition': ['hello', 'hi']},
            ],
        })

        self.assertEqual(3, len(notes))
        self.assertEqual('你好', notes[0].hanzi)
        self.assertEqual('nǐ hǎo', notes[0].pinyin)
        self.assertEqual('hello<br>\nhi', notes[0].definition)
        self.assertEqual('你', notes[1].hanzi)
        self.assertEqual('you', notes[1].definition)

    def test_parse_detail_anki_notes_prefers_edited_word_pinyin(self):
        notes = parse_detail_anki_notes({
            'characters': [
                {'character': '长', 'pinyin': 'cháng', 'definition': 'long'},
                {'character': '大', 'pinyin': 'dà', 'definition': 'big'},
            ],
            'words': [
                {'characters': '长大', 'pinyin': 'zhang3 da4', 'definition': ['to grow up']},
            ],
        })

        self.assertEqual('zhǎng dà', notes[0].pinyin)

    def test_generate_anki_apkg_writes_collection_and_media_manifest(self):
        package = generate_anki_apkg(
            '不錯\tbu4 cuo4\tnot bad\n' +
            '姓\txing4\tsurname\n',
            cedict_path=self.CEDICT_PATH
        )

        with zipfile.ZipFile(io.BytesIO(package.getvalue())) as archive:
            self.assertIn('collection.anki2', archive.namelist())
            self.assertEqual(b'{}', archive.read('media'))
            collection_bytes = archive.read('collection.anki2')

        db_path = _write_temp_collection(collection_bytes)
        try:
            connection = sqlite3.connect(db_path)
            try:
                notes_count = connection.execute('SELECT count(*) FROM notes').fetchone()[0]
                cards_count = connection.execute('SELECT count(*) FROM cards').fetchone()[0]
                fields = connection.execute('SELECT flds FROM notes ORDER BY id LIMIT 1').fetchone()[0]
                models = json.loads(connection.execute('SELECT models FROM col').fetchone()[0])
            finally:
                connection.close()
        finally:
            os.remove(db_path)

        self.assertEqual(2, notes_count)
        self.assertEqual(4, cards_count)
        self.assertEqual('不錯', fields.split('\x1f')[0])
        self.assertEqual('bù cuò', fields.split('\x1f')[1])
        self.assertEqual('不错', fields.split('\x1f')[6])
        model = models['1702011300001']
        self.assertEqual('pleco-to-anki', model['name'])
        for template in model['tmpls']:
            self.assertNotIn('{{tts ', template['qfmt'])
            self.assertIn('{{tts zh_CN:Audio}}', template['afmt'])

    def test_generate_anki_apkg_from_details_writes_reviewed_values(self):
        package = generate_anki_apkg_from_details({
            'title': 'Lesson 4',
            'characters': [
                {'character': '打', 'pinyin': 'dǎ', 'definition': 'to hit'},
                {'character': '球', 'pinyin': 'qiú', 'definition': 'ball'},
            ],
            'words': [
                {
                    'characters': '打球',
                    'pinyin': 'da3 qiu2',
                    'definition': ['to play ball', 'edited definition']
                },
            ],
        })
        connection, db_path = _open_collection_from_package(package)
        try:
            notes_count = connection.execute('SELECT count(*) FROM notes').fetchone()[0]
            cards_count = connection.execute('SELECT count(*) FROM cards').fetchone()[0]
            fields = connection.execute("SELECT flds FROM notes WHERE flds LIKE '打球%'").fetchone()[0]
            decks = connection.execute('SELECT decks FROM col').fetchone()[0]
        finally:
            connection.close()
            os.remove(db_path)

        self.assertEqual(3, notes_count)
        self.assertEqual(6, cards_count)
        self.assertEqual('dǎ qiú', fields.split('\x1f')[1])
        self.assertEqual('to play ball<br>\nedited definition', fields.split('\x1f')[2])
        self.assertIn('Lesson 4', decks)

    def test_generate_anki_apkg_rejects_empty_exports(self):
        with self.assertRaises(GenException):
            generate_anki_apkg('')


def _write_temp_collection(collection_bytes):
    fd, path = tempfile.mkstemp(suffix='.anki2')
    with os.fdopen(fd, 'wb') as collection:
        collection.write(collection_bytes)
    return path


def _open_collection_from_package(package):
    with zipfile.ZipFile(io.BytesIO(package.getvalue())) as archive:
        collection_bytes = archive.read('collection.anki2')
    db_path = _write_temp_collection(collection_bytes)
    return sqlite3.connect(db_path), db_path


if __name__ == '__main__':
    unittest.main()
