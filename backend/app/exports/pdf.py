from html import escape
from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..schemas import SECTION_HEADINGS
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
    metadata_cells,
    phase_rows,
    section_blocks,
)

MARGIN = 57.6
REGULAR_FONT = TTFont("ProposalSans", "Vera.ttf")
BOLD_FONT = TTFont("ProposalSansBold", "VeraBd.ttf")
pdfmetrics.registerFont(REGULAR_FONT)
pdfmetrics.registerFont(BOLD_FONT)
pdfmetrics.registerFontFamily(
    "ProposalSans", normal="ProposalSans", bold="ProposalSansBold"
)
SUPPORTED_CHARACTERS = (
    REGULAR_FONT.face.charToGlyph.keys() & BOLD_FONT.face.charToGlyph.keys()
)


class UnsupportedPdfText(ValueError):
    pass


def validate_pdf_text(proposal):
    fields = [
        ("Proposal title", proposal["title"]),
        *metadata_cells(proposal),
        *(
            (heading, proposal["sections"][key])
            for key, heading in SECTION_HEADINGS.items()
        ),
    ]
    for label, text in fields:
        if any(
            not char.isspace() and ord(char) not in SUPPORTED_CHARACTERS
            for char in text
        ):
            raise UnsupportedPdfText(
                f"PDF export currently supports English text only. "
                f"Review “{label}” for unsupported characters and try again."
            )


def text_markup(text):
    return escape(text).replace("\n", "<br/>")


def color(value):
    return HexColor("#" + value)


def paragraph_style(name, *, size, leading, ink=INK, bold=False, **settings):
    return ParagraphStyle(
        name,
        fontName="ProposalSansBold" if bold else "ProposalSans",
        fontSize=size,
        leading=leading,
        textColor=color(ink),
        **settings,
    )


def panel(cells, width, fill, border):
    cell_width = width / len(cells)
    return Table(
        [cells],
        colWidths=[cell_width] * len(cells),
        hAlign="LEFT",
        splitInRow=1,
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), color(fill)),
                ("GRID", (0, 0), (-1, -1), 0.65, color(border)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        ),
    )


def cell_paragraph(label, value, *, accent=False, connector=False):
    def font(value, ink, size):
        text = text_markup(value)
        return f'<font color="#{ink}" size="{size}">{text}</font>'

    label_run = font(label, INDIGO if accent else MUTED, 8)
    if connector:
        label_run += f' <font name="Symbol" color="#{INDIGO}" size="9">&#8594;</font>'
    value_run = font(value, INDIGO if accent else INK, 10)
    return Paragraph(
        f"{label_run}<br/>{value_run}",
        paragraph_style("Cell", size=10, leading=14, bold=True),
    )


def inline_markup(text):
    return "".join(
        f"<b>{text_markup(run)}</b>" if bold else text_markup(run)
        for run, bold in inline_runs(text)
    )


def content_table(rows, width):
    header = paragraph_style(
        "Table Header", size=8.5, leading=12, bold=True, ink=INDIGO
    )
    body = paragraph_style("Table Body", size=8.5, leading=12)
    cells = [
        [
            Paragraph(inline_markup(value), header if index == 0 else body)
            for value in row
        ]
        for index, row in enumerate(rows)
    ]
    return Table(
        cells,
        colWidths=[width / len(rows[0])] * len(rows[0]),
        hAlign="LEFT",
        repeatRows=1,
        splitInRow=1,
        spaceBefore=5,
        spaceAfter=9,
        style=TableStyle(
            [
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [color(PANEL), color("FFFFFF")]),
                ("BACKGROUND", (0, 0), (-1, 0), color(ACCENT_PANEL)),
                ("GRID", (0, 0), (-1, -1), 0.5, color(PANEL_BORDER)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        ),
    )


class KeepHeadingWithStart(KeepTogether):
    """Keep a heading with the first part of content that can span pages."""

    def split(self, avail_width, avail_height):
        last = self._content[-1]
        if len(self._content) > 1 and isinstance(last, (Paragraph, Table)):
            self.wrap(avail_width, avail_height)
            _, content_height = last.wrap(avail_width, avail_height)
            remaining = avail_height - (self._H - content_height)
            if 0 < remaining < content_height and last.split(avail_width, remaining):
                # The document will split the content normally after placing the headings.
                return self._content[:]
        return super().split(avail_width, avail_height)


def draw_cover(canvas, document):
    width, height = letter
    canvas.setFillColor(color(INDIGO))
    canvas.rect(0, height - 12, width, 12, stroke=0, fill=1)
    canvas.setStrokeColor(color(ACCENT_BORDER))
    canvas.line(MARGIN, 68, width - MARGIN, 68)


def draw_footer(canvas, document):
    canvas.setFillColor(color(MUTED))
    canvas.setFont("ProposalSans", 8)
    canvas.drawRightString(letter[0] - MARGIN, 29, f"Page {document.page}")


def render_pdf(proposal: dict) -> bytes:
    validate_pdf_text(proposal)
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        title=proposal["title"],
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=48,
        bottomMargin=48,
    )
    document.keepTogetherClass = KeepHeadingWithStart
    width = document.width - 12
    kicker = paragraph_style(
        "Kicker", size=11, leading=16, bold=True, ink=INDIGO, spaceAfter=17
    )
    title = paragraph_style("Title", size=35, leading=41, bold=True, spaceAfter=29)
    heading = paragraph_style(
        "Section",
        size=16,
        leading=21,
        bold=True,
        ink=INDIGO,
        spaceBefore=17,
        spaceAfter=8,
        keepWithNext=True,
    )
    body = paragraph_style("Body", size=10.5, leading=15, spaceAfter=7)
    bullet = paragraph_style(
        "Bullet", size=10.5, leading=15, spaceAfter=5, leftIndent=13
    )
    phase = paragraph_style(
        "Phase",
        size=10.5,
        leading=15,
        bold=True,
        spaceBefore=4,
        spaceAfter=3,
        keepWithNext=True,
    )
    caption = paragraph_style(
        "Caption",
        size=9,
        leading=13,
        bold=True,
        ink=INDIGO,
        spaceAfter=5,
        keepWithNext=True,
    )
    contents = paragraph_style("Contents", size=8.5, leading=12, ink=INDIGO)

    links = " &#160; ".join(
        f'<link href="#section_{key}">{escape(label)}</link>'
        for key, label in contents_links()
    )
    story = [
        Spacer(1, 125),
        Paragraph(KICKER, kicker),
        Paragraph(text_markup(proposal["title"]), title),
        panel(
            [
                cell_paragraph(label, value, accent=label == "Status")
                for label, value in cover_cells(proposal)
            ],
            width,
            PANEL,
            PANEL_BORDER,
        ),
        PageBreak(),
        panel(
            [
                Paragraph(
                    f'<font color="#{MUTED}"><b>Contents</b></font> &#160; {links}',
                    contents,
                )
            ],
            width,
            ACCENT_PANEL,
            ACCENT_BORDER,
        ),
    ]
    for label, value in full_cover_details(proposal):
        story.append(Paragraph(f"<b>{escape(label)}</b> {text_markup(value)}", body))

    for key, label, lines in section_blocks(proposal):
        story.append(Paragraph(f'<a name="section_{key}"/>{escape(label)}', heading))
        phases = diagram_phases(lines) if key == "plan" else []
        if phases:
            timed = any(item.start is not None for item in phases)
            story.append(
                Paragraph(
                    "Implementation timeline" if timed else DIAGRAM_TITLE, caption
                )
            )
            for row in phase_rows(phases):
                phase_cells = [
                    cell_paragraph(
                        name,
                        label,
                        accent=True,
                        connector=not timed and position < len(row) - 1,
                    )
                    for position, (name, label) in enumerate(row)
                ]
                story.extend(
                    [
                        panel(phase_cells, width, ACCENT_PANEL, ACCENT_BORDER),
                        Spacer(1, 7),
                    ]
                )
        for kind, content in content_blocks(lines):
            if kind == "table":
                story.append(content_table(content, width))
            elif kind == "bullet":
                story.append(Paragraph(inline_markup(content), bullet, bulletText="•"))
            else:
                story.append(
                    Paragraph(
                        inline_markup(content), phase if kind == "heading" else body
                    )
                )

    document.build(story, onFirstPage=draw_cover, onLaterPages=draw_footer)
    return buffer.getvalue()
