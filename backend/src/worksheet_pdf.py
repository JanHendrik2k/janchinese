from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth


PAGE_WIDTH, PAGE_HEIGHT = A4
PAGE_MARGIN = 34
CHARACTERS_PER_PAGE = 5
PAGE_TOP = PAGE_HEIGHT - 28
HEADER_RULE_Y = PAGE_HEIGHT - 95
WORD_BAND_TOP = HEADER_RULE_Y - 8
WORD_BAND_HEIGHT = 43
ROWS_TOP = WORD_BAND_TOP - WORD_BAND_HEIGHT - 11
ROWS_BOTTOM = 43
ROW_HEIGHT = (ROWS_TOP - ROWS_BOTTOM) / CHARACTERS_PER_PAGE

INK = HexColor("#17272b")
BODY = HexColor("#34474a")
MUTED = HexColor("#687576")
LIGHT_TEXT = HexColor("#899394")
ACCENT = HexColor("#14786e")
WARM_ACCENT = HexColor("#c45a43")
LINE = HexColor("#b9c3c2")
LIGHT_LINE = HexColor("#dce3e1")
GUIDE_LINE = HexColor("#c7d2cf")
BAND_FILL = HexColor("#eef4f2")
PAPER = HexColor("#ffffff")

TITLE_FONT_SIZE = 21
PINYIN_FONT_SIZE = 12
DEFINITION_FONT_SIZE = 9.5
SMALL_FONT_SIZE = 7.5
TINY_FONT_SIZE = 6
REFERENCE_SIZE = 44
STROKE_IMAGE_SIZE = 20
COMPACT_STROKE_IMAGE_SIZE = 14
COMPACT_STROKE_THRESHOLD = 12
COMPACT_STROKE_ROWS = 2
PRACTICE_CELLS = 10
MODEL_CELLS = 1


def select_stroke_steps(stroke_count):
    if stroke_count <= 0:
        return []
    return list(range(1, stroke_count + 1))


def stroke_step_rows(steps):
    if len(steps) <= COMPACT_STROKE_THRESHOLD:
        return [steps]

    steps_per_row = (len(steps) + COMPACT_STROKE_ROWS - 1) // \
            COMPACT_STROKE_ROWS
    return [steps[start:start + steps_per_row]
            for start in range(0, len(steps), steps_per_row)]


def page_ranges(item_count, page_size=CHARACTERS_PER_PAGE):
    if item_count <= 0:
        return []

    return [(start, min(start + page_size, item_count))
            for start in range(0, item_count, page_size)]


def word_summaries_for_range(character_infos, words, start, end):
    summaries = []
    for word in words:
        if word.character_end_index < start or word.character_begin_index >= end:
            continue

        begin = max(0, word.character_begin_index)
        finish = min(len(character_infos) - 1, word.character_end_index)
        if finish < begin:
            continue

        infos = character_infos[begin:finish + 1]
        summaries.append({
            "characters": "".join(info.character for info in infos),
            "pinyin": " ".join(_first_value(info.pinyin) for info in infos).strip(),
            "definition": ", ".join(str(part) for part in word.definition if str(part).strip() != "")
        })
    return summaries


class WorksheetRenderer:
    def __init__(self, pdf, font_name, guide, asset_provider, asset_cleanup,
            program_name, program_website):
        self.pdf = pdf
        self.font_name = font_name
        self.guide = guide
        self.asset_provider = asset_provider
        self.asset_cleanup = asset_cleanup
        self.program_name = program_name
        self.program_website = program_website

    def render(self, title, character_infos, words):
        ranges = page_ranges(len(character_infos))
        if len(ranges) == 0:
            return

        self.pdf.setTitle(title)
        self.pdf.setAuthor(self.program_name)
        self.pdf.setCreator(self.program_name)
        self.pdf.setSubject("Chinese character writing worksheet")

        for page_index, (start, end) in enumerate(ranges):
            if page_index > 0:
                self.pdf.showPage()

            self._draw_page_background()
            self._draw_header(title, len(character_infos), page_index + 1,
                    len(ranges), start, end)
            self._draw_word_band(character_infos, words, start, end)

            for row_index, info_index in enumerate(range(start, end)):
                assets = self.asset_provider(character_infos[info_index])
                try:
                    row_top = ROWS_TOP - row_index * ROW_HEIGHT
                    self._draw_character_row(character_infos[info_index], assets,
                            info_index, row_top)
                finally:
                    self.asset_cleanup()

            unused_rows = CHARACTERS_PER_PAGE - (end - start)
            if unused_rows > 0:
                notes_top = ROWS_TOP - (end - start) * ROW_HEIGHT
                self._draw_notes_area(notes_top, unused_rows * ROW_HEIGHT)

            self._draw_footer(page_index + 1, len(ranges))

    def _draw_page_background(self):
        self.pdf.setFillColor(PAPER)
        self.pdf.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, stroke=0, fill=1)

    def _draw_header(self, title, character_count, page_number, page_count,
            start, end):
        self.pdf.setFillColor(ACCENT)
        self.pdf.rect(PAGE_MARGIN, PAGE_TOP - 29, 3, 28, stroke=0, fill=1)

        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN + 10, PAGE_TOP - 2,
                "HANZI PRACTICE / " + str(character_count) + " CHARACTERS")

        page_label = "PAGE " + str(page_number) + " / " + str(page_count)
        page_label_width = stringWidth(page_label, self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_WIDTH - PAGE_MARGIN - page_label_width,
                PAGE_TOP - 2, page_label)

        self.pdf.setFillColor(INK)
        self.pdf.setFont(self.font_name, TITLE_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN + 10, PAGE_TOP - 27,
                _fit_text(title, self.font_name, TITLE_FONT_SIZE,
                        PAGE_WIDTH - 2 * PAGE_MARGIN - 10))

        field_y = HEADER_RULE_Y + 12
        self._draw_field("NAME", PAGE_MARGIN + 10, field_y, 230)
        self._draw_field("DATE", 306, field_y, 148)

        range_text = str(start + 1) + "-" + str(end) + " / " + str(character_count)
        self.pdf.setFillColor(MUTED)
        self.pdf.setFont(self.font_name, SMALL_FONT_SIZE)
        range_width = stringWidth(range_text, self.font_name, SMALL_FONT_SIZE)
        self.pdf.drawString(PAGE_WIDTH - PAGE_MARGIN - range_width, field_y,
                range_text)

        self.pdf.setStrokeColor(INK)
        self.pdf.setLineWidth(0.8)
        self.pdf.line(PAGE_MARGIN, HEADER_RULE_Y, PAGE_WIDTH - PAGE_MARGIN,
                HEADER_RULE_Y)

    def _draw_field(self, label, x, y, width):
        self.pdf.setFillColor(MUTED)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(x, y, label)
        label_width = stringWidth(label, self.font_name, TINY_FONT_SIZE)
        self.pdf.setStrokeColor(LINE)
        self.pdf.setLineWidth(0.55)
        self.pdf.line(x + label_width + 7, y - 1, x + width, y - 1)

    def _draw_word_band(self, character_infos, words, start, end):
        band_bottom = WORD_BAND_TOP - WORD_BAND_HEIGHT
        self.pdf.setFillColor(BAND_FILL)
        self.pdf.rect(PAGE_MARGIN, band_bottom,
                PAGE_WIDTH - 2 * PAGE_MARGIN, WORD_BAND_HEIGHT, stroke=0, fill=1)
        self.pdf.setFillColor(WARM_ACCENT)
        self.pdf.rect(PAGE_MARGIN, band_bottom, 3, WORD_BAND_HEIGHT,
                stroke=0, fill=1)

        summaries = word_summaries_for_range(character_infos, words, start, end)
        label = "VOCABULARY" if len(summaries) > 0 else "FOCUS"
        self.pdf.setFillColor(MUTED)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN + 11, band_bottom + 26, label)

        content_x = PAGE_MARGIN + 83
        content_width = PAGE_WIDTH - PAGE_MARGIN - content_x - 9
        if len(summaries) == 0:
            text = "   ".join(info.character for info in character_infos[start:end])
            self.pdf.setFillColor(INK)
            self.pdf.setFont(self.font_name, 15)
            self.pdf.drawString(content_x, band_bottom + 16, text)
            return

        column_width = content_width / len(summaries)
        for index, summary in enumerate(summaries):
            x = content_x + index * column_width
            max_width = column_width - 13
            self._draw_word_summary(summary, x, band_bottom, max_width)

    def _draw_word_summary(self, summary, x, band_bottom, max_width):
        headword = summary["characters"]
        self.pdf.setFillColor(INK)
        self.pdf.setFont(self.font_name, 14)
        headword = _fit_text(headword, self.font_name, 14, max_width * 0.48)
        self.pdf.drawString(x, band_bottom + 23, headword)
        headword_width = stringWidth(headword, self.font_name, 14)

        pinyin_x = x + headword_width + 7
        pinyin_width = max(0, max_width - headword_width - 7)
        self.pdf.setFillColor(ACCENT)
        self.pdf.setFont(self.font_name, SMALL_FONT_SIZE)
        self.pdf.drawString(pinyin_x, band_bottom + 25,
                _fit_text(summary["pinyin"], self.font_name, SMALL_FONT_SIZE,
                        pinyin_width))

        self.pdf.setFillColor(BODY)
        self.pdf.setFont(self.font_name, SMALL_FONT_SIZE)
        self.pdf.drawString(x, band_bottom + 9,
                _fit_text(summary["definition"], self.font_name,
                        SMALL_FONT_SIZE, max_width))

    def _draw_character_row(self, info, assets, info_index, row_top):
        row_bottom = row_top - ROW_HEIGHT
        self.pdf.setStrokeColor(LINE)
        self.pdf.setLineWidth(0.65)
        self.pdf.line(PAGE_MARGIN, row_top, PAGE_WIDTH - PAGE_MARGIN, row_top)

        index_text = str(info_index + 1).zfill(2)
        self.pdf.setFillColor(WARM_ACCENT)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN, row_top - 14, index_text)

        reference_x = PAGE_MARGIN + 10
        reference_y = row_top - 58
        self.pdf.drawImage(assets["character"], reference_x, reference_y,
                REFERENCE_SIZE, REFERENCE_SIZE, mask="auto")
        stroke_count_text = str(assets["stroke_count"]) + " strokes"
        self.pdf.setFillColor(MUTED)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        stroke_count_width = stringWidth(stroke_count_text, self.font_name,
                TINY_FONT_SIZE)
        self.pdf.drawString(reference_x + (REFERENCE_SIZE - stroke_count_width) / 2,
                row_top - 68, stroke_count_text)

        content_x = PAGE_MARGIN + 80
        content_right = PAGE_WIDTH - PAGE_MARGIN
        pinyin = _first_value(info.pinyin)
        self.pdf.setFillColor(ACCENT)
        self.pdf.setFont(self.font_name, PINYIN_FONT_SIZE)
        pinyin = _fit_text(pinyin, self.font_name, PINYIN_FONT_SIZE, 112)
        self.pdf.drawString(content_x, row_top - 17, pinyin)
        pinyin_width = stringWidth(pinyin, self.font_name, PINYIN_FONT_SIZE)

        definition_x = content_x + pinyin_width + 15
        definition_width = content_right - definition_x
        self.pdf.setFillColor(BODY)
        self.pdf.setFont(self.font_name, DEFINITION_FONT_SIZE)
        definition = str(info.definition).replace(";", ",")
        self.pdf.drawString(definition_x, row_top - 16,
                _fit_text(definition, self.font_name, DEFINITION_FONT_SIZE,
                        definition_width))

        self._draw_stroke_flow(assets["steps"], content_x, content_right,
                row_top)
        self._draw_form_line(info, assets, content_x, content_right, row_top,
                len(assets["steps"]) > COMPACT_STROKE_THRESHOLD)
        self._draw_practice_grid(assets.get("guide"), row_bottom)

    def _draw_stroke_flow(self, steps, content_x, content_right, row_top):
        compact = len(steps) > COMPACT_STROKE_THRESHOLD
        label_y = row_top - (57 if compact else 34)
        label = "STROKE FLOW"
        self.pdf.setFillColor(LIGHT_TEXT)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(content_x, label_y, label)

        images_x = content_x + 57
        available_width = content_right - images_x
        if len(steps) == 0:
            return

        rows = stroke_step_rows(steps)
        image_size = COMPACT_STROKE_IMAGE_SIZE if compact else STROKE_IMAGE_SIZE
        image_ys = [row_top - 54, row_top - 75] if compact else [row_top - 56]
        number_ys = [row_top - 59, row_top - 80] if compact else [row_top - 63]

        for row_index, row in enumerate(rows):
            gap = 6
            if len(row) > 1:
                gap = min(gap, (available_width - len(row) * image_size) /
                        (len(row) - 1))
            x = images_x
            for step_number, image_path in row:
                self.pdf.drawImage(image_path, x, image_ys[row_index],
                        image_size, image_size, mask="auto")
                number = str(step_number)
                self.pdf.setFillColor(WARM_ACCENT)
                self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
                number_width = stringWidth(number, self.font_name,
                        TINY_FONT_SIZE)
                self.pdf.drawString(x + (image_size - number_width) / 2,
                        number_ys[row_index], number)
                x += image_size + gap

    def _draw_form_line(self, info, assets, content_x, content_right, row_top,
            compact_stroke_flow=False):
        baseline = row_top - (32 if compact_stroke_flow else 74)
        self.pdf.setFillColor(LIGHT_TEXT)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(content_x, baseline, "RADICAL")

        radical_image_x = content_x + 44
        self.pdf.drawImage(assets["radical"], radical_image_x, baseline - 4,
                12, 12, mask="auto")
        radical_text_x = radical_image_x + 16
        radical_pinyin = _first_value(info.radical_pinyin)
        radical_definition = _first_definition(info.radical_definition)
        radical_text = " / ".join(part for part in
                [radical_pinyin, radical_definition] if part != "")
        self.pdf.setFillColor(BODY)
        self.pdf.setFont(self.font_name, SMALL_FONT_SIZE)
        self.pdf.drawString(radical_text_x, baseline,
                _fit_text(radical_text, self.font_name, SMALL_FONT_SIZE, 103))

        components_label_x = content_x + 184
        self.pdf.setFillColor(LIGHT_TEXT)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(components_label_x, baseline, "COMPONENTS")

        components_x = components_label_x + 58
        components_width = content_right - components_x
        components = [component for component in info.components
                if component.pinyin != "" and component.definition != ""]
        component_text = _component_text(components, self.font_name,
                SMALL_FONT_SIZE, components_width)
        self.pdf.setFillColor(BODY)
        self.pdf.setFont(self.font_name, SMALL_FONT_SIZE)
        self.pdf.drawString(components_x, baseline, component_text)

    def _draw_practice_grid(self, guide_image, row_bottom):
        grid_x = PAGE_MARGIN + 80
        available_width = PAGE_WIDTH - PAGE_MARGIN - grid_x
        cell_size = available_width / (MODEL_CELLS + PRACTICE_CELLS)
        grid_y = row_bottom + 5

        self.pdf.setFillColor(LIGHT_TEXT)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN + 1, grid_y + cell_size / 2 - 2,
                "WRITE")

        for index in range(MODEL_CELLS + PRACTICE_CELLS):
            x = grid_x + index * cell_size
            self.pdf.setStrokeColor(LINE)
            self.pdf.setLineWidth(0.65)
            self.pdf.rect(x, grid_y, cell_size, cell_size, stroke=1, fill=0)
            self._draw_guide(x, grid_y, cell_size, guide_image)
            if index == 0 and self.guide != "character":
                self._draw_guide_character(x, grid_y, cell_size, guide_image)

    def _draw_guide(self, x, y, size, guide_image):
        if self.guide == "character":
            self._draw_guide_character(x, y, size, guide_image)
            return
        if self.guide == "none":
            return

        self.pdf.setStrokeColor(GUIDE_LINE)
        self.pdf.setLineWidth(0.45)
        self.pdf.setDash(1.2, 2.3)
        if self.guide in ["star", "cross_star"]:
            self.pdf.line(x, y, x + size, y + size)
            self.pdf.line(x, y + size, x + size, y)
        if self.guide in ["cross", "cross_star"]:
            self.pdf.line(x, y + size / 2, x + size, y + size / 2)
            self.pdf.line(x + size / 2, y, x + size / 2, y + size)
        self.pdf.setDash()

    def _draw_guide_character(self, x, y, size, guide_image):
        if guide_image == None:
            return
        padding = 4
        self.pdf.drawImage(guide_image, x + padding, y + padding,
                size - 2 * padding, size - 2 * padding, mask="auto")

    def _draw_notes_area(self, top, height):
        if height < 36:
            return
        self.pdf.setFillColor(LIGHT_TEXT)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN, top - 17, "REVIEW NOTES")

        line_y = top - 42
        while line_y > max(ROWS_BOTTOM + 12, top - height + 12):
            self.pdf.setStrokeColor(LIGHT_LINE)
            self.pdf.setLineWidth(0.5)
            self.pdf.line(PAGE_MARGIN, line_y, PAGE_WIDTH - PAGE_MARGIN, line_y)
            line_y -= 25

    def _draw_footer(self, page_number, page_count):
        self.pdf.setStrokeColor(LIGHT_LINE)
        self.pdf.setLineWidth(0.5)
        self.pdf.line(PAGE_MARGIN, 33, PAGE_WIDTH - PAGE_MARGIN, 33)

        footer_y = 20
        left_text = "Created with " + self.program_name
        self.pdf.setFillColor(MUTED)
        self.pdf.setFont(self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString(PAGE_MARGIN, footer_y, left_text)

        page_text = str(page_number) + " / " + str(page_count)
        page_width = stringWidth(page_text, self.font_name, TINY_FONT_SIZE)
        self.pdf.drawString((PAGE_WIDTH - page_width) / 2, footer_y, page_text)

        website_width = stringWidth(self.program_website, self.font_name,
                TINY_FONT_SIZE)
        website_x = PAGE_WIDTH - PAGE_MARGIN - website_width
        self.pdf.drawString(website_x, footer_y, self.program_website)
        self.pdf.linkURL("https://" + self.program_website,
                (website_x, footer_y - 1, website_x + website_width,
                        footer_y + SMALL_FONT_SIZE))


def _first_value(value):
    if isinstance(value, list):
        if len(value) == 0:
            return ""
        return str(value[0])
    if value == None:
        return ""
    return str(value)


def _first_definition(value):
    if value == None:
        return ""
    parts = str(value).replace(";", ",").split(",")
    for part in parts:
        if part.strip() != "":
            return part.strip()
    return ""


def _component_text(components, font_name, font_size, max_width):
    if len(components) == 0:
        return "-"

    detailed = " + ".join(
            component.character + " " + component.pinyin + ": " +
            _first_definition(component.definition)
            for component in components)
    if stringWidth(detailed, font_name, font_size) <= max_width:
        return detailed

    compact = " + ".join(component.character + " " + component.pinyin
            for component in components)
    return _fit_text(compact, font_name, font_size, max_width)


def _fit_text(text, font_name, font_size, max_width):
    text = str(text or "").strip()
    if max_width <= 0:
        return ""
    if stringWidth(text, font_name, font_size) <= max_width:
        return text

    suffix = "..."
    suffix_width = stringWidth(suffix, font_name, font_size)
    if suffix_width > max_width:
        return ""

    result = ""
    for character in text:
        candidate = result + character
        if stringWidth(candidate, font_name, font_size) + suffix_width > max_width:
            break
        result = candidate
    return result.rstrip() + suffix
