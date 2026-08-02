import re


PINYIN_MARKS = {
    'a': ['ā', 'á', 'ǎ', 'à', 'a'],
    'e': ['ē', 'é', 'ě', 'è', 'e'],
    'i': ['ī', 'í', 'ǐ', 'ì', 'i'],
    'o': ['ō', 'ó', 'ǒ', 'ò', 'o'],
    'u': ['ū', 'ú', 'ǔ', 'ù', 'u'],
    'ü': ['ǖ', 'ǘ', 'ǚ', 'ǜ', 'ü'],
}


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


def _normalize_text(text):
    return re.sub(r'\s+', ' ', text).strip()
