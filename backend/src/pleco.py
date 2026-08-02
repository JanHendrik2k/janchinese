import re

from exceptions import GenException
from pinyin import convert_numbered_pinyin
from word_manager import Word

MAX_PLECO_WORD_CHARACTERS = 10
MAX_DEFINITION_PARTS = 12
MAX_DEFINITION_PART_LENGTH = 45


class CharacterOverride:
    def __init__(self, pinyin, definition):
        self.pinyin = pinyin
        self.definition = definition


class PlecoWorksheetData:
    def __init__(self, characters, character_overrides, words, warnings):
        self.characters = characters
        self.character_overrides = character_overrides
        self.words = words
        self.warnings = warnings


def parse_pleco_export(export_text, character_is_available=None):
    if export_text == None or export_text.strip() == '':
        raise GenException('Pleco export is empty')

    single_character_overrides = _single_character_overrides(export_text)
    characters = []
    character_overrides = []
    words = []
    warnings = []

    for line_number, raw_line in enumerate(export_text.splitlines(), 1):
        line = raw_line.lstrip('\ufeff').strip()
        if line == '' or line.startswith('//'):
            continue

        parts = line.split('\t', 2)
        if len(parts) < 2:
            raise GenException(
                'Invalid Pleco export line ' + str(line_number) +
                ': expected tab-separated headword and pinyin'
            )

        headword = parts[0].strip()
        pinyin = _normalize_text(parts[1])
        definition = ''
        if len(parts) >= 3:
            definition = _normalize_definition(parts[2])
        else:
            warnings.append(
                'Line ' + str(line_number) +
                ': no definition found, using available defaults...'
            )
        hanzi = ''.join([c for c in headword if is_hanzi(c)])

        if hanzi == '':
            warnings.append(
                'Skipped Pleco line ' + str(line_number) +
                ' because the headword contains no Hanzi'
            )
            continue

        unavailable_characters = _unavailable_characters(
            hanzi,
            character_is_available
        )
        if len(unavailable_characters) > 0:
            warnings.append(
                'Line ' + str(line_number) + ': ' +
                ''.join(unavailable_characters) +
                ' is not available, skipping...'
            )
            continue

        begin_index = len(characters)
        characters.extend(hanzi)
        end_index = len(characters) - 1
        entry_character_overrides = _character_overrides_for_entry(
            hanzi,
            pinyin,
            definition,
            single_character_overrides
        )
        character_overrides.extend(entry_character_overrides)

        if len(hanzi) == 1:
            continue
        else:
            if len(hanzi) > MAX_PLECO_WORD_CHARACTERS:
                warnings.append(
                    'Skipped word definition for "' + headword +
                    '" because it is longer than ' +
                    str(MAX_PLECO_WORD_CHARACTERS) + ' Hanzi'
                )
            else:
                word_pinyin_parts = _split_pinyin_for_characters(
                    pinyin,
                    len(hanzi)
                )
                word_pinyin = pinyin
                if word_pinyin_parts != None:
                    word_pinyin = ' '.join(word_pinyin_parts)
                words.append(Word(
                    begin_index,
                    end_index,
                    _definition_parts(definition),
                    convert_numbered_pinyin(word_pinyin)
                ))

    if len(characters) == 0:
        raise GenException('Pleco export contains no Hanzi')

    return PlecoWorksheetData(
        ''.join(characters),
        character_overrides,
        words,
        warnings
    )


def _single_character_overrides(export_text):
    overrides = {}
    for raw_line in export_text.splitlines():
        line = raw_line.lstrip('\ufeff').strip()
        if line == '' or line.startswith('//'):
            continue

        parts = line.split('\t', 2)
        if len(parts) < 2:
            continue

        headword = parts[0].strip()
        hanzi = ''.join([c for c in headword if is_hanzi(c)])
        if len(hanzi) != 1:
            continue

        definition = ''
        if len(parts) >= 3:
            definition = _normalize_definition(parts[2])
        overrides[hanzi] = CharacterOverride(
            _normalize_text(parts[1]),
            _definition_for_character(definition)
        )
    return overrides


def _character_overrides_for_entry(hanzi, pinyin, definition, single_character_overrides):
    if len(hanzi) == 1:
        return [CharacterOverride(
            pinyin,
            _definition_for_character(definition)
        )]

    pinyin_parts = _split_pinyin_for_characters(pinyin, len(hanzi))
    overrides = []
    for index, character in enumerate(hanzi):
        character_override = single_character_overrides.get(character)
        character_pinyin = ''
        character_definition = ''
        if pinyin_parts != None:
            character_pinyin = pinyin_parts[index]
        elif character_override != None:
            character_pinyin = character_override.pinyin

        if character_override != None:
            character_definition = character_override.definition

        if character_pinyin != '' or character_definition != '':
            overrides.append(CharacterOverride(character_pinyin, character_definition))
        else:
            overrides.append(None)
    return overrides


def _split_pinyin_for_characters(pinyin, character_count):
    pinyin = _normalize_text(pinyin)
    if pinyin == '':
        return None

    numbered_parts = re.findall(r'[A-Za-züÜvV:]+[1-5]', pinyin)
    if len(numbered_parts) == character_count:
        return numbered_parts

    spaced_parts = [part for part in re.split(r'\s+', pinyin) if part != '']
    if len(spaced_parts) == character_count:
        return spaced_parts

    return None


def is_hanzi(character):
    codepoint = ord(character)
    return (
        codepoint == 0x3007 or
        0x3400 <= codepoint <= 0x4DBF or
        0x4E00 <= codepoint <= 0x9FFF or
        0xF900 <= codepoint <= 0xFAFF or
        0x20000 <= codepoint <= 0x2A6DF or
        0x2A700 <= codepoint <= 0x2B73F or
        0x2B740 <= codepoint <= 0x2B81F or
        0x2B820 <= codepoint <= 0x2CEAF
    )


def _unavailable_characters(hanzi, character_is_available):
    if character_is_available == None:
        return []

    unavailable = []
    for character in hanzi:
        if not character_is_available(character):
            unavailable.append(character)
    return unavailable


def _normalize_definition(definition):
    definition = re.sub(r'[\ue000-\uf8ff]', '', definition)
    return _normalize_text(definition)


def _normalize_text(text):
    return re.sub(r'\s+', ' ', text).strip()


def _definition_for_character(definition):
    parts = _definition_parts(definition)
    if len(parts) == 0:
        return ''
    return '; '.join(parts[:3])


def _definition_parts(definition):
    definition = _normalize_definition(definition)
    if definition == '':
        return []

    parts = []
    for semicolon_part in re.split(r'\s*;\s*', definition):
        for numbered_part in re.split(r'\s+(?=[2-9]\d*\s+)', semicolon_part):
            part = _strip_examples(numbered_part).strip()
            if part == '':
                continue
            parts.append(_shorten_definition_part(part))
            if len(parts) == MAX_DEFINITION_PARTS:
                break
        if len(parts) == MAX_DEFINITION_PARTS:
            break

    if len(parts) == 0:
        return [_shorten_definition_part(definition)]
    return parts


def _shorten_definition_part(part):
    if len(part) <= MAX_DEFINITION_PART_LENGTH:
        return part

    shortened = part[:MAX_DEFINITION_PART_LENGTH].rstrip()
    last_space = shortened.rfind(' ')
    if last_space > 20:
        shortened = shortened[:last_space]
    return shortened.rstrip(' ,;') + '...'


def _strip_examples(part):
    first_hanzi_index = -1
    for i, character in enumerate(part):
        if is_hanzi(character):
            first_hanzi_index = i
            break

    if first_hanzi_index <= 0:
        return part
    return part[:first_hanzi_index]
