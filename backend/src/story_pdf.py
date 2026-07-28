from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from generator import FONT_NAME, PROGRAM_FULLNAME, PROGRAM_WEBSITE

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 54
TITLE_FONT_SIZE = 20
HEADING_FONT_SIZE = 14
BODY_FONT_SIZE = 13
SMALL_FONT_SIZE = 10
FOOTER_FONT_SIZE = 9
BODY_LINE_HEIGHT = 22
SMALL_LINE_HEIGHT = 15
FOOTER_Y = 26
FOOTER_LEFT_TEXT = "Created with " + PROGRAM_FULLNAME
FOOTER_RIGHT_TEXT = PROGRAM_WEBSITE
INK = HexColor("#171717")
MUTED = HexColor("#64635f")
ACCENT = HexColor("#8f2727")


def generate_story_pdf(title, stories):
    if not isinstance(stories, list) or len(stories) == 0:
        raise ValueError("No stories provided")

    _register_font()
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    y = PAGE_HEIGHT - MARGIN

    pdf.setFillColor(INK)
    pdf.setFont(FONT_NAME, TITLE_FONT_SIZE)
    pdf.drawString(MARGIN, y, _text(title, "Reading Stories")[:80])
    y -= 36

    for index, story in enumerate(stories, 1):
        y = _ensure_space(pdf, y, 160)
        pdf.setFillColor(ACCENT)
        pdf.setFont(FONT_NAME, HEADING_FONT_SIZE)
        pdf.drawString(MARGIN, y, "Story " + str(index) + ": " + _text(story.get("title"), "Untitled"))
        y -= 24

        y = _draw_segments(pdf, _segments(story), MARGIN, y, PAGE_WIDTH - 2 * MARGIN, BODY_FONT_SIZE, BODY_LINE_HEIGHT, INK)
        y -= 4

        pinyin = _text(story.get("pinyin"), "")
        if pinyin != "":
            y = _draw_plain(pdf, "Pinyin: " + pinyin, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, SMALL_FONT_SIZE, SMALL_LINE_HEIGHT, MUTED)
            y -= 4

        translation = _text(story.get("translation"), "")
        if translation != "":
            y = _draw_plain(pdf, "English: " + translation, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, SMALL_FONT_SIZE, SMALL_LINE_HEIGHT, MUTED)
            y -= 4

        glossary = story.get("glossary")
        if isinstance(glossary, list) and len(glossary) > 0:
            y = _ensure_space(pdf, y, 48)
            pdf.setFillColor(ACCENT)
            pdf.setFont(FONT_NAME, SMALL_FONT_SIZE)
            pdf.drawString(MARGIN, y, "Glossary")
            y -= SMALL_LINE_HEIGHT

            for item in glossary[:20]:
                term = _text(item.get("term"), "")
                definition = _text(item.get("definition"), "")
                pinyin = _text(item.get("pinyin"), "")
                label = term
                if pinyin != "":
                    label += " (" + pinyin + ")"
                if definition != "":
                    label += ": " + definition
                y = _draw_plain(pdf, label, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, SMALL_FONT_SIZE, SMALL_LINE_HEIGHT, MUTED)

        y -= 22

    _draw_footer(pdf)
    pdf.save()
    buffer.seek(0)
    return buffer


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
            "text": _text(segment.get("text"), ""),
            "bold": bool(segment.get("bold")),
        })
    return clean


def _draw_segments(pdf, segments, start_x, y, max_width, font_size, line_height, normal_color):
    x = start_x
    max_x = start_x + max_width
    pdf.setFont(FONT_NAME, font_size)
    pdf.setFillColor(normal_color)

    for segment in segments:
        text = segment["text"]
        is_bold = segment["bold"]
        for char in text:
            if char == "\n":
                y -= line_height
                x = start_x
                continue

            char_width = stringWidth(char, FONT_NAME, font_size)
            if x + char_width > max_x:
                y -= line_height
                x = start_x

            if y - line_height < MARGIN:
                _new_page(pdf)
                pdf.setFont(FONT_NAME, font_size)
                y = PAGE_HEIGHT - MARGIN
                x = start_x

            pdf.setFillColor(ACCENT if is_bold else normal_color)
            pdf.drawString(x, y, char)
            if is_bold:
                pdf.drawString(x + 0.35, y, char)
            x += char_width

    return y - line_height


def _draw_plain(pdf, text, start_x, y, max_width, font_size, line_height, color):
    return _draw_segments(
        pdf,
        [{"text": text, "bold": False}],
        start_x,
        y,
        max_width,
        font_size,
        line_height,
        color
    )


def _ensure_space(pdf, y, needed):
    if y - needed >= MARGIN:
        return y

    _new_page(pdf)
    pdf.setFont(FONT_NAME, BODY_FONT_SIZE)
    pdf.setFillColor(INK)
    return PAGE_HEIGHT - MARGIN


def _new_page(pdf):
    _draw_footer(pdf)
    pdf.showPage()


def _draw_footer(pdf):
    pdf.setFillColor(MUTED)
    pdf.setFont(FONT_NAME, FOOTER_FONT_SIZE)
    pdf.drawString(MARGIN, FOOTER_Y, FOOTER_LEFT_TEXT)

    right_text_w = stringWidth(FOOTER_RIGHT_TEXT, FONT_NAME, FOOTER_FONT_SIZE)
    right_text_x = PAGE_WIDTH - MARGIN - right_text_w
    pdf.drawString(right_text_x, FOOTER_Y, FOOTER_RIGHT_TEXT)
    pdf.linkURL(
        "https://" + FOOTER_RIGHT_TEXT,
        (
            right_text_x,
            FOOTER_Y - 1,
            right_text_x + right_text_w,
            FOOTER_Y + FOOTER_FONT_SIZE
        )
    )


def _text(value, fallback):
    if value == None:
        return fallback
    return str(value)
