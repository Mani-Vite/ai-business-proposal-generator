from io import BytesIO

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from .document import (
    ACCENT_BORDER,
    ACCENT_PANEL,
    DIAGRAM_TITLE,
    INDIGO,
    INK,
    KICKER,
    MUTED,
    PANEL,
    PANEL_BORDER,
    content_blocks,
    contents_links,
    cover_cells,
    diagram_phases,
    full_cover_details,
    inline_runs,
    phase_rows,
    section_blocks,
)


def set_font(font, *, color=INK, size=11, bold=False):
    font.name = "Calibri"
    font.color.rgb = RGBColor.from_string(color)
    font.size = Pt(size)
    font.bold = bold


def configure(document):
    section = document.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = Inches(0.8)
    section.top_margin = section.bottom_margin = Inches(0.75)
    section.footer_distance = Inches(0.35)
    section.different_first_page_header_footer = True

    for name, color, size, bold in (
        ("Normal", INK, 11, False),
        ("Title", INK, 35, True),
        ("Heading 1", INDIGO, 16, True),
        ("Heading 2", INK, 11, True),
        ("List Bullet", INK, 11, False),
        ("Proposal Kicker", INDIGO, 11, True),
    ):
        style = (
            document.styles[name]
            if name in document.styles
            else document.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        )
        set_font(style.font, color=color, size=size, bold=bold)
        style.paragraph_format.space_before = Pt(0)
        style.paragraph_format.space_after = Pt(8)
        style.paragraph_format.line_spacing = 1.13
        if name in {"Title", "Heading 1", "Heading 2", "Proposal Kicker"}:
            style.paragraph_format.keep_with_next = True
        if name == "Title":
            for border in style.element.xpath("./w:pPr/w:pBdr/w:bottom"):
                border.set(qn("w:val"), "nil")

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = footer.add_run("Page ")
    set_font(run.font, color=MUTED, size=9)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)


def panel_table(document, weights, fill, border, *, rows=1):
    table = document.add_table(rows=rows, cols=len(weights))
    table.autofit = False
    width = (
        document.sections[0].page_width
        - document.sections[0].left_margin
        - document.sections[0].right_margin
    )
    for column, weight in zip(table.columns, weights):
        column.width = int(width * weight / sum(weights))
    for row in table.rows:
        for column, cell in zip(table.columns, row.cells):
            cell.width = column.width
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
            if fill:
                shade = OxmlElement("w:shd")
                shade.set(qn("w:fill"), fill)
                cell._tc.get_or_add_tcPr().append(shade)

    if border:
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideV"):
            element = OxmlElement(f"w:{edge}")
            element.set(qn("w:val"), "single")
            element.set(qn("w:sz"), "6")
            element.set(qn("w:color"), border)
            borders.append(element)
        table._tbl.tblPr.append(borders)
    margins = OxmlElement("w:tblCellMar")
    for edge in ("top", "left", "bottom", "right"):
        item = OxmlElement(f"w:{edge}")
        item.set(qn("w:w"), "125")
        item.set(qn("w:type"), "dxa")
        margins.append(item)
    table._tbl.tblPr.append(margins)
    return table


def cell_text(cell, label, value, *, accent=False):
    paragraph = cell.paragraphs[0]
    set_font(
        paragraph.add_run(label + "\n").font,
        color=INDIGO if accent else MUTED,
        size=8,
        bold=True,
    )
    set_font(
        paragraph.add_run(value).font,
        color=INDIGO if accent else INK,
        size=10,
        bold=True,
    )


def contents_panel(document):
    (cell,) = panel_table(document, [1], ACCENT_PANEL, ACCENT_BORDER).rows[0].cells
    paragraph = cell.paragraphs[0]
    set_font(paragraph.add_run("Contents  ").font, color=MUTED, size=9, bold=True)
    for key, label in contents_links():
        link = OxmlElement("w:hyperlink")
        link.set(qn("w:anchor"), f"section_{key}")
        run = paragraph.add_run(label)
        set_font(run.font, color=INDIGO, size=9)
        link.append(run._r)
        paragraph._p.append(link)
        paragraph.add_run("    ")


def add_bookmark(paragraph, key, number):
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(number))
    start.set(qn("w:name"), f"section_{key}")
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(number))
    paragraph._p.append(start)
    paragraph._p.append(end)


def add_diagram(document, phases):
    timed = any(phase.start is not None for phase in phases)
    caption = document.add_paragraph(
        "Implementation timeline" if timed else DIAGRAM_TITLE, style="Heading 2"
    )
    caption.paragraph_format.space_before = Pt(3)
    for row_index, row in enumerate(phase_rows(phases)):
        if row_index:
            gap = document.add_paragraph()
            gap.paragraph_format.space_after = Pt(0)
            gap.paragraph_format.line_spacing = Pt(7)
        cells = (
            panel_table(document, [1] * len(row), ACCENT_PANEL, ACCENT_BORDER)
            .rows[0]
            .cells
        )
        for index, (cell, (phase, label)) in enumerate(zip(cells, row)):
            cell_text(
                cell,
                phase + (" →" if not timed and index < len(row) - 1 else ""),
                label,
                accent=True,
            )


def add_content_table(document, rows):
    table = panel_table(
        document, [1] * len(rows[0]), None, PANEL_BORDER, rows=len(rows)
    )
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for index, (row, values) in enumerate(zip(table.rows, rows)):
        for cell, value in zip(row.cells, values):
            if index % 2 == 0:
                shade = OxmlElement("w:shd")
                shade.set(qn("w:fill"), ACCENT_PANEL if index == 0 else PANEL)
                cell._tc.get_or_add_tcPr().append(shade)
            if index == 0:
                cell.paragraphs[0].paragraph_format.keep_with_next = True
            for text, bold in inline_runs(value):
                run = cell.paragraphs[0].add_run(text)
                set_font(
                    run.font,
                    color=INDIGO if index == 0 else INK,
                    size=9,
                    bold=index == 0 or bold,
                )


def render_word(proposal: dict) -> bytes:
    document = Document()
    configure(document)
    document.core_properties.title = proposal["title"]
    kicker = document.add_paragraph(KICKER, style="Proposal Kicker")
    kicker.paragraph_format.space_before = Pt(125)
    kicker.paragraph_format.space_after = Pt(17)
    title = document.add_heading(proposal["title"], 0)
    title.paragraph_format.space_after = Pt(29)
    cover = panel_table(document, [1] * 4, PANEL, PANEL_BORDER)
    for cell, (label, value) in zip(cover.rows[0].cells, cover_cells(proposal)):
        cell_text(cell, label, value, accent=label == "Status")
    document.add_page_break()
    contents_panel(document)
    for label, value in full_cover_details(proposal):
        paragraph = document.add_paragraph()
        paragraph.add_run(label + " ").bold = True
        paragraph.add_run(value)

    for number, (key, title, lines) in enumerate(section_blocks(proposal), 1):
        heading = document.add_heading(title, 1)
        heading.paragraph_format.space_before = Pt(17)
        add_bookmark(heading, key, number)
        phases = diagram_phases(lines) if key == "plan" else []
        if phases:
            add_diagram(document, phases)
        for position, (kind, content) in enumerate(content_blocks(lines)):
            if kind == "table":
                add_content_table(document, content)
                continue
            style = {
                "heading": "Heading 2",
                "bullet": "List Bullet",
                "paragraph": "Normal",
            }[kind]
            paragraph = document.add_paragraph(style=style)
            for text, bold in inline_runs(content):
                run = paragraph.add_run(text)
                if bold:
                    run.bold = True
            if kind == "heading" or (phases and position == 0):
                paragraph.paragraph_format.space_before = Pt(10)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
