import hashlib
import html
import io
import itertools
import json
import os
import re
import sqlite3
import tempfile
import time
import unicodedata
import zipfile
from dataclasses import dataclass

from exceptions import GenException
from pleco import is_hanzi


FIELD_SEPARATOR = '\x1f'
DECK_ID = 1610448218544
MODEL_ID = 1702011300001
MODEL_NAME = 'pleco-to-anki'
DECK_NAME = 'Pleco Vocabulary'
MAX_ANKI_NOTES = 5000

BASE91_TABLE = [
    'a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm',
    'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z',
    'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M',
    'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z',
    '0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '!', '#', '$',
    '%', '&', '(', ')', '*', '+', ',', '-', '.', '/', ':', ';', '<',
    '=', '>', '?', '@', '[', ']', '^', '_', '`', '{', '|', '}', '~'
]

PINYIN_MARKS = {
    'a': ['ā', 'á', 'ǎ', 'à', 'a'],
    'e': ['ē', 'é', 'ě', 'è', 'e'],
    'i': ['ī', 'í', 'ǐ', 'ì', 'i'],
    'o': ['ō', 'ó', 'ǒ', 'ò', 'o'],
    'u': ['ū', 'ú', 'ǔ', 'ù', 'u'],
    'ü': ['ǖ', 'ǘ', 'ǚ', 'ǜ', 'ü'],
}

PINYIN_EXCEPTIONAL_CASES = {
    '∼',
    'le', 'de', 'ge', 'ba', 'zhe', 'le,',
    'de,', 'ge,', 'le.', 'de.', 'ge.',
    'ba,', 'zhe,', 'ba.', 'zhe.', 'ba?',
    'ma?', 'zi', 'o', 'er', 'er,',
    'r', 'r,', 'r?',
    'ne', 'ne.', 'ya!', 'ya.',
}

KEYWORD_REPLACEMENTS = {
    'verb': '<i style="color: #9F8170;" >v.</i>',
    'noun': '<i style="color: #9F8170;">n.</i>',
    'adjective': '<i style="color: #9F8170;">SV</i>',
    'adverb': '<i style="color: #9F8170;">adv.</i>',
    'idiom': '<i style="color: #9F8170;">IE</i>',
    '(Tw)': '<i style="color: #9F8170;">(TW)</i>',
    '(coll.)': '<i style="color: #9F8170;">(coll.)</i>',
    '(slang)': '<i style="color: #9F8170;">(slang)</i>',
    'abbr. for': '<div style="color: #9F8170;">abbr. for</div>',
    'onomatopoeia': '<div style="color: #9F8170;">onomatopoeia</div>',
    '(old)': '<div style="color: #9F8170;">(old)</div>',
}

APKG_SCHEMA = '''
CREATE TABLE col (
  id integer primary key,
  crt integer not null,
  mod integer not null,
  scm integer not null,
  ver integer not null,
  dty integer not null,
  usn integer not null,
  ls integer not null,
  conf text not null,
  models text not null,
  decks text not null,
  dconf text not null,
  tags text not null
);
CREATE TABLE notes (
  id integer primary key,
  guid text not null,
  mid integer not null,
  mod integer not null,
  usn integer not null,
  tags text not null,
  flds text not null,
  sfld integer not null,
  csum integer not null,
  flags integer not null,
  data text not null
);
CREATE TABLE cards (
  id integer primary key,
  nid integer not null,
  did integer not null,
  ord integer not null,
  mod integer not null,
  usn integer not null,
  type integer not null,
  queue integer not null,
  due integer not null,
  ivl integer not null,
  factor integer not null,
  reps integer not null,
  lapses integer not null,
  left integer not null,
  odue integer not null,
  odid integer not null,
  flags integer not null,
  data text not null
);
CREATE TABLE revlog (
  id integer primary key,
  cid integer not null,
  usn integer not null,
  ease integer not null,
  ivl integer not null,
  lastIvl integer not null,
  factor integer not null,
  time integer not null,
  type integer not null
);
CREATE TABLE graves (
  usn integer not null,
  oid integer not null,
  type integer not null
);
CREATE INDEX ix_notes_usn on notes (usn);
CREATE INDEX ix_cards_usn on cards (usn);
CREATE INDEX ix_revlog_usn on revlog (usn);
CREATE INDEX ix_cards_nid on cards (nid);
CREATE INDEX ix_cards_sched on cards (did, queue, due);
CREATE INDEX ix_revlog_cid on revlog (cid);
CREATE INDEX ix_notes_csum on notes (csum);
'''


@dataclass
class AnkiNote:
    hanzi: str
    pinyin: str
    definition: str
    examples: str


def generate_anki_apkg(pleco_export, deck_name=DECK_NAME):
    notes = parse_pleco_anki_notes(pleco_export)
    return generate_anki_apkg_from_notes(notes, deck_name)


def generate_anki_apkg_from_details(details, deck_name=DECK_NAME):
    notes = parse_detail_anki_notes(details)
    deck_title = _normalize_text(str(details.get('title') or '')) if isinstance(details, dict) else ''
    if deck_title != '':
        deck_name = deck_title
    return generate_anki_apkg_from_notes(notes, deck_name)


def generate_anki_apkg_from_notes(notes, deck_name=DECK_NAME):
    if len(notes) == 0:
        raise GenException('No flashcards to export')

    timestamp = time.time()
    id_generator = itertools.count(int(timestamp * 1000))

    db_fd, db_path = tempfile.mkstemp(suffix='.anki2')
    os.close(db_fd)
    try:
        connection = sqlite3.connect(db_path)
        try:
            cursor = connection.cursor()
            _write_collection(cursor, deck_name, timestamp)
            _write_notes(cursor, notes, timestamp, id_generator)
            connection.commit()
        finally:
            connection.close()

        package = io.BytesIO()
        with zipfile.ZipFile(package, 'w') as archive:
            archive.write(db_path, 'collection.anki2')
            archive.writestr('media', json.dumps({}))
        package.seek(0)
        return package
    finally:
        try:
            os.remove(db_path)
        except OSError:
            pass


def parse_pleco_anki_notes(pleco_export):
    if pleco_export == None or pleco_export.strip() == '':
        raise GenException('Pleco export is empty')

    notes = []
    for line_number, raw_line in enumerate(pleco_export.splitlines(), 1):
        line = raw_line.lstrip('\ufeff').strip()
        if line == '' or line.startswith('//'):
            continue

        parts = line.split('\t', 2)
        if len(parts) < 2:
            raise GenException(
                'Invalid Pleco export line ' + str(line_number) +
                ': expected tab-separated headword and pinyin'
            )

        headword = _normalize_text(parts[0])
        if not _contains_hanzi(headword):
            continue

        pinyin = convert_numbered_pinyin(_normalize_text(parts[1]))
        information = _normalize_definition(parts[2]) if len(parts) >= 3 else ''
        definition, examples = _format_definition_and_examples(information)
        notes.append(AnkiNote(
            html.escape(headword),
            html.escape(pinyin),
            definition,
            examples
        ))

        if len(notes) > MAX_ANKI_NOTES:
            raise GenException(
                'Maximum number of Anki notes exceeded (' +
                str(len(notes)) + '/' + str(MAX_ANKI_NOTES) + ')'
            )

    if len(notes) == 0:
        raise GenException('Pleco export contains no Hanzi flashcards')

    return notes


def parse_detail_anki_notes(details):
    if not isinstance(details, dict):
        raise GenException('Invalid Anki flashcard details')

    characters = details.get('characters') or []
    words = details.get('words') or []
    if not isinstance(characters, list) or not isinstance(words, list):
        raise GenException('Invalid Anki flashcard details')

    character_lookup = _character_pinyin_lookup(characters)
    notes = []
    seen = set()

    for word in words:
        if not isinstance(word, dict):
            continue
        term = _normalize_text(str(word.get('characters') or ''))
        if term == '' or not _contains_hanzi(term) or term in seen:
            continue

        definitions = word.get('definition') or []
        if not isinstance(definitions, list):
            definitions = [definitions]
        definition = _definition_from_parts(definitions)
        notes.append(AnkiNote(
            html.escape(term),
            html.escape(_pinyin_for_term(term, character_lookup)),
            definition,
            ''
        ))
        seen.add(term)

    for info in characters:
        if not isinstance(info, dict):
            continue
        character = _normalize_text(str(info.get('character') or ''))
        if character == '' or not _contains_hanzi(character) or character in seen:
            continue

        notes.append(AnkiNote(
            html.escape(character),
            html.escape(_normalize_text(str(info.get('pinyin') or ''))),
            html.escape(_normalize_text(str(info.get('definition') or ''))),
            ''
        ))
        seen.add(character)

    if len(notes) == 0:
        raise GenException('No character or word details found for Anki export')
    if len(notes) > MAX_ANKI_NOTES:
        raise GenException(
            'Maximum number of Anki notes exceeded (' +
            str(len(notes)) + '/' + str(MAX_ANKI_NOTES) + ')'
        )
    return notes


def _character_pinyin_lookup(characters):
    lookup = {}
    for info in characters:
        if not isinstance(info, dict):
            continue
        character = _normalize_text(str(info.get('character') or ''))
        pinyin = _normalize_text(str(info.get('pinyin') or ''))
        if character != '' and pinyin != '':
            lookup.setdefault(character, pinyin)
    return lookup


def _pinyin_for_term(term, character_lookup):
    pinyins = []
    for character in term:
        pinyin = character_lookup.get(character)
        if pinyin:
            pinyins.append(pinyin)
    return ' '.join(pinyins)


def _definition_from_parts(parts):
    cleaned = []
    for part in parts:
        value = _normalize_text(str(part or ''))
        if value != '':
            cleaned.append(html.escape(value))
    return '<br>\n'.join(cleaned)


def convert_numbered_pinyin(text):
    if text == '':
        return ''

    def replace_match(match):
        return _convert_pinyin_syllable(match.group(1), match.group(2))

    converted = re.sub(r'([A-Za-züÜvV:]+)([1-5])', replace_match, text)
    return _normalize_text(converted)


def _convert_pinyin_syllable(syllable, tone):
    letters = syllable.lower().replace('u:', 'ü').replace('v', 'ü')
    vowels = [letter for letter in letters if letter in PINYIN_MARKS]
    if len(vowels) == 0:
        return letters

    if 'a' in vowels:
        tone_vowel = 'a'
    elif 'o' in vowels:
        tone_vowel = 'o'
    elif 'e' in vowels:
        tone_vowel = 'e'
    else:
        tone_vowel = vowels[-1]

    try:
        tone_index = int(tone) - 1
        marked_vowel = PINYIN_MARKS[tone_vowel][tone_index]
    except Exception:
        return letters

    return letters.replace(tone_vowel, marked_vowel, 1)


def _write_collection(cursor, deck_name, timestamp):
    cursor.executescript(APKG_SCHEMA)
    now = int(timestamp)
    now_ms = int(timestamp * 1000)
    cursor.execute(
        'INSERT INTO col VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (
            1,
            now,
            now_ms,
            now_ms,
            11,
            0,
            -1,
            0,
            json.dumps(_collection_config()),
            json.dumps({str(MODEL_ID): _model_json(timestamp)}),
            json.dumps({str(DECK_ID): _deck_json(deck_name)}),
            json.dumps({'1': _deck_config_json()}),
            json.dumps({})
        )
    )


def _write_notes(cursor, notes, timestamp, id_generator):
    tag = 'pleco::' + time.strftime('%Y-%m-%d', time.localtime(timestamp))
    for due, note in enumerate(notes, 1):
        note_id = next(id_generator)
        fields = [
            note.hanzi,
            note.pinyin,
            note.definition,
            note.examples,
            '',
            '',
            '',
        ]
        cursor.execute(
            'INSERT INTO notes VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (
                note_id,
                guid_for(*fields),
                MODEL_ID,
                int(timestamp),
                -1,
                ' ' + tag + ' ',
                FIELD_SEPARATOR.join(fields),
                note.hanzi,
                _checksum(note.hanzi),
                0,
                ''
            )
        )
        _write_card(cursor, next(id_generator), note_id, 0, timestamp, due)
        if note.definition.strip() != '':
            _write_card(cursor, next(id_generator), note_id, 1, timestamp, due)


def _write_card(cursor, card_id, note_id, ordinal, timestamp, due):
    cursor.execute(
        'INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (
            card_id,
            note_id,
            DECK_ID,
            ordinal,
            int(timestamp),
            -1,
            0,
            0,
            due,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            ''
        )
    )


def _collection_config():
    return {
        'activeDecks': [DECK_ID],
        'addToCur': True,
        'collapseTime': 1200,
        'curDeck': DECK_ID,
        'curModel': str(MODEL_ID),
        'dueCounts': True,
        'estTimes': True,
        'newBury': True,
        'newSpread': 0,
        'nextPos': 1,
        'sortBackwards': False,
        'sortType': 'noteFld',
        'timeLim': 0,
    }


def _deck_json(deck_name):
    return {
        'collapsed': False,
        'conf': 1,
        'desc': '',
        'dyn': 0,
        'extendNew': 0,
        'extendRev': 50,
        'id': DECK_ID,
        'lrnToday': [0, 0],
        'mod': 0,
        'name': deck_name,
        'newToday': [0, 0],
        'revToday': [0, 0],
        'timeToday': [0, 0],
        'usn': -1,
    }


def _deck_config_json():
    return {
        'autoplay': True,
        'id': 1,
        'lapse': {
            'delays': [10],
            'leechAction': 0,
            'leechFails': 8,
            'minInt': 1,
            'mult': 0,
        },
        'maxTaken': 60,
        'mod': 0,
        'name': 'Default',
        'new': {
            'bury': True,
            'delays': [1, 10],
            'initialFactor': 2500,
            'ints': [1, 4, 7],
            'order': 1,
            'perDay': 20,
            'separate': True,
        },
        'replayq': True,
        'rev': {
            'bury': True,
            'ease4': 1.3,
            'fuzz': 0.05,
            'ivlFct': 1,
            'maxIvl': 36500,
            'minSpace': 1,
            'perDay': 100,
        },
        'timer': 0,
        'usn': 0,
    }


def _model_json(timestamp):
    fields = [
        {'name': 'Hanzi', 'ord': 0, 'sticky': False, 'rtl': False, 'font': 'Arial', 'size': 25, 'media': []},
        {'name': 'Pinyin', 'ord': 1, 'sticky': False, 'rtl': False, 'font': 'Arial', 'size': 20, 'media': []},
        {'name': 'Definition', 'ord': 2, 'sticky': False, 'rtl': False, 'font': 'Arial', 'size': 20, 'media': []},
        {'name': 'Examples', 'ord': 3, 'sticky': False, 'rtl': False, 'font': 'Arial', 'size': 20, 'media': []},
        {'name': 'Spoonfed', 'ord': 4, 'sticky': False, 'rtl': False, 'font': 'Arial', 'size': 20, 'media': []},
        {'name': 'Picture', 'ord': 5, 'sticky': False, 'rtl': False, 'font': 'Arial', 'size': 20, 'media': []},
        {'name': 'Audio', 'ord': 6, 'sticky': False, 'rtl': False, 'font': 'Arial', 'size': 20, 'media': []},
    ]
    templates = [
        {
            'name': 'Recognition',
            'ord': 0,
            'qfmt': '<br><div class="chinese">{{Hanzi}}</div>',
            'afmt': '{{FrontSide}}<br><div class="pinyin">{{Pinyin}}</div><br><div class="definition">{{Definition}}</div><br><div class="example_sentence">{{Examples}}</div>',
            'bqfmt': '',
            'bafmt': '',
            'did': None,
            'bfont': '',
            'bsize': 0,
        },
        {
            'name': 'Recall',
            'ord': 1,
            'qfmt': '<br><div class="definition">{{Definition}}</div>',
            'afmt': '{{FrontSide}}<br><div class="pinyin">{{Pinyin}}</div><br><div class="chinese">{{Hanzi}}</div><br><div class="example_sentence">{{Examples}}</div>',
            'bqfmt': '',
            'bafmt': '',
            'did': None,
            'bfont': '',
            'bsize': 0,
        },
    ]
    return {
        'css': _card_css(),
        'did': DECK_ID,
        'flds': fields,
        'id': str(MODEL_ID),
        'latexPost': '\\end{document}',
        'latexPre': '\\documentclass[12pt]{article}\n\\special{papersize=3in,5in}\n\\usepackage[utf8]{inputenc}\n\\usepackage{amssymb,amsmath}\n\\pagestyle{empty}\n\\setlength{\\parindent}{0in}\n\\begin{document}\n',
        'latexsvg': False,
        'mod': int(timestamp),
        'name': MODEL_NAME,
        'req': [[0, 'any', [0]], [1, 'any', [2]]],
        'sortf': 0,
        'tags': [],
        'tmpls': templates,
        'type': 0,
        'usn': -1,
        'vers': [],
    }


def _card_css():
    return '''
.card {
  box-sizing: border-box;
  margin: 0 auto;
  max-width: 800px;
  font-family: Helvetica, Arial, sans-serif;
  font-size: 22px;
  text-align: center;
  color: #171717;
  background-color: white;
  word-wrap: break-word;
}
.chinese {
  font-family: "Songti SC", "Noto Serif CJK SC", "DengXian", serif;
  font-size: 45px;
}
.definition {
  font-size: 22px;
  line-height: 1.45;
}
.pinyin {
  color: #64635f;
  font-size: 21px;
}
.example_sentence {
  display: inline-block;
  text-align: left;
  color: #8f2727;
  font-family: "Songti SC", "Noto Serif CJK SC", "DengXian", serif;
  font-size: 24px;
  line-height: 1.45;
}
.example_sentence small {
  color: #64635f;
}
'''


def _format_definition_and_examples(information):
    information = _suppress_cross_references(information)
    if information == '':
        return '', ''

    segments, types = _split_into_segments(information)
    segments, types = _find_example_sentences(segments, types)
    segments = _format_example_segments(segments, types)
    segments = _format_keyword_segments(segments, types)
    segments, types = _strip_number_segments(segments, types)
    segments, types = _join_keyword_segments(segments, types)
    segments = [_prettify_or_case(_strip_double_spaces(segment)) for segment in segments]
    definition, examples = _group_example_sentences(segments, types)
    return _build_string_from_segments(definition), _build_string_from_segments(examples)


def _build_hidden_example(chinese, pinyin, english):
    return (
        '<details><summary><big>\n' +
        html.escape(chinese) +
        '\n</big></summary><small>\n' +
        html.escape(convert_numbered_pinyin(pinyin)) +
        '\n<br></small>\n' +
        html.escape(english) +
        '\n<br></details><br>\n\n'
    )


def _build_string_from_segments(segments):
    if len(segments) == 0:
        return ''
    if len(segments) == 1 and isinstance(segments[0], str):
        return segments[0]

    text = ''
    for segment in segments:
        if isinstance(segment, list):
            text += ''.join(segment)
        else:
            text += segment
        text += '<br>\n'
    return text


def _group_example_sentences(segments, types):
    definition = []
    examples = []
    for segment, segment_type in zip(segments, types):
        if segment_type == 'example':
            examples.append(segment)
        else:
            definition.append(segment)
    return definition, examples


def _find_example_sentences(segments, types):
    found = _identify_example_sentences(types)
    new_segments = []
    new_types = []
    index = 0

    while index < len(segments) - 2:
        if found[index]:
            new_segments.append([segments[index], segments[index + 1], segments[index + 2]])
            new_types.append('example')
            types[index + 1] = ''
            types[index + 2] = ''
            index += 3
            continue

        if types[index] != '':
            new_segments.append(segments[index])
            new_types.append(types[index])
        index += 1

    while index < len(segments):
        if types[index] != '':
            new_segments.append(segments[index])
            new_types.append(types[index])
        index += 1

    return new_segments, new_types


def _identify_example_sentences(types):
    if len(types) < 3:
        return [False for _ in types]

    found = []
    for index in range(len(types) - 2):
        found.append(
            types[index] == 'chinese' and
            types[index + 1] == 'pinyin' and
            types[index + 2] == 'english'
        )
    return found


def _format_example_segments(segments, types):
    formatted = []
    for segment, segment_type in zip(segments, types):
        if segment_type == 'example':
            formatted.append(_build_hidden_example(segment[0], segment[1], segment[2]))
        else:
            formatted.append(html.escape(segment))
    return formatted


def _format_keyword_segments(segments, types):
    formatted = []
    for segment, segment_type in zip(segments, types):
        if segment_type == 'keyword':
            formatted.append(KEYWORD_REPLACEMENTS[html.unescape(segment)])
        else:
            formatted.append(segment)
    return formatted


def _strip_number_segments(segments, types):
    new_segments = []
    new_types = []
    for segment, segment_type in zip(segments, types):
        if segment_type != 'number':
            new_segments.append(segment)
            new_types.append(segment_type)
    return new_segments, new_types


def _join_keyword_segments(segments, types):
    if len(segments) < 2:
        return segments, types

    new_segments = []
    new_types = []
    index = 0
    while index < len(segments):
        segment = segments[index]
        segment_type = types[index]
        if segment_type == 'keyword' and index + 1 < len(segments) and types[index + 1] == 'english':
            new_segments.append(segment + ' ' + segments[index + 1])
            new_types.append('english')
            index += 2
            continue

        new_segments.append(segment)
        new_types.append(segment_type)
        index += 1

    return new_segments, new_types


def _strip_double_spaces(text):
    return text.replace('  ', ' ')


def _prettify_or_case(text):
    return text.replace('. or', '.<br><i>or </i>')


def _split_into_segments(text):
    words = text.split(' ')
    classified = [_classify_text(word) for word in words]
    segments = []
    types = []
    current_segment = []
    current_type = ''

    for word, word_type in zip(words, classified):
        if word == '':
            continue
        if len(current_segment) == 0:
            current_segment = [word]
            current_type = word_type
            continue
        if word_type == 'number' or word_type != current_type:
            segments.append(' '.join(current_segment))
            types.append(current_type)
            current_segment = [word]
            current_type = word_type
        else:
            current_segment.append(word)

    if len(current_segment) > 0:
        segments.append(' '.join(current_segment))
        types.append(current_type)

    return segments, types


def _classify_text(text):
    if _contains_hanzi(text):
        return 'chinese'
    if _is_pinyin(text):
        return 'pinyin'
    if html.unescape(text) in KEYWORD_REPLACEMENTS:
        return 'keyword'
    if _is_number(text):
        return 'number'
    return 'english'


def _is_pinyin(text):
    if text in PINYIN_EXCEPTIONAL_CASES:
        return True

    if re.search(r'[A-Za-züÜvV:]+[1-5]', text):
        return True

    normalized = unicodedata.normalize('NFD', text)
    return any(unicodedata.combining(character) for character in normalized)


def _is_number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def _suppress_cross_references(text):
    parts = text.split(' See ')
    if len(parts) == 1:
        return text

    cleaned = parts[0]
    for part in parts[1:]:
        sub_parts = part.split(' ')
        if len(sub_parts) > 1:
            cleaned += ' ' + ' '.join(sub_parts[1:])
    return cleaned


def _normalize_definition(definition):
    return _normalize_text(re.sub(r'[\ue000-\uf8ff]', '', definition))


def _normalize_text(text):
    return re.sub(r'\s+', ' ', text).strip()


def _contains_hanzi(text):
    return any(is_hanzi(character) for character in text)


def _checksum(value):
    return int(hashlib.sha1(value.encode('utf-8')).hexdigest()[:8], 16)


def guid_for(*values):
    hash_input = '__'.join(str(value) for value in values)
    digest = hashlib.sha256(hash_input.encode('utf-8')).digest()[:8]
    hash_int = 0
    for byte in digest:
        hash_int <<= 8
        hash_int += byte

    encoded = []
    while hash_int > 0:
        encoded.append(BASE91_TABLE[hash_int % len(BASE91_TABLE)])
        hash_int //= len(BASE91_TABLE)
    return ''.join(reversed(encoded))
