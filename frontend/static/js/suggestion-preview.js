import { renderSection } from "./document-format.js";

function columnLabels(table) {
  return [...table.tHead.rows[0].cells].map((cell) => cell.textContent.toLowerCase());
}

function highlightTable(table, before) {
  const headings = columnLabels(table);
  const previous = columnLabels(before);
  const indexes = headings.map((label) => previous.indexOf(label));
  const previousRows = [...before.tBodies[0].rows];
  [...table.tHead.rows[0].cells].forEach((cell, index) => {
    if (indexes[index] === -1 || cell.innerHTML !== before.tHead.rows[0].cells[indexes[index]].innerHTML) {
      cell.classList.add("suggestion-change");
    }
  });
  [...table.tBodies[0].rows].forEach((row, position) => {
    const exact = previousRows.find((oldRow) => indexes.some((index) => index >= 0) &&
      indexes.every((index, column) => index < 0 || row.cells[column].innerHTML === oldRow.cells[index].innerHTML));
    const corresponding = exact || (table.tBodies[0].rows.length === previousRows.length ? previousRows[position] : null);
    [...row.cells].forEach((cell, column) => {
      if (cell.innerHTML !== corresponding?.cells[indexes[column]]?.innerHTML) {
        cell.classList.add("suggestion-change");
      }
    });
  });
}

export function renderSuggestionPreview(target, original, proposed) {
  const before = document.createElement("div");
  renderSection(before, original);
  renderSection(target, proposed);

  const previousText = [...before.querySelectorAll("p, h3, li")];
  for (const block of target.querySelectorAll("p, h3, li")) {
    const index = previousText.findIndex((old) => old.outerHTML === block.outerHTML);
    if (index < 0) block.classList.add("suggestion-change");
    else previousText.splice(index, 1);
  }

  const previousTables = [...before.querySelectorAll("table")];
  for (const table of target.querySelectorAll("table")) {
    const labels = columnLabels(table);
    const match = previousTables.reduce((best, old) => {
      const score = columnLabels(old).filter((label) => labels.includes(label)).length;
      return score > best.score ? { old, score } : best;
    }, { old: null, score: 0 });
    if (!match.old) {
      table.classList.add("suggestion-change");
      continue;
    }
    highlightTable(table, match.old);
    previousTables.splice(previousTables.indexOf(match.old), 1);
  }
}
