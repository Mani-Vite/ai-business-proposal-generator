import re
from collections.abc import Iterator
from dataclasses import dataclass

from ..proposal_tables import table_at
from ..schemas import SECTION_HEADINGS, SECTION_SHORT_HEADINGS

INK = "182235"
MUTED = "53627A"
INDIGO = "4F46B7"
PANEL = "F8FAFC"
PANEL_BORDER = "E2E8F0"
ACCENT_PANEL = "F5F4FF"
ACCENT_BORDER = "E7E6FF"
KICKER = "BUSINESS PROPOSAL"
DIAGRAM_TITLE = "Implementation sequence"

# Keep the phase heading contract in sync with frontend/static/js/diagram.js.
PHASE_HEADING = re.compile(
    r"Phase +([0-9]+): +(.+?)(?: +\[Weeks? ([1-9][0-9]{0,2})(?:-([1-9][0-9]{0,2}))?\])?",
    re.IGNORECASE | re.ASCII,
)
BOLD_TEXT = re.compile(r"(\*\*[^*]+\*\*)")


@dataclass(frozen=True)
class Phase:
    label: str
    start: int | None
    end: int | None


def metadata_cells(proposal: dict) -> list[tuple[str, str]]:
    fields = (("client_name", "Client"), ("budget", "Budget"), ("timeline", "Timeline"))
    return [(label, proposal[key] or "TBD") for key, label in fields] + [
        ("Status", "Draft")
    ]


COVER_VALUE_LIMIT = 120


def cover_cells(proposal: dict) -> list[tuple[str, str]]:
    return [
        (label, value if len(value) <= COVER_VALUE_LIMIT else "See proposal details")
        for label, value in metadata_cells(proposal)
    ]


def full_cover_details(proposal: dict) -> Iterator[tuple[str, str]]:
    return (
        (label, value)
        for label, value in metadata_cells(proposal)
        if len(value) > COVER_VALUE_LIMIT
    )


def contents_links() -> Iterator[tuple[str, str]]:
    for number, (key, heading) in enumerate(SECTION_SHORT_HEADINGS.items(), 1):
        yield key, f"{number}. {heading}"


def section_blocks(proposal: dict) -> Iterator[tuple[str, str, list[str]]]:
    for number, (key, heading) in enumerate(SECTION_HEADINGS.items(), 1):
        yield key, f"{number}. {heading}", proposal["sections"][key].splitlines()


def diagram_phases(lines: list[str]) -> list[Phase]:
    phases = []
    for line in lines:
        match = PHASE_HEADING.fullmatch(line.strip())
        if match:
            number, label, first, last = match.groups()
            label = label.strip()
            start = int(first) if first else None
            end = int(last or first) if first else None
            if (
                number.lstrip("0") != str(len(phases) + 1)
                or not 1 <= len(label) <= 32
                or "[" in label
                or (start is not None and not start <= end <= 104)
            ):
                return []
            phases.append(Phase(label, start, end))
    if len(phases) >= 3 and len({phase.label.lower() for phase in phases}) == len(
        phases
    ):
        return phases
    return []


def phase_labels(phases: list[Phase]) -> Iterator[tuple[str, str]]:
    for number, phase in enumerate(phases, 1):
        if phase.start is None:
            timing = f"Phase {number}"
        elif phase.start == phase.end:
            timing = f"Week {phase.start}"
        else:
            timing = f"Weeks {phase.start}–{phase.end}"
        yield timing, phase.label


def phase_rows(phases: list[Phase]) -> Iterator[list[tuple[str, str]]]:
    labels = list(phase_labels(phases))
    for start in range(0, len(labels), 5):
        yield labels[start : start + 5]


def inline_runs(text: str) -> Iterator[tuple[str, bool]]:
    for index, part in enumerate(BOLD_TEXT.split(text)):
        if part:
            yield (part[2:-2], True) if index % 2 else (part, False)


def content_blocks(lines: list[str]) -> Iterator[tuple[str, str | list[list[str]]]]:
    lines = [line.strip() for line in lines]
    index = 0
    while index < len(lines):
        if table := table_at(lines, index):
            yield "table", table.rows
            index = table.end
            continue
        line = lines[index]
        index += 1
        if not line:
            continue
        if line.startswith("## "):
            yield "heading", line[3:]
        elif PHASE_HEADING.fullmatch(line):
            yield "heading", line
        elif line.startswith("- "):
            yield "bullet", line[2:]
        else:
            yield "paragraph", line
