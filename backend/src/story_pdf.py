import math
import re
from io import BytesIO

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from generator import FONT_NAME, PROGRAM_FULLNAME, PROGRAM_WEBSITE
from worksheet_pdf import ACCENT, BAND_FILL, BODY, HEADER_RULE_Y, INK, \
        LIGHT_LINE, LIGHT_TEXT, LINE, MUTED, PAGE_HEIGHT, PAGE_MARGIN, \
        PAGE_TOP, PAGE_WIDTH, PAPER, SMALL_FONT_SIZE, TINY_FONT_SIZE, \
        TITLE_FONT_SIZE, WARM_ACCENT, _fit_text


FOOTER_LEFT_TEXT = "Created with " + PROGRAM_FULLNAME
FOOTER_RIGHT_TEXT = PROGRAM_WEBSITE
FOOTER_Y = 20
CONTENT_BOTTOM = 44
CONTENT_TOP = HEADER_RULE_Y - 15
LABEL_X = PAGE_MARGIN + 15
TEXT_X = PAGE_MARGIN + 80
TEXT_RIGHT = PAGE_WIDTH - PAGE_MARGIN
STORY_TITLE_FONT_SIZE = 15
STORY_FONT_SIZE = 13
STORY_LINE_HEIGHT = 22
SUPPORT_FONT_SIZE = 9.5
SUPPORT_LINE_HEIGHT = 15
GLOSSARY_FONT_SIZE = 8.5
GLOSSARY_LINE_HEIGHT = 13


def generate_story_pdf(title, stories):
    if not isinstance(stories, list) or len(stories) == 0:
        raise ValueError("No stories provided")

    _register_font()
    title = _text(title, "Reading Stories")[:80]

    # A first pass gives the final page count so the header and footer can use
    # the same "current / total" treatment as the vocabulary worksheet.
    page_count = _render_pdf(BytesIO(), title, stories, None)
    buffer = BytesIO()
    _render_pdf(buffer, title, stories, page_count)
    buffer.seek(0)
    return buffer


def _render_pdf(buffer, title, stories, page_count):
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT))
    renderer = StoryRenderer(pdf, title, stories, page_count)
    renderer.render()
    pdf.save()
    return renderer.page_number


class StoryRenderer:
    def __init__(self, pdf, title, stories, page_count):
        self.pdf = pdf
        self.title = title
        self.stories = stories
        self.page_count = page_count
        self.page_number = 0
        self.y = CONTENT_TOP
        self.current_story = None
        self.current_story_index = 0

    def render(self):
        self.pdf.setTitle(self.title)
        self.pdf.setAuthor(PROGRAM_FULLNAME)
        self.pdf.setCreator(PROGRAM_FULLNAME)
        self.pdf.setSubject("Chinese vocabulary reading practice")
        self._start_page()

        for story_index, story in enumerate(self.stories, 1):
            self._draw_story(story_index, story)

    def _start_page(self):
        if self.page_number > 0:
            self.pdf.showPage()
        self.page_number += 1
        self._draw_page_background()
        self._draw_header()
        _draw_footer(self.pdf, self.page_number, self.page_count)
        self.y = CONTENT_TOP

    def _draw_page_background(self):
        self.pdf.setFillColor(PAPER)
        self.pdf.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, stroke=0, fill=1)

    def _draw_header(self):
        story_label = str(len(self.stories)) + \
                (" STORY" if len(self.stories) == 1 else " STORIES")

        self.pdf.setFillColor(ACCENT)
        self.pdf.rect(PAGE_MARGIN, PAGE_TOP - 29, 3, 28, stroke=0, fill=1)
        self.pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN + 10, PAGE_TOP - 2,
                "READING PRACTICE / " + story_label)

        page_label = "PAGE " + str(self.page_number)
        if self.page_count != None:
            page_label += " / " + str(self.page_count)
        page_label_width = stringWidth(page_label, FONT_NAME, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_WIDTH - PAGE_MARGIN - page_label_width,
                PAGE_TOP - 2, page_label)

        self.pdf.setFillColor(INK)
        self.pdf.setFont(FONT_NAME, TITLE_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN + 10, PAGE_TOP - 27,
                _fit_text(self.title, FONT_NAME, TITLE_FONT_SIZE,
                        PAGE_WIDTH - 2 * PAGE_MARGIN - 10))

        field_y = HEADER_RULE_Y + 12
        self._draw_field("NAME", PAGE_MARGIN + 10, field_y, 230)
        self._draw_field("DATE", 306, field_y, 148)

        self.pdf.setFillColor(MUTED)
        self.pdf.setFont(FONT_NAME, SMALL_FONT_SIZE)
        story_label_width = stringWidth(story_label, FONT_NAME,
                SMALL_FONT_SIZE)
        self.pdf.drawString(PAGE_WIDTH - PAGE_MARGIN - story_label_width,
                field_y, story_label)

        self.pdf.setStrokeColor(INK)
        self.pdf.setLineWidth(0.8)
        self.pdf.line(PAGE_MARGIN, HEADER_RULE_Y, PAGE_WIDTH - PAGE_MARGIN,
                HEADER_RULE_Y)

    def _draw_field(self, label, x, y, width):
        self.pdf.setFillColor(MUTED)
        self.pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
        self.pdf.drawString(x, y, label)
        label_width = stringWidth(label, FONT_NAME, TINY_FONT_SIZE)
        self.pdf.setStrokeColor(LINE)
        self.pdf.setLineWidth(0.55)
        self.pdf.line(x + label_width + 7, y - 1, x + width, y - 1)

    def _draw_story(self, story_index, story):
        if story_index > 1:
            self.y -= 8
        if self.y - 94 < CONTENT_BOTTOM:
            self._start_page()

        self.current_story = story
        self.current_story_index = story_index
        self._draw_story_header(story_index, story)

        story_lines = _styled_character_lines(_segments(story),
                TEXT_RIGHT - TEXT_X, STORY_FONT_SIZE)
        if len(story_lines) == 0:
            story_lines = [[("No story text provided.", MUTED, False)]]
        self._draw_styled_section("STORY", story_lines, STORY_FONT_SIZE,
                STORY_LINE_HEIGHT)

        missing_vocab = story.get("missing_vocab")
        if isinstance(missing_vocab, list) and len(missing_vocab) > 0:
            self.y -= 2
            self._draw_plain_section("OMITTED", ", ".join(
                    _text(term, "") for term in missing_vocab if _text(term, "") != ""
            ), WARM_ACCENT)

        quality_warnings = story.get("quality_warnings")
        if isinstance(quality_warnings, list) and len(quality_warnings) > 0:
            self.y -= 2
            self._draw_plain_section("QUALITY NOTE", " ".join(
                    _text(warning, "") for warning in quality_warnings
                    if _text(warning, "") != ""
            ), WARM_ACCENT)

        pinyin = _text(story.get("pinyin"), "").strip()
        if pinyin != "":
            self.y -= 3
            self._draw_plain_section("PINYIN", pinyin, ACCENT)

        translation = _compact_prose_whitespace(
                _text(story.get("translation"), ""))
        if translation != "":
            self.y -= 2
            self._draw_plain_section("TRANSLATION", translation, BODY)

        glossary = story.get("glossary")
        if isinstance(glossary, list) and len(glossary) > 0:
            self.y -= 7
            self._draw_glossary(glossary)

        self.y -= 14
        self.current_story = None
        self.current_story_index = 0

    def _draw_story_header(self, story_index, story):
        self._draw_story_divider()

        label_y = self.y - 16
        index_text = str(story_index).zfill(2)
        self.pdf.setFillColor(WARM_ACCENT)
        self.pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN, label_y, index_text)

        self.pdf.setFillColor(LIGHT_TEXT)
        self.pdf.drawString(LABEL_X, label_y, "READING " + index_text)

        title = _text(story.get("title"), "Untitled")
        self.pdf.setFillColor(INK)
        self.pdf.setFont(FONT_NAME, STORY_TITLE_FONT_SIZE)
        self.pdf.drawString(LABEL_X, label_y - 22,
                _fit_text(title, FONT_NAME, STORY_TITLE_FONT_SIZE,
                        TEXT_RIGHT - LABEL_X))
        self.y = label_y - 45

    def _draw_story_continuation(self):
        self._start_page()
        story = self.current_story or {}
        index_text = str(self.current_story_index).zfill(2)

        self._draw_story_divider()
        label_y = self.y - 15

        self.pdf.setFillColor(WARM_ACCENT)
        self.pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN, label_y, index_text)
        self.pdf.setFillColor(LIGHT_TEXT)
        self.pdf.drawString(LABEL_X, label_y,
                "READING " + index_text + " / CONTINUED")

        title = _text(story.get("title"), "Untitled")
        self.pdf.setFillColor(INK)
        self.pdf.setFont(FONT_NAME, 11)
        self.pdf.drawString(LABEL_X, label_y - 18,
                _fit_text(title, FONT_NAME, 11, TEXT_RIGHT - LABEL_X))
        self.y = label_y - 37

    def _draw_story_divider(self):
        if self.y >= CONTENT_TOP - 0.01:
            return
        self.pdf.setStrokeColor(LINE)
        self.pdf.setLineWidth(0.65)
        self.pdf.line(PAGE_MARGIN, self.y, PAGE_WIDTH - PAGE_MARGIN, self.y)

    def _draw_styled_section(self, label, lines, font_size, line_height):
        first_line = True
        for line in lines:
            if self.y - line_height < CONTENT_BOTTOM:
                self._draw_story_continuation()
                first_line = True

            self.pdf.setFillColor(LIGHT_TEXT)
            self.pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
            if first_line:
                self.pdf.drawString(LABEL_X, self.y + 2, label)

            x = TEXT_X
            self.pdf.setFont(FONT_NAME, font_size)
            for text, color, is_bold in line:
                self.pdf.setFillColor(color)
                self.pdf.drawString(x, self.y, text)
                if is_bold:
                    self.pdf.drawString(x + 0.35, self.y, text)
                x += stringWidth(text, FONT_NAME, font_size)

            self.y -= line_height
            first_line = False

    def _draw_plain_section(self, label, text, color):
        lines = _plain_lines(text, TEXT_RIGHT - TEXT_X, SUPPORT_FONT_SIZE)
        first_line = True
        for line in lines:
            if self.y - SUPPORT_LINE_HEIGHT < CONTENT_BOTTOM:
                self._draw_story_continuation()
                first_line = True

            self.pdf.setFillColor(LIGHT_TEXT)
            self.pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
            if first_line:
                self.pdf.drawString(LABEL_X, self.y + 1, label)

            self.pdf.setFillColor(color)
            self.pdf.setFont(FONT_NAME, SUPPORT_FONT_SIZE)
            self.pdf.drawString(TEXT_X, self.y, line)
            self.y -= SUPPORT_LINE_HEIGHT
            first_line = False

    def _draw_glossary(self, glossary):
        entries = _glossary_lines(glossary,
                TEXT_RIGHT - (PAGE_MARGIN + 83) - 10)
        if len(entries) == 0:
            return

        line_index = 0
        while line_index < len(entries):
            minimum_height = 28 + GLOSSARY_LINE_HEIGHT + 9
            if self.y - minimum_height < CONTENT_BOTTOM:
                self._draw_story_continuation()

            available_height = self.y - CONTENT_BOTTOM
            capacity = max(1, math.floor(
                    (available_height - 28 - 9) / GLOSSARY_LINE_HEIGHT))
            chunk = entries[line_index:line_index + capacity]
            panel_height = 28 + len(chunk) * GLOSSARY_LINE_HEIGHT + 9
            panel_top = self.y
            panel_bottom = panel_top - panel_height

            self.pdf.setFillColor(BAND_FILL)
            self.pdf.rect(PAGE_MARGIN, panel_bottom,
                    PAGE_WIDTH - 2 * PAGE_MARGIN, panel_height,
                    stroke=0, fill=1)
            self.pdf.setFillColor(WARM_ACCENT)
            self.pdf.rect(PAGE_MARGIN, panel_bottom, 3, panel_height,
                    stroke=0, fill=1)

            heading = "GLOSSARY" if line_index == 0 else \
                    "GLOSSARY / CONT."
            self.pdf.setFillColor(MUTED)
            self.pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
            self.pdf.drawString(PAGE_MARGIN + 11, panel_top - 18, heading)

            count_label = str(len(glossary)) + \
                    (" ENTRY" if len(glossary) == 1 else " ENTRIES")
            count_width = stringWidth(count_label, FONT_NAME, TINY_FONT_SIZE)
            self.pdf.setFillColor(ACCENT)
            self.pdf.drawString(TEXT_RIGHT - count_width, panel_top - 18,
                    count_label)

            line_y = panel_top - 32
            for line in chunk:
                x = PAGE_MARGIN + 83
                self.pdf.setFont(FONT_NAME, GLOSSARY_FONT_SIZE)
                for text, color in line:
                    self.pdf.setFillColor(color)
                    self.pdf.drawString(x, line_y, text)
                    x += stringWidth(text, FONT_NAME, GLOSSARY_FONT_SIZE)
                line_y -= GLOSSARY_LINE_HEIGHT

            self.y = panel_bottom - 11
            line_index += len(chunk)
            if line_index < len(entries):
                self._draw_story_continuation()


def _register_font():
    if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONT_NAME, FONT_NAME + ".ttf"))


def _segments(story):
    segments = story.get("segments")
    if not isinstance(segments, list):
        return []

    clean = []
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        clean.append({
            "text": _compact_hanzi_whitespace(
                    _text(segment.get("text"), "")),
            "bold": bool(segment.get("bold")),
        })
    return clean


def _compact_hanzi_whitespace(text):
    return re.sub(r'\s*[\r\n]+\s*', '', str(text or '')).strip()


def _compact_prose_whitespace(text):
    return re.sub(r'\s+', ' ', str(text or '')).strip()


def _styled_character_lines(segments, max_width, font_size):
    lines = []
    line = []
    line_width = 0

    for segment in segments:
        color = WARM_ACCENT if segment["bold"] else INK
        for character in segment["text"]:
            if character == "\n":
                lines.append(line)
                line = []
                line_width = 0
                continue

            width = stringWidth(character, FONT_NAME, font_size)
            if line_width + width > max_width and len(line) > 0:
                lines.append(line)
                line = []
                line_width = 0

            if len(line) > 0 and line[-1][1] == color and \
                    line[-1][2] == segment["bold"]:
                prior_text, prior_color, prior_bold = line[-1]
                line[-1] = (prior_text + character, prior_color, prior_bold)
            else:
                line.append((character, color, segment["bold"]))
            line_width += width

    if len(line) > 0:
        lines.append(line)
    return lines


def _plain_lines(text, max_width, font_size):
    lines = []
    for paragraph in str(text).split("\n"):
        if paragraph == "":
            lines.append("")
            continue

        line = ""
        for token in re.findall(r"\S+\s*", paragraph):
            candidate = line + token
            if line != "" and stringWidth(candidate.rstrip(), FONT_NAME,
                    font_size) > max_width:
                lines.append(line.rstrip())
                line = ""

            if stringWidth(token.rstrip(), FONT_NAME, font_size) <= max_width:
                line += token
                continue

            for character in token:
                candidate = line + character
                if line != "" and stringWidth(candidate.rstrip(), FONT_NAME,
                        font_size) > max_width:
                    lines.append(line.rstrip())
                    line = ""
                line += character

        if line != "" or len(lines) == 0:
            lines.append(line.rstrip())
    return lines


def _glossary_lines(glossary, max_width):
    lines = []
    for item in glossary:
        if not isinstance(item, dict):
            continue
        term = _text(item.get("term"), "").strip()
        pinyin = _text(item.get("pinyin"), "").strip()
        definition = _text(item.get("definition"), "").strip()
        if term == "" and pinyin == "" and definition == "":
            continue

        runs = []
        if term != "":
            runs.append((term, INK))
        if pinyin != "":
            runs.append((("  " if len(runs) > 0 else "") + pinyin, ACCENT))
        if definition != "":
            runs.append((("  /  " if len(runs) > 0 else "") + definition,
                    BODY))
        lines.extend(_styled_word_lines(runs, max_width,
                GLOSSARY_FONT_SIZE))
    return lines


def _styled_word_lines(runs, max_width, font_size):
    lines = []
    line = []
    line_width = 0
    for text, color in runs:
        for token in re.findall(r"\s+|\S+", text):
            if token.isspace() and len(line) == 0:
                continue
            token_width = stringWidth(token, FONT_NAME, font_size)
            if line_width + token_width > max_width and len(line) > 0:
                lines.append(_rstrip_styled_line(line))
                line = []
                line_width = 0
                if token.isspace():
                    continue

            if token_width > max_width:
                for character in token:
                    character_width = stringWidth(character, FONT_NAME,
                            font_size)
                    if line_width + character_width > max_width and \
                            len(line) > 0:
                        lines.append(_rstrip_styled_line(line))
                        line = []
                        line_width = 0
                    line = _append_styled_text(line, character, color)
                    line_width += character_width
                continue

            line = _append_styled_text(line, token, color)
            line_width += token_width

    if len(line) > 0:
        lines.append(_rstrip_styled_line(line))
    return lines


def _append_styled_text(line, text, color):
    if len(line) > 0 and line[-1][1] == color:
        line[-1] = (line[-1][0] + text, color)
    else:
        line.append((text, color))
    return line


def _rstrip_styled_line(line):
    if len(line) == 0:
        return line
    result = list(line)
    result[-1] = (result[-1][0].rstrip(), result[-1][1])
    if result[-1][0] == "":
        result.pop()
    return result


def _draw_footer(pdf, page_number=1, page_count=1):
    pdf.setStrokeColor(LIGHT_LINE)
    pdf.setLineWidth(0.5)
    pdf.line(PAGE_MARGIN, 33, PAGE_WIDTH - PAGE_MARGIN, 33)

    pdf.setFillColor(MUTED)
    pdf.setFont(FONT_NAME, TINY_FONT_SIZE)
    pdf.drawString(PAGE_MARGIN, FOOTER_Y, FOOTER_LEFT_TEXT)

    page_text = str(page_number)
    if page_count != None:
        page_text += " / " + str(page_count)
    page_width = stringWidth(page_text, FONT_NAME, TINY_FONT_SIZE)
    pdf.drawString((PAGE_WIDTH - page_width) / 2, FOOTER_Y, page_text)

    website_width = stringWidth(FOOTER_RIGHT_TEXT, FONT_NAME, TINY_FONT_SIZE)
    website_x = PAGE_WIDTH - PAGE_MARGIN - website_width
    pdf.drawString(website_x, FOOTER_Y, FOOTER_RIGHT_TEXT)
    pdf.linkURL("https://" + FOOTER_RIGHT_TEXT,
            (website_x, FOOTER_Y - 1, website_x + website_width,
                    FOOTER_Y + SMALL_FONT_SIZE))


def _text(value, fallback):
    if value == None:
        return fallback
    return str(value)
