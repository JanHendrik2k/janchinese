#!/usr/bin/python3
import os
from dataclasses import dataclass
from threading import Lock

from exceptions import GenException
from pinyin import convert_numbered_pinyin


@dataclass(frozen=True)
class DictionaryEntry:
    pinyin: str
    definition: list
    simplified: str

# Translator Chinese characters/words -> English
class Translator:
    _index_cache = {}
    _index_lock = Lock()

    def __init__(self, cedict_path):
        self.dictionary = None
        self.dictionary_path = os.path.abspath(os.path.join(cedict_path, 'data'))
        self.dictionary = open(self.dictionary_path, 'rb')
        self.line_offset = self._get_index(self.dictionary_path)

    def __del__(self):
        if self.dictionary != None:
            self.dictionary.close()

    # Returns a list of possible translations
    def translate(self, chinese):
        return self.lookup(chinese).definition

    def lookup(self, chinese):
        offset = self.line_offset.get(chinese)
        if offset == None:
            raise GenException('Word ' + chinese + ' was not found in dictionary')

        self.dictionary.seek(offset)
        line = self.dictionary.readline().decode('utf-8')
        return DictionaryEntry(
            self.__parse_pinyin(line),
            self.__parse_definition(line),
            self.__parse_simplified(line)
        )

    def to_simplified(self, chinese):
        try:
            return self.lookup(chinese).simplified
        except GenException:
            simplified = []
            for character in chinese:
                try:
                    simplified.append(self.lookup(character).simplified)
                except GenException:
                    simplified.append(character)
            return ''.join(simplified)

    @classmethod
    def _get_index(cls, dictionary_path):
        stat = os.stat(dictionary_path)
        signature = (stat.st_mtime_ns, stat.st_size)

        with cls._index_lock:
            cached = cls._index_cache.get(dictionary_path)
            if cached != None and cached[0] == signature:
                return cached[1]

            index = {}
            with open(dictionary_path, 'rb') as dictionary:
                while True:
                    offset = dictionary.tell()
                    raw_line = dictionary.readline()
                    if raw_line == b'':
                        break
                    if raw_line.startswith(b'#'):
                        continue

                    line = raw_line.decode('utf-8')
                    parts = line.split(' ', 2)
                    if len(parts) < 3:
                        continue
                    traditional, simplified = parts[0], parts[1]
                    index.setdefault(traditional, offset)
                    index.setdefault(simplified, offset)

            cls._index_cache[dictionary_path] = (signature, index)
            return index

    def __parse_pinyin(self, line):
        begin = line.find('[')
        end = line.find(']', begin + 1)
        if begin == -1 or end == -1:
            return ''
        return convert_numbered_pinyin(line[begin + 1:end])

    def __parse_simplified(self, line):
        parts = line.split(' ', 2)
        if len(parts) < 2:
            return ''
        return parts[1]

    # returns a list of possible translations
    def __parse_definition(self, line):
        substr = line[line.find('/')+1:line.rfind('/')];
        return substr.split('/');
