#!/usr/bin/python3

import json
import os
import math

import re
from enum import Enum
from cairosvg import svg2png
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.colors import CMYKColor
from spanning_translation import SpanningTranslation
from exceptions import GenException
from combine_and_shorten_definition import combine_and_shorten_definition
from word_manager import Word, WordManager
from pleco import parse_pleco_export
from worksheet_pdf import WorksheetRenderer, select_stroke_steps
from draw import draw_full_summation_curve, \
                    draw_vertical_text, \
                    draw_bottom_summation_curve, \
                    draw_opened_top_summation_curve, \
                    draw_top_summation_curve

PROGRAM_FULLNAME = 'JanChinese';
PROGRAM_WEBSITE = 'JanChinese.com';
MAKEMEAHANZI_NAME = 'Make Me a Hanzi';
CEDICT_NAME = 'CEDICT';
CHARACTERS_FILE = 'character_infos.json';
WORDS_FILE = 'word_infos.json';
SHEET_FILE = 'sheet.pdf';

PAGE_SIZE = A4;
CHARACTERS_PER_PAGE = 5;
GRID_OFFSET = 30;
RADICAL_HEIGHT = 30;
RADICAL_PINYIN_HEIGHT = 10;
RADICAL_DEFINITION_HEIGHT = 10;
RADICAL_INFO_HEIGHT = RADICAL_PINYIN_HEIGHT + RADICAL_DEFINITION_HEIGHT;
CHARACTERS_PER_ROW = 11;
CHARACTER_ROW_WIDTH = PAGE_SIZE[0]-2*GRID_OFFSET;
SQUARE_SIZE = CHARACTER_ROW_WIDTH/CHARACTERS_PER_ROW;
CHARACTER_ROW_HEIGHT = SQUARE_SIZE*2+RADICAL_HEIGHT+RADICAL_INFO_HEIGHT;
SQUARE_PADDING = SQUARE_SIZE/15;
RADICAL_PADDING = RADICAL_HEIGHT/10;
FONT_NAME = 'SourceHanSansTC-Normal'
FONT_SIZE = 13;
RADICAL_PINYIN_FONT_SIZE = 9;
RADICAL_DEFINITION_FONT_SIZE = 6.5;
COMPONENT_FONT_SIZE = 10;
COMPONENT_LABEL_FONT_SIZE = COMPONENT_FONT_SIZE;
COMPONENT_LINE_GAP = 18;
HEADER_FONT_SIZE = 20;
FOOTER_FONT_SIZE = 10;
PAGE_NUMBER_FONT_SIZE = 10;
TEXT_PADDING = SQUARE_SIZE/4;
DEFINITION_PADDING = TEXT_PADDING*2;
STROKE_SIZE = SQUARE_SIZE*0.5; # size of stroke order character
STROKE_PADDING = SQUARE_PADDING*0.3;
STROKES_W = CHARACTER_ROW_WIDTH - SQUARE_SIZE - TEXT_PADDING;
MAX_STROKES = math.floor(STROKES_W / (STROKE_SIZE+STROKE_PADDING));
HEADER_PADDING = 40;
NAME_OFFSET = 300;
SCORE_OFFSET = 150;
PAGE_NUMBER_X_OFFSET = 40;
PAGE_NUMBER_Y_OFFSET = 20;
MAX_INPUT_CHARACTERS = 100;
MAX_PLECO_INPUT_CHARACTERS = 6000;
MAX_TITLE_LENGTH = 20;
GRID_LINE_WIDTH = 0.75;
GUIDE_LINE_WIDTH = 0.45;
FIRST_CHARACTER_ROW_Y = PAGE_SIZE[1]-HEADER_PADDING-GRID_OFFSET/2;
WORD_FONT_SIZE = 11;
WORD_OFFSET = CHARACTER_ROW_HEIGHT/15;
SUMMATION_OFFSET = 3;
SUMMATION_FROM_X = GRID_OFFSET*0.4; # word summation
DEFINITION_SEPARATOR = ', ';
COMPONENT_SEPARATOR = ' + ';
MAX_COMPONENTS = 4;
IDS_ARITY = {
        '⿰': 2, '⿱': 2, '⿲': 3, '⿳': 3,
        '⿴': 2, '⿵': 2, '⿶': 2, '⿷': 2,
        '⿸': 2, '⿹': 2, '⿺': 2, '⿻': 2
};
UNKNOWN_COMPONENTS = '?？';
INK_COLOR = CMYKColor(0, 0, 0, 1);
GRID_COLOR = CMYKColor(0, 0, 0, 0.78);
GUIDE_COLOR = CMYKColor(0, 0, 0, 0.16);
MUTED_TEXT_COLOR = CMYKColor(0, 0, 0, 0.72);
LIGHT_TEXT_COLOR = CMYKColor(0, 0, 0, 0.52);
FUTURE_STROKE_COLOR = '#d5ddda';
MODEL_CHARACTER_COLOR = '#b7c1be';
STROKE_ORDER_COLORS = {
        'black': '#202020',
        'red': '#9f2a2a',
        'blue': '#2d5f8f',
        'green': '#2f6f58'
};

# TODO: rename to character
class character_info:
    def __init__(self, character, radical, pinyin, radical_pinyin, \
            definition, stroke_order, radical_definition='', components=None):
        self.character = character;
        self.radical = radical;
        self.pinyin = pinyin;
        self.radical_pinyin = radical_pinyin;
        self.radical_definition = radical_definition;
        self.components = components or [];
        self.definition = definition;
        self.stroke_order = stroke_order;

    def toJSON(self):
        return json.dumps(self, default=lambda o: o.__dict__, sort_keys=True);

class component_info:
    def __init__(self, character, pinyin='', definition=''):
        self.character = character;
        self.pinyin = pinyin;
        self.definition = definition;

def object_to_character_info(obj):
    return character_info(obj['character'], obj['radical'], obj['pinyin'], \
            obj['radical_pinyin'], obj['definition'], obj['stroke_order'], \
            obj.get('radical_definition', ''), \
            [object_to_component_info(component) for component in \
                    obj.get('components', [])]);

def object_to_component_info(obj):
    if isinstance(obj, str):
        return component_info(obj);
    return component_info(obj['character'], obj.get('pinyin', ''), \
            obj.get('definition', ''));

class Guide(Enum):
    NONE = 1
    STAR = 2
    CROSS = 3
    CROSS_STAR = 4
    CHARACTER = 5

class InMemoryDataset:
    def __init__(self, dataset_path):
        with open(dataset_path, 'r', encoding='utf8') as dataset:
            self.dict = {}
            while 1:
                line = dataset.readline();
                if line == '':
                    break;
                value = json.loads(line);
                key = value['character']
                self.dict[key] = value

    def get_character_json(self, character):
        return self.dict.get(character, -1);

class Generator:
    def __init__(self, makemeahanzi_path):
        self._initialize_datasets(makemeahanzi_path);
        pdfmetrics.registerFont(TTFont(FONT_NAME, FONT_NAME + '.ttf'));

    def _initialize_datasets(self, dataset_path):
        self.dictionary_dataset = InMemoryDataset(dataset_path + '/dictionary.txt')
        self.graphics_dataset = InMemoryDataset(dataset_path + '/graphics.txt')

    def _retrieve_info(self, dataset_path, character):
        d = self.dictionary_dataset.get_character_json(character);
        g = self.graphics_dataset.get_character_json(character);

        if d == -1 or g == -1:
            return -1;

        try:
            radical = d['radical'];
            pinyin = d['pinyin'];

            r = self.dictionary_dataset.get_character_json(radical);

            if r == -1:
                return -1;

            radical_pinyin = r['pinyin'];
            radical_definition = r.get('definition', '');
            components = self._get_decomposition_components( \
                    d.get('decomposition', ''), character);
            definition = d['definition'];

            stroke_order = g['strokes'];
            return character_info(character, radical, pinyin, radical_pinyin, \
                    definition, stroke_order, radical_definition, components);
        except KeyError:
            raise GenException('Invalid dataset data for character ' + character);

    def _get_decomposition_components(self, decomposition, character):
        if decomposition == '':
            return [];

        node, index = self._parse_decomposition_node(decomposition, 0);
        if node == None or index != len(decomposition):
            return [];

        if isinstance(node, list):
            components = [];
            for child in node:
                components.extend(self._decomposition_leaf_components(child));
        else:
            components = [node];

        components = self._get_known_component_infos(components, character);
        if len(components) < 2:
            return [];
        return components[:MAX_COMPONENTS];

    def _parse_decomposition_node(self, decomposition, index):
        if index >= len(decomposition):
            return None, index;

        token = decomposition[index];
        index += 1;
        if token not in IDS_ARITY:
            return token, index;

        children = [];
        for i in range(IDS_ARITY[token]):
            child, index = self._parse_decomposition_node(decomposition, index);
            if child == None:
                return None, index;
            children.append(child);
        return children, index;

    def _decomposition_leaf_components(self, node):
        if isinstance(node, list):
            components = [];
            for child in node:
                components.extend(self._decomposition_leaf_components(child));
            return components;
        return [node];

    def _get_known_component_infos(self, components, character):
        result = [];
        for component in components:
            if component in UNKNOWN_COMPONENTS or component == character:
                continue;
            info = self.dictionary_dataset.get_character_json(component);
            if info == -1:
                continue;
            pinyin = self._first_or_empty(info.get('pinyin', []));
            definition = self._first_definition_part(info.get('definition', ''));
            if pinyin == '' or definition == '':
                continue;
            if self._component_already_in_result(result, component):
                continue;
            result.append(component_info(component, pinyin, definition));
        return result;

    def _first_or_empty(self, values):
        if len(values) == 0:
            return '';
        return values[0];

    def _first_definition_part(self, definition):
        definition = definition.replace(';', ',').split(',');
        for part in definition:
            part = part.strip();
            if part != '':
                return part;
        return '';

    def _component_already_in_result(self, components, character):
        for component in components:
            if component.character == character:
                return True;
        return False;

    def _has_character_info(self, makemeahanzi_path, character):
        try:
            return self._retrieve_info(makemeahanzi_path, character) != -1;
        except GenException:
            return False;
        
    def _create_character_svg(self, working_dir, character_info):
        self._create_stroke_svg(working_dir, character_info.character, character_info.stroke_order, \
                            len(character_info.stroke_order));

    def _create_radical_svg(self, dataset_path, working_dir, character_info):
        radical = character_info.radical;

        g = self.graphics_dataset.get_character_json(radical)
        if g == -1:
            raise GenException('Could not find data for radical ' + radical);
        stroke_order = g['strokes'];
        self._create_stroke_svg(working_dir, radical, stroke_order, \
                            len(stroke_order));

    def _create_stroke_svg(self, working_dir, filename, stroke_order, \
            stroke_number, stroke_color="black", \
            remaining_stroke_color=FUTURE_STROKE_COLOR):
        output = '<svg viewBox="0 0 128 128">' \
                '<g transform="scale(0.125, -0.125) translate(0, -900)">'
        for j in range(stroke_number, len(stroke_order)):
            output += '\n<path fill=\"' + remaining_stroke_color + \
                    '\" d=\"' + stroke_order[j] + '\"></path>';
        for j in range(0, stroke_number):
            output += '\n<path fill=\"' + stroke_color + '\" d=\"' + stroke_order[j] + '\"></path>';
        output += '</g>\n</svg>';
        with open(os.path.join(working_dir, filename + '.svg'), 'w') as svg:
            svg.write(output);

    def _create_stroke_order_svgs(self, working_dir, character_info, stroke_order_color):
        character = character_info.character;
        stroke_order = character_info.stroke_order;
        for i in range(0, len(stroke_order)+1):
            self._create_stroke_svg(working_dir, character + str(i), stroke_order, i, stroke_order_color);

    def _convert_svg_to_png(self, svg_path, png_path):
        quality = 180;
        with open(svg_path, 'r') as f:
            svg_data = '\n'.join(f.readlines());
        svg2png(bytestring=svg_data, write_to=png_path, \
                output_width=quality, output_height=quality);

    def _convert_svgs_to_pngs(self, working_dir):
        for file in self._list_files(working_dir, '.*\.svg'):
            file = os.path.join(working_dir, file[:-4]);
            self._convert_svg_to_png(file + '.svg', file + '.png');

    def delete_files(self, directory, pattern):
        for file in self._list_files(directory, pattern):
            os.remove(os.path.join(directory, file));

    def _list_files(self, directory, pattern):
        result = [];
        for f in os.listdir(directory):
            if re.match(pattern, f):
                result.append(f);
        return result;

    def _shorten_stroke_order(self, stroke_order, max_strokes):
        if len(stroke_order) <= max_strokes:
            return stroke_order;
        step = math.ceil(len(stroke_order) / max_strokes);
        new_stroke_order = [];
        for i in range(0, len(stroke_order), step):
            new_stroke_order.append(stroke_order[i]);
        if new_stroke_order[-1] != stroke_order[-1]:
            new_stroke_order.append(stroke_order[-1]);
        return new_stroke_order;

    def _draw_header(self, canvas, title, font_size, y):
        canvas.setFillColor(INK_COLOR);
        canvas.setFont(FONT_NAME, font_size);
        canvas.drawString(GRID_OFFSET, y, title);
        canvas.drawString(NAME_OFFSET, y, 'Name:');
        canvas.drawString(NAME_OFFSET + SCORE_OFFSET, y, 'Score:');

    def _draw_guide(self, canvas, x, y, guide, working_dir, character_info):
        if guide == Guide.CHARACTER:
            self._prefill_character(working_dir, canvas, x + SQUARE_PADDING, \
                                y - SQUARE_PADDING, \
                                character_info.character + '0.png');
            return;

        canvas.setDash(1, 2);
        canvas.setLineWidth(GUIDE_LINE_WIDTH);
        canvas.setStrokeColor(GUIDE_COLOR);

        if guide == Guide.STAR or guide == Guide.CROSS_STAR:
            x1 = x;
            y1 = y;
            x2 = x1 + SQUARE_SIZE;
            y2 = y - SQUARE_SIZE;
            canvas.line(x1, y1, x2, y2);
            canvas.line(x2, y1, x1, y2);
        if guide == Guide.CROSS or guide == Guide.CROSS_STAR:
            x1 = x;
            y1 = y - SQUARE_SIZE/2;
            x2 = x1 + SQUARE_SIZE;
            y2 = y1;
            canvas.line(x1, y1, x2, y2);
            x1 = x + SQUARE_SIZE/2;
            y1 = y;
            x2 = x1;
            y2 = y1 - SQUARE_SIZE;
            canvas.line(x1, y1, x2, y2);
            
        canvas.setDash();
        canvas.setLineWidth(GRID_LINE_WIDTH);
        canvas.setStrokeColor(GRID_COLOR);

    def _prefill_character(self, working_dir, canvas, x, y, filename):
        size = SQUARE_SIZE - 2*SQUARE_PADDING
        canvas.drawImage(os.path.join(working_dir, filename), \
                x, \
                y - size, \
                size, \
                size, mask='auto');

    def _draw_character_row(self, working_dir, canvas, character_info, y, guide): #TODO: refactor
        character_y = y - SQUARE_SIZE;
        radical_y = character_y - RADICAL_HEIGHT;
        radical_info_y = radical_y - RADICAL_INFO_HEIGHT

        # draw layout
        canvas.setLineWidth(GRID_LINE_WIDTH);
        canvas.setStrokeColor(GRID_COLOR);
        canvas.rect(GRID_OFFSET, radical_info_y, \
                SQUARE_SIZE, SQUARE_SIZE + RADICAL_HEIGHT + RADICAL_INFO_HEIGHT);
        canvas.rect(GRID_OFFSET+SQUARE_SIZE, radical_info_y, \
                CHARACTER_ROW_WIDTH-SQUARE_SIZE, SQUARE_SIZE + RADICAL_HEIGHT \
                + RADICAL_INFO_HEIGHT);
        for i in range(0, int(CHARACTER_ROW_WIDTH/SQUARE_SIZE)):
            canvas.rect(GRID_OFFSET + i*SQUARE_SIZE, \
                    radical_info_y - SQUARE_SIZE, SQUARE_SIZE, SQUARE_SIZE);
            self._draw_guide(canvas, GRID_OFFSET + i*SQUARE_SIZE, radical_info_y, guide, working_dir, character_info);

        if guide != Guide.CHARACTER:
            self._prefill_character(working_dir, canvas, GRID_OFFSET + SQUARE_PADDING, \
                                radical_info_y - SQUARE_PADDING, \
                                character_info.character + '0.png');

        # draw character
        character = os.path.join(working_dir, character_info.character + '.png');
        canvas.drawImage(character, \
                GRID_OFFSET + SQUARE_PADDING, \
                character_y + SQUARE_PADDING, \
                SQUARE_SIZE - 2*SQUARE_PADDING, \
                SQUARE_SIZE - 2*SQUARE_PADDING, mask='auto');

        # draw radical
        should_draw_radical = len(character_info.radical_pinyin) > 0;
        if should_draw_radical:
            radical_size = RADICAL_HEIGHT-2*RADICAL_PADDING;
            radical_x = GRID_OFFSET + (SQUARE_SIZE - radical_size)/2
            radical_y += RADICAL_PADDING;
            radical = os.path.join(working_dir, character_info.radical + '.png');
            canvas.drawImage(radical, \
                    radical_x, radical_y, radical_size, radical_size, mask='auto');

        # draw radical pinyin and meaning
        self._draw_radical_info(canvas, character_info, radical_info_y);

        # draw pinyin
        canvas.setFillColor(INK_COLOR);
        canvas.setFont(FONT_NAME, FONT_SIZE);
        pinyin = character_info.pinyin[0];
        pinyin_w = stringWidth(pinyin, FONT_NAME, FONT_SIZE);
        pinyin_h = FONT_SIZE*0.8; # TODO
        pinyin_x = GRID_OFFSET + SQUARE_SIZE + TEXT_PADDING;
        pinyin_y = y - TEXT_PADDING - pinyin_h;
        canvas.drawString(pinyin_x, pinyin_y, pinyin);

        # draw definition
        definition_x = pinyin_x + pinyin_w + DEFINITION_PADDING;
        definition_y = pinyin_y;
        max_w = CHARACTER_ROW_WIDTH - SQUARE_SIZE - TEXT_PADDING \
                - pinyin_w - DEFINITION_PADDING - TEXT_PADDING;
        definition = character_info.definition.replace(';',',').split(',');
        definition = combine_and_shorten_definition(definition, \
                        DEFINITION_SEPARATOR, \
                        max_w, FONT_NAME, FONT_SIZE).text;
        canvas.setFillColor(MUTED_TEXT_COLOR);
        canvas.drawString(definition_x, definition_y, definition);

        # draw stroke order
        character = character_info.character;
        stroke_y = y - TEXT_PADDING - pinyin_h - TEXT_PADDING - STROKE_SIZE;
        stroke_x = pinyin_x;
        stroke_order = sorted(self._list_files(working_dir, character + '.*\.png'))[2:];
        stroke_order = [x[1:-4] for x in stroke_order];
        stroke_order = sorted([int(x) for x in stroke_order]); # sort numerically
        stroke_order = self._shorten_stroke_order(stroke_order, MAX_STROKES);
        for stroke in stroke_order:
            stroke = os.path.join(working_dir, character + str(stroke) + '.png');
            canvas.drawImage(stroke, \
                    stroke_x, stroke_y, STROKE_SIZE, STROKE_SIZE, mask='auto');
            stroke_x += STROKE_SIZE + 2*STROKE_PADDING;

        # draw components
        components_y = stroke_y - COMPONENT_LINE_GAP - COMPONENT_FONT_SIZE;
        components_w = CHARACTER_ROW_WIDTH - SQUARE_SIZE - 2*TEXT_PADDING;
        self._draw_components(canvas, character_info, pinyin_x, \
                components_y, components_w);

    def _draw_components(self, canvas, character_info, x, y, max_w):
        components = [component for component in character_info.components \
                if component.pinyin != '' and component.definition != ''];
        label = 'parts';
        label_w = stringWidth(label, FONT_NAME, COMPONENT_LABEL_FONT_SIZE);
        text_x = x + label_w + 5;
        text_w = max_w - label_w - 5;

        while len(components) >= 2:
            text = COMPONENT_SEPARATOR.join( \
                    [self._component_detail_text(component) for component in \
                            components]);
            if stringWidth(text, FONT_NAME, COMPONENT_FONT_SIZE) <= text_w:
                canvas.setFillColor(LIGHT_TEXT_COLOR);
                canvas.setFont(FONT_NAME, COMPONENT_LABEL_FONT_SIZE);
                canvas.drawString(x, y + 1, label);
                canvas.setFillColor(MUTED_TEXT_COLOR);
                canvas.setFont(FONT_NAME, COMPONENT_FONT_SIZE);
                canvas.drawString(text_x, y, text);
                return True;
            components.pop();
        return False;

    def _component_detail_text(self, component):
        return component.character + ' ' + component.pinyin + ': ' + \
                component.definition;

    def _draw_radical_info(self, canvas, character_info, radical_info_y):
        if len(character_info.radical_pinyin) > 0:
            radical_pinyin = character_info.radical_pinyin[0];
            self._draw_centered_text(canvas, radical_pinyin, \
                    RADICAL_PINYIN_FONT_SIZE, radical_info_y + \
                    RADICAL_DEFINITION_HEIGHT + 1, MUTED_TEXT_COLOR);

        radical_definition = self._shorten_definition_for_width( \
                character_info.radical_definition, SQUARE_SIZE - 2*SQUARE_PADDING, \
                RADICAL_DEFINITION_FONT_SIZE);
        if radical_definition != '':
            self._draw_centered_text(canvas, radical_definition, \
                    RADICAL_DEFINITION_FONT_SIZE, radical_info_y + 2, \
                    LIGHT_TEXT_COLOR);

    def _draw_centered_text(self, canvas, text, font_size, y, color):
        canvas.setFillColor(color);
        canvas.setFont(FONT_NAME, font_size);
        text_w = stringWidth(text, FONT_NAME, font_size);
        text_x = GRID_OFFSET + (SQUARE_SIZE - text_w) / 2;
        canvas.drawString(text_x, y, text);

    def _shorten_definition_for_width(self, definition, max_w, font_size):
        definition = definition.replace(';', ',').split(',');
        definition = [text.strip() for text in definition if text.strip() != ''];
        return self._combine_definition_or_empty(definition, max_w, font_size);

    def _draw_footer(self, canvas, font_size, y):
        text1 = 'Created with ' + PROGRAM_FULLNAME;
        text2 = PROGRAM_WEBSITE;
        text2_w = stringWidth(text2, FONT_NAME, FOOTER_FONT_SIZE);
        text2_x = PAGE_SIZE[0]-GRID_OFFSET-text2_w;
        canvas.setFillColor(MUTED_TEXT_COLOR);
        canvas.setFont(FONT_NAME, font_size);
        canvas.drawString(GRID_OFFSET, y, text1);
        canvas.drawString(text2_x, y, text2);
        y -= 0.2*FONT_SIZE;
        canvas.linkURL('www.' + text2, (text2_x, y, \
                        text2_x + text2_w, y + 0.8*FONT_SIZE));

    def _draw_page_number(self, canvas, page_number, font_size):
        canvas.setFillColor(MUTED_TEXT_COLOR);
        canvas.setFont(FONT_NAME, font_size);
        canvas.drawString(PAGE_SIZE[0]-PAGE_NUMBER_X_OFFSET, PAGE_NUMBER_Y_OFFSET, \
                str(int(page_number)));

    def _draw_words(self, canvas, character_infos, words, page_number, spanning_map):
        page_index = page_number - 1;
        min_index = CHARACTERS_PER_PAGE * page_index;
        max_index = min_index + CHARACTERS_PER_PAGE - 1;

        # draw bottom words
        for word in words:
            to = word.character_end_index;
            if word.character_begin_index < min_index and \
                to >= min_index and to <= max_index:
                self._draw_bottom_word(canvas, to % CHARACTERS_PER_PAGE, \
                                spanning_map[word].bottom_translation);

        # draw full words
        for word in words:
            begin = word.character_begin_index;
            end = word.character_end_index;
            if begin >= min_index and begin <= max_index and \
                end >= min_index and end <= max_index:
                self._draw_full_word(canvas, begin % CHARACTERS_PER_PAGE, \
                                end % CHARACTERS_PER_PAGE, word);

        # draw top words
        for word in words:
            begin = word.character_begin_index;
            if word.character_end_index > max_index and \
                begin >= min_index and begin <= max_index:
                self._draw_top_word(canvas, begin % CHARACTERS_PER_PAGE, \
                                spanning_map[word].top_translation);

    def _draw_top_word(self, canvas, begin_index, top_translation):
        yto = FIRST_CHARACTER_ROW_Y - begin_index*CHARACTER_ROW_HEIGHT;
        yto_word = yto - WORD_OFFSET;
        ymid = int(yto_word/2);
        if top_translation == '':
            canvas.setStrokeColor(GRID_COLOR);
            canvas.setLineWidth(GRID_LINE_WIDTH);
            draw_opened_top_summation_curve(canvas, \
                                            SUMMATION_FROM_X+SUMMATION_OFFSET, \
                                            SUMMATION_OFFSET, GRID_OFFSET, \
                                            yto);
            return;
        canvas.setFillColor(MUTED_TEXT_COLOR);
        draw_vertical_text(canvas, FONT_NAME, WORD_FONT_SIZE, SUMMATION_FROM_X, \
                            ymid, top_translation);
        canvas.setStrokeColor(GRID_COLOR);
        canvas.setLineWidth(GRID_LINE_WIDTH);
        draw_top_summation_curve(canvas,
                                    SUMMATION_FROM_X+SUMMATION_OFFSET, \
                                    SUMMATION_OFFSET, GRID_OFFSET, \
                                    yto);

    def _draw_bottom_word(self, canvas, end_index, bottom_translation):
        yfrom = FIRST_CHARACTER_ROW_Y - (end_index+1)*CHARACTER_ROW_HEIGHT;
        yfrom_word = yfrom + WORD_OFFSET;
        ymid = PAGE_SIZE[1] - int((PAGE_SIZE[1]-yfrom_word)/2);
        canvas.setFillColor(MUTED_TEXT_COLOR);
        draw_vertical_text(canvas, FONT_NAME, WORD_FONT_SIZE, \
                            SUMMATION_FROM_X, ymid, bottom_translation);
        canvas.setStrokeColor(GRID_COLOR);
        canvas.setLineWidth(GRID_LINE_WIDTH);
        draw_bottom_summation_curve(canvas, SUMMATION_FROM_X+SUMMATION_OFFSET, \
                                    yfrom, GRID_OFFSET, \
                                    PAGE_SIZE[1]-SUMMATION_OFFSET);

    def _draw_full_word(self, canvas, begin_index, end_index, word):
        h = CHARACTER_ROW_HEIGHT*(end_index-begin_index+1);
        h_word = h-2*WORD_OFFSET;
        yto = FIRST_CHARACTER_ROW_Y-begin_index*CHARACTER_ROW_HEIGHT;
        ymid = yto-WORD_OFFSET-h_word/2;
        text = self._combine_definition_or_empty(word.definition, h, \
                                                WORD_FONT_SIZE);
        canvas.setFillColor(MUTED_TEXT_COLOR);
        draw_vertical_text(canvas, FONT_NAME, WORD_FONT_SIZE, \
                                    SUMMATION_FROM_X, ymid, text);
        canvas.setStrokeColor(GRID_COLOR);
        canvas.setLineWidth(GRID_LINE_WIDTH);
        draw_full_summation_curve(canvas, SUMMATION_FROM_X+SUMMATION_OFFSET, \
                                    yto-h, GRID_OFFSET, yto);

    def _combine_definition_or_empty(self, definition, max_w, font_size):
        try:
            return combine_and_shorten_definition(definition, \
                                                    DEFINITION_SEPARATOR, \
                                                    max_w, \
                                                    FONT_NAME, font_size).text;
        except GenException:
            return '';
    
    # TODO: this should return list of words not found
    # and main should display them as warnings
    def generate_infos(self, makemeahanzi_path, cedict_path, working_dir, characters):
        characters = ''.join(characters.split());
        if ( len(characters) == 0 ):
            raise GenException('No characters provided');
        manager = WordManager(characters, cedict_path);
        characters = manager.get_characters();
        words = manager.get_words();
        if len(characters) > MAX_INPUT_CHARACTERS:
            raise GenException('Maximum number of characters exceeded (' + \
                    str(len(characters)) + \
                    '/' + str(MAX_INPUT_CHARACTERS) + ')');

        self._generate_character_infos(working_dir, characters, makemeahanzi_path);
        self._generate_word_infos(working_dir, words);

    def generate_infos_from_pleco_export(self, makemeahanzi_path, working_dir, pleco_export):
        data = parse_pleco_export(pleco_export, \
                lambda character: self._has_character_info(makemeahanzi_path, character));
        if len(data.characters) > MAX_PLECO_INPUT_CHARACTERS:
            raise GenException('Maximum number of Pleco characters exceeded (' + \
                    str(len(data.characters)) + \
                    '/' + str(MAX_PLECO_INPUT_CHARACTERS) + ')');

        self._generate_character_infos(working_dir, data.characters, \
                makemeahanzi_path, data.character_overrides);
        self._generate_word_infos(working_dir, data.words);
        return data.warnings;

    def _generate_character_infos(self, working_dir, characters, makemeahanzi_path, \
            character_overrides=None):
        with open(os.path.join(working_dir, CHARACTERS_FILE), 'w') as cf:
            for i in range(len(characters)):
                character = characters[i];
                info = self._retrieve_info(makemeahanzi_path, character);
                if info == -1:
                    raise GenException('Could not find data for character ' + \
                            character);
                if character_overrides != None and character_overrides[i] != None:
                    override = character_overrides[i];
                    if override.pinyin != '':
                        info.pinyin = [override.pinyin];
                    if override.definition != '':
                        info.definition = override.definition;
                j = info.toJSON();
                cf.write(j + '\n');

    def _generate_word_infos(self, working_dir, words):
        with open(os.path.join(working_dir, WORDS_FILE), 'w') as wf:
            for word in words:
                j = word.toJSON();
                wf.write(j + '\n');

    def _load_data_from_json_file(self, working_dir, filename, parse_function):
        data = [];
        with open(os.path.join(working_dir, filename), 'r') as f:
            while 1:
                line = f.readline();
                if line == '':
                    break;
                j = json.loads(line);
                data.append(parse_function(j));
        return data;

    def _filter_out_words_with_empty_definition(self, words):
        filtered = [];
        for word in words:
            if len(word.definition) != 0:
                filtered.append(word);
        return filtered;

    # returns map from word to spanning translation
    # not all words have a spanning translation
    def _get_spanning_translations(self, characters, words):
        # TODO: combine_... may throw!
        spanning_translations = dict();

        words_with_spanning_translations = [];
        for word in words:
            from_page_idx = int(word.character_begin_index / CHARACTERS_PER_PAGE);
            to_page_idx = int(word.character_end_index / CHARACTERS_PER_PAGE);
            if from_page_idx == to_page_idx-1:
                words_with_spanning_translations.append(word);
        
        for word in words_with_spanning_translations:
            # bottom translation
            to_idx = word.character_end_index % CHARACTERS_PER_PAGE;
            yfrom = FIRST_CHARACTER_ROW_Y - (to_idx+1)*CHARACTER_ROW_HEIGHT + \
                    WORD_OFFSET;
            max_w = PAGE_SIZE[1]-yfrom;
            try:
                result = combine_and_shorten_definition(word.definition, \
                                                        DEFINITION_SEPARATOR, \
                                                        max_w, \
                                                        FONT_NAME, WORD_FONT_SIZE);
                bottom_translation = result.text;
                num_words = result.num_words;
            except GenException:
                bottom_translation = '';
                num_words = 0;

            # top translation
            orig_num_words = len(word.definition);
            if  orig_num_words == num_words:
                tr = SpanningTranslation('', bottom_translation);
                spanning_translations[word] = tr;
                continue;
            definition = word.definition[num_words:orig_num_words]; # rest
            from_idx = word.character_begin_index % CHARACTERS_PER_PAGE;
            max_w = FIRST_CHARACTER_ROW_Y-from_idx*CHARACTER_ROW_HEIGHT - \
                    WORD_OFFSET;
            top_translation = self._combine_definition_or_empty(definition, \
                                                    max_w, WORD_FONT_SIZE);
            tr = SpanningTranslation(top_translation, bottom_translation);
            spanning_translations[word] = tr;
        return spanning_translations;

    def _worksheet_stroke_color(self, stroke_order_color):
        color = STROKE_ORDER_COLORS.get(stroke_order_color);
        if color == None:
            raise GenException('Invalid stroke order color ' + stroke_order_color);
        return color;

    def _prepare_worksheet_assets(self, makemeahanzi_path, working_dir, info, \
            guide, stroke_order_color):
        try:
            self._create_character_svg(working_dir, info);
            self._create_radical_svg(makemeahanzi_path, working_dir, info);

            step_numbers = select_stroke_steps(len(info.stroke_order));
            for step_number in step_numbers:
                self._create_stroke_svg(working_dir, \
                        info.character + str(step_number), info.stroke_order, \
                        step_number, stroke_order_color);

            self._create_stroke_svg(working_dir, info.character + '0', \
                    info.stroke_order, 0, stroke_order_color, \
                    MODEL_CHARACTER_COLOR);

            self._convert_svgs_to_pngs(working_dir);
            guide_path = os.path.join(working_dir, info.character + '0.png');

            return {
                    'character': os.path.join(working_dir, \
                            info.character + '.png'),
                    'radical': os.path.join(working_dir, info.radical + '.png'),
                    'guide': guide_path,
                    'stroke_count': len(info.stroke_order),
                    'steps': [(step_number, os.path.join(working_dir, \
                            info.character + str(step_number) + '.png')) \
                            for step_number in step_numbers]
            };
        except Exception:
            self._cleanup_worksheet_assets(working_dir);
            raise;

    def _cleanup_worksheet_assets(self, working_dir):
        self.delete_files(working_dir, '.*\.svg');
        self.delete_files(working_dir, '.*\.png');

    def generate_sheet(self, makemeahanzi_path, working_dir, title, guide, stroke_order_color):
        if len(title) > MAX_TITLE_LENGTH:
            raise GenException('Title length exceeded (' + str(len(title)) + \
                    '/' + str(MAX_TITLE_LENGTH) + ')');

        character_infos = [];
        words = [];

        character_infos = self._load_data_from_json_file(working_dir, CHARACTERS_FILE, \
                                                    object_to_character_info);
        words = self._load_data_from_json_file(working_dir, WORDS_FILE, Word.fromJSON);
        words = self._filter_out_words_with_empty_definition(words);

        c = canvas.Canvas(os.path.join(working_dir, SHEET_FILE), PAGE_SIZE);
        stroke_order_color = self._worksheet_stroke_color(stroke_order_color);
        renderer = WorksheetRenderer(
                c,
                FONT_NAME,
                guide.name.lower(),
                lambda info: self._prepare_worksheet_assets(
                        makemeahanzi_path,
                        working_dir,
                        info,
                        guide,
                        stroke_order_color),
                lambda: self._cleanup_worksheet_assets(working_dir),
                PROGRAM_FULLNAME,
                PROGRAM_WEBSITE);
        renderer.render(title, character_infos, words);
        c.save();

    def get_guide(self, guide_str):
        if guide_str == '' or guide_str == Guide.NONE.name.lower():
            return Guide.NONE;
        elif guide_str == Guide.STAR.name.lower():
            return Guide.STAR;
        elif guide_str == Guide.CROSS.name.lower():
            return Guide.CROSS;
        elif guide_str == Guide.CROSS_STAR.name.lower():
            return Guide.CROSS_STAR;
        elif guide_str == Guide.CHARACTER.name.lower():
            return Guide.CHARACTER;
        else:
            raise GenException('Invalid guide ' + guide_str);
