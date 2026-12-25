import re
from dataclasses import dataclass

MAX_TABLE_COLUMNS = 8
TABLE_SEPARATOR = re.compile(r":?-{3,}:?")


@dataclass(frozen=True)
class ProposalTable:
    start: int
    end: int
    rows: list[list[str]]


def table_cells(line: str) -> list[str]:
    if not (line.startswith("|") and line.endswith("|")):
        return []
    return [
        part.strip().replace(r"\|", "|") for part in re.split(r"(?<!\\)\|", line[1:-1])
    ]


def table_at(lines: list[str], index: int) -> ProposalTable | None:
    headings = table_cells(lines[index].strip())
    if not 2 <= len(headings) <= MAX_TABLE_COLUMNS or index + 2 >= len(lines):
        return None
    separator = table_cells(lines[index + 1].strip())
    if len(separator) != len(headings) or not all(
        map(TABLE_SEPARATOR.fullmatch, separator)
    ):
        return None

    rows = [headings]
    end = index + 2
    while end < len(lines):
        row = table_cells(lines[end].strip())
        if len(row) != len(headings):
            break
        rows.append(row)
        end += 1
    return ProposalTable(index, end, rows) if len(rows) > 1 else None


def proposal_tables(lines: list[str]) -> list[ProposalTable]:
    tables = []
    index = 0
    while index < len(lines):
        if table := table_at(lines, index):
            tables.append(table)
            index = table.end
        else:
            index += 1
    return tables


def table_lines(rows: list[list[str]]) -> list[str]:
    with_separator = [rows[0], ["---"] * len(rows[0]), *rows[1:]]
    return [
        "| " + " | ".join(cell.replace("|", r"\|") for cell in row) + " |"
        for row in with_separator
    ]
