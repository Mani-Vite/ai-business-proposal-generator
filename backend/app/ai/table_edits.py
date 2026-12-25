import re

from ..proposal_tables import (
    MAX_TABLE_COLUMNS,
    ProposalTable,
    proposal_tables,
    table_lines,
)

REMOVE_STRUCTURE = re.compile(
    r"(?:^|\b(?:and|then)\s+)(?:please\s+)?"
    r"(?:remove|drop|delete|replace|rename|rebuild|restructure)\b"
    r"(?:(?!\b(?:and|then|but)\b)[^.!?\n])*\b(?:column|table|header)s?\b",
    re.IGNORECASE,
)


class TableEditConflict(Exception):
    """A missing column cannot be restored without guessing at row identity."""


def normalize(value: str) -> str:
    return " ".join(value.replace("**", "").casefold().split())


def row_matches(
    original: ProposalTable,
    replacement: ProposalTable,
    shared: list[tuple[int, int]],
) -> tuple[int, ...]:
    if len(original.rows) != len(replacement.rows):
        raise TableEditConflict
    matches = set()
    for old_index, new_index in shared:
        original_keys = [normalize(row[old_index]) for row in original.rows[1:]]
        new_keys = [normalize(row[new_index]) for row in replacement.rows[1:]]
        if (
            all(original_keys)
            and len(set(original_keys)) == len(original_keys)
            and set(original_keys) == set(new_keys)
        ):
            positions = {key: index for index, key in enumerate(original_keys, 1)}
            matches.add(tuple(positions[key] for key in new_keys))
    if len(matches) != 1:
        raise TableEditConflict
    return matches.pop()


def preserve_table_columns(original: str, replacement: str, request: str) -> str:
    if REMOVE_STRUCTURE.search(request.strip()):
        return replacement
    old_tables = proposal_tables(original.splitlines())
    if not old_tables:
        return replacement
    new_lines = replacement.splitlines()
    new_tables = proposal_tables(new_lines)
    if len(new_tables) < len(old_tables):
        raise TableEditConflict

    pending = list(new_tables)
    patches = []
    for old_table in old_tables:
        headers = [normalize(header) for header in old_table.rows[0]]
        headers_set = set(headers)
        scores = [
            len(headers_set.intersection(map(normalize, table.rows[0])))
            for table in pending
        ]
        best = max(scores, default=0)
        if best < 2 or scores.count(best) != 1:
            raise TableEditConflict
        new_table = pending.pop(scores.index(best))
        new_headers = [normalize(header) for header in new_table.rows[0]]
        missing = [
            index for index, header in enumerate(headers) if header not in new_headers
        ]
        if not missing:
            continue
        if len(new_headers) + len(missing) > MAX_TABLE_COLUMNS or len(
            headers_set
        ) != len(headers):
            raise TableEditConflict
        shared = [
            (index, new_headers.index(header))
            for index, header in enumerate(headers)
            if header in new_headers
        ]
        matches = row_matches(old_table, new_table, shared)
        new_rows = [
            row + [old_table.rows[old_row][column] for column in missing]
            for row, old_row in zip(new_table.rows, (0, *matches), strict=True)
        ]
        patches.append((new_table.start, new_table.end, table_lines(new_rows)))

    if not patches:
        return replacement
    for start, end, lines in sorted(patches, reverse=True):
        new_lines[start:end] = lines
    result = "\n".join(new_lines)
    if len(result) > 8000:
        raise TableEditConflict
    return result
