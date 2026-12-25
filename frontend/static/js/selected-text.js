import { renderSection } from "./document-format.js";

const BLOCK_SELECTOR = "p, li, h3";

function blockOffset(block, node, offset) {
  const range = document.createRange();
  range.selectNodeContents(block);
  range.setEnd(node, offset);
  return range.toString().length;
}

function sourceParts(text, start, end, offset) {
  const parts = [];
  let rendered = 0;
  let raw = 0;
  for (const [index, run] of text.split(/(\*\*[^*]+\*\*)/).entries()) {
    const delimiter = index % 2 ? 2 : 0;
    const length = run.length - 2 * delimiter;
    const first = Math.max(0, start - rendered);
    const last = Math.min(length, end - rendered);
    if (first < last) {
      const from = raw + delimiter + first;
      const selected = text.slice(from, raw + delimiter + last);
      if (selected.trim()) {
        const padding = selected.length - selected.trimStart().length;
        parts.push({ offset: offset + [...text.slice(0, from + padding)].length, text: selected.trim() });
      }
    }
    rendered += length;
    raw += run.length;
  }
  return parts;
}

function captureSelection(editors, sections, range) {
  const editor = Object.values(editors).find((node) =>
    node.contains(range.startContainer) && node.contains(range.endContainer));
  if (!editor || [...editor.querySelectorAll("table")].some((table) => range.intersectsNode(table))) return null;

  const excerpt = range.toString().trim();
  if (!excerpt || excerpt.length > 2000) return null;
  const key = editor.dataset.body;
  const original = sections[key];
  const baseline = document.createElement("div");
  renderSection(baseline, original);
  const blocks = [...editor.querySelectorAll(BLOCK_SELECTOR)];
  const baselineBlocks = [...baseline.querySelectorAll("[data-source-line]")];
  if (blocks.length !== baselineBlocks.length) return null;

  const lines = original.split(/(\r\n|\r|\n)/);
  const parts = [];
  const quoted = [];
  for (const [index, block] of blocks.entries()) {
    if (!range.intersectsNode(block)) continue;
    const start = block.contains(range.startContainer) ? blockOffset(block, range.startContainer, range.startOffset) : 0;
    const end = block.contains(range.endContainer) ? blockOffset(block, range.endContainer, range.endOffset) : block.textContent.length;
    if (end <= start) continue; // Browsers may place the selection boundary at the start of the next block.
    const match = baselineBlocks[index];
    if (match.textContent !== block.textContent) return null;
    const lineIndex = 2 * Number(match.dataset.sourceLine);
    const line = lines[lineIndex];
    const formatted = line.trimStart();
    if (match.matches("h3") && !formatted.startsWith("## ")) return null;
    const marker = /^(?:## +|- )/.exec(formatted)?.[0] || "";
    const prefix = line.length - formatted.length + marker.length;
    const offset = [...(lines.slice(0, lineIndex).join("") + line.slice(0, prefix))].length;
    parts.push(...sourceParts(line.slice(prefix).trimEnd(), start, end, offset));
    quoted.push(block.textContent.slice(start, end).trim());
  }
  return parts.length && parts.length <= 30 ? { key, original, excerpt: quoted.filter(Boolean).join("\n"), parts } : null;
}

export function connectSelectedText(editors, getSections, refine) {
  const button = document.querySelector("#refine-selection");
  const hint = document.querySelector("#refine-selection-hint");
  let selected;
  document.addEventListener("selectionchange", () => {
    if (document.activeElement === button) return;
    const selection = document.getSelection();
    const range = selection?.rangeCount && !selection.isCollapsed ? selection.getRangeAt(0) : null;
    const inProposal = range && Object.values(editors).some((editor) => range.intersectsNode(editor));
    selected = inProposal ? captureSelection(editors, getSections(), range) : null;
    button.hidden = !inProposal;
    button.disabled = !selected;
    hint.hidden = !inProposal || Boolean(selected);
  });
  button.addEventListener("pointerdown", (event) => event.preventDefault());
  button.addEventListener("click", () => {
    if (!selected || selected.original !== getSections()[selected.key]) return;
    const passage = selected;
    selected = null;
    button.hidden = true;
    document.getSelection().removeAllRanges();
    refine(passage);
  });
}
