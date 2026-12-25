import unittest
from io import BytesIO
from shutil import which
from subprocess import run

from app.exports.pdf import render_pdf
from app.exports.word import render_word
from docx import Document


def proposal():
    rows = "\n".join(
        f"| Checkpoint {number} | Acceptance criteria |" for number in range(1, 65)
    )
    return {
        "title": "Website redesign",
        "client_name": "Flour & Crumb",
        "budget": "$15,000",
        "timeline": "Eight weeks",
        "sections": {
            "scope": "A refreshed storefront.",
            "solutions": "Mobile ordering.",
            "plan": "Implementation details.",
            "milestones": "## Launch gates\n\n| Milestone | Definition |\n| --- | --- |\n"
            + rows,
            "risks": "Plan for review delays.",
        },
    }


class ExportLayoutTests(unittest.TestCase):
    @unittest.skipUnless(
        which("pdftotext"), "Poppler pdftotext is required for PDF pagination checks"
    )
    def test_pdf_cover_and_repeating_table_headers(self):
        output = run(
            ["pdftotext", "-", "-"],
            input=render_pdf(proposal()),
            check=True,
            capture_output=True,
        )
        first, *pages = output.stdout.decode().split("\f")
        for text in ("Website redesign", "Flour & Crumb", "$15,000", "Eight weeks"):
            self.assertIn(text, first)
        self.assertNotIn("Contents", first)
        self.assertIn("A refreshed storefront.", pages[0])
        self.assertIn("Mobile ordering.", pages[0])
        self.assertIn("Launch gates", pages[0])
        self.assertIn("Checkpoint 1", pages[0])
        table_pages = [page for page in pages if "Checkpoint" in page]
        self.assertGreater(len(table_pages), 1)
        for page in table_pages:
            self.assertIn("Definition", page)

    @unittest.skipUnless(
        which("pdftotext"), "Poppler pdftotext is required for PDF timeline checks"
    )
    def test_a_sixth_phase_is_in_both_export_timelines(self):
        draft = proposal()
        draft["sections"]["plan"] = (
            "Phase 1: Discovery [Week 1]\n\n"
            "Phase 2: Design [Weeks 2-3]\n\n"
            "Phase 3: Build [Weeks 4-6]\n\n"
            "Phase 4: Testing [Week 7]\n\n"
            "Phase 5: Launch [Week 8]\n\n"
            "Phase 6: Support [Week 9]"
        )
        word = Document(BytesIO(render_word(draft)))
        phase_cells = [
            cell.text
            for table in word.tables
            for row in table.rows
            for cell in row.cells
        ]
        self.assertIn("Week 9\nSupport", phase_cells)
        output = run(
            ["pdftotext", "-", "-"],
            input=render_pdf(draft),
            check=True,
            capture_output=True,
        )
        text = output.stdout.decode()
        self.assertIn("Implementation timeline", text)
        self.assertGreaterEqual(text.count("Week 9"), 2)

    def test_word_cover_break_and_table_header(self):
        document = Document(BytesIO(render_word(proposal())))
        cover, contents, milestones = document.tables
        self.assertIn("Flour & Crumb", cover.cell(0, 0).text)
        self.assertIn("$15,000", cover.cell(0, 1).text)
        self.assertIn("Eight weeks", cover.cell(0, 2).text)
        self.assertTrue(cover._tbl.getnext().xpath(".//w:br[@w:type='page']"))
        self.assertIn("Contents", contents.cell(0, 0).text)
        self.assertTrue(milestones.rows[0]._tr.xpath("./w:trPr/w:tblHeader"))
        self.assertTrue(document.styles["Heading 1"].paragraph_format.keep_with_next)
