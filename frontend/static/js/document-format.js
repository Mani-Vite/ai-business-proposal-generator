function appendInline(node, text) {
  for (const [index, part] of text.split(/(\*\*[^*]+\*\*)/).entries()) {
    if (index % 2 === 0) node.append(part);
    else {
      const strong = document.createElement("strong");
      strong.textContent = part.slice(2, -2);
      node.append(strong);
    }
  }
}

function cells(line) {
  return line.startsWith("|") && line.endsWith("|") ? line.slice(1, -1).split(/(?<!\\)\|/).map((part) => part.trim().replace(/\\\|/g, "|")) : [];
}

function readTable(lines, index) {
  const columns = cells(lines[index]);
  const alignment = cells(lines[index + 1] || "");
  const firstRow = cells(lines[index + 2] || "");
  if (columns.length < 2 || columns.length > 8 || firstRow.length !== columns.length ||
      alignment.length !== columns.length || !alignment.every((cell) => /^:?-{3,}:?$/.test(cell))) return null;
  const rows = [];
  let next = index + 2;
  while (next < lines.length) {
    const row = cells(lines[next]);
    if (row.length !== columns.length) break;
    rows.push(row);
    next += 1;
  }
  return { columns, rows, next };
}

export function readTables(value) {
  const lines = value.split(/\r\n?|\n/).map((line) => line.trim());
  const tables = [];
  for (let index = 0; index < lines.length; index += 1) {
    const table = readTable(lines, index);
    if (table) {
      tables.push(table);
      index = table.next - 1;
    }
  }
  return tables;
}

export function renderSection(node, value) {
  node.replaceChildren();
  const lines = value.split(/\r\n?|\n/).map((line) => line.trim());
  let list = null;
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    if (line.startsWith("- ")) {
      if (!list) {
        list = document.createElement("ul");
        node.append(list);
      }
      const item = document.createElement("li");
      item.dataset.sourceLine = index;
      appendInline(item, line.slice(2));
      list.append(item);
      continue;
    }
    list = null;
    if (!line) continue;
    const parsed = readTable(lines, index);
    if (parsed) {
      const table = document.createElement("table");
      const header = table.createTHead().insertRow();
      for (const label of parsed.columns) {
        const cell = document.createElement("th");
        cell.scope = "col";
        appendInline(cell, label);
        header.append(cell);
      }
      const body = table.createTBody();
      for (const values of parsed.rows) {
        const row = body.insertRow();
        for (const text of values) appendInline(row.insertCell(), text);
      }
      index = parsed.next - 1;
      const wrapper = document.createElement("div");
      wrapper.className = "document-table";
      wrapper.append(table);
      node.append(wrapper);
      continue;
    }
    const heading = /^(?:## +|(?=Phase +[0-9]+:))/i.exec(line);
    const block = document.createElement(heading ? "h3" : "p");
    block.dataset.sourceLine = index;
    appendInline(block, heading ? line.slice(heading[0].length) : line);
    node.append(block);
  }
  node.toggleAttribute("data-empty", !node.hasChildNodes());
}

function inlineText(node) {
  if (node.nodeType === Node.TEXT_NODE) return node.data.replaceAll("\u00a0", " ");
  if (node.tagName === "BR") return "\n";
  const text = [...node.childNodes].map(inlineText).join("");
  if (["STRONG", "B"].includes(node.tagName) && text.trim()) {
    return text.replace(/\S(?:.*\S)?/g, "**$&**");
  }
  return ["P", "DIV"].includes(node.tagName) ? text + "\n" : text;
}

function serializeTable(table) {
  const rows = [...table.rows].map((row) => [...row.cells].map((cell) =>
    inlineText(cell).trim().replace(/\s*\n\s*/g, " ").replaceAll("|", "\\|")
  ));
  if (rows.length < 2 || rows[0].length < 2) return table.innerText;
  rows.splice(1, 0, rows[0].map(() => "---"));
  return rows.map((row) => "| " + row.join(" | ") + " |").join("\n");
}

function serializeSection(body) {
  const blocks = [];
  let pending = "";
  function flush() {
    if (pending.trim()) blocks.push(pending.trim());
    pending = "";
  }
  for (const node of body.childNodes) {
    const tag = node.tagName;
    if (tag === "UL" || tag === "OL") {
      flush();
      blocks.push([...node.children].map((item) => "- " + inlineText(item).trim().replace(/\s*\n\s*/g, " ")).join("\n"));
    } else if (tag === "TABLE" || node.classList?.contains("document-table")) {
      flush();
      const table = tag === "TABLE" ? node : node.querySelector("table");
      if (table) blocks.push(serializeTable(table));
    } else if (/^H[1-6]$/.test(tag) || tag === "P" || tag === "DIV") {
      flush();
      const content = inlineText(node).trim();
      if (content) {
        const heading = /^H[1-6]$/.test(tag) && !/^Phase +[0-9]+:/i.test(content);
        blocks.push((heading ? "## " : "") + content);
      }
    } else {
      pending += inlineText(node);
    }
  }
  flush();
  return blocks.join("\n\n");
}

export function connectSectionEditor(key, body, { onFocus, onEdit, getValue }) {
  const notice = document.querySelector('[data-edit-notice="' + key + '"]');
  body.contentEditable = "true";
  body.setAttribute("role", "textbox");
  body.setAttribute("aria-multiline", "true");
  body.setAttribute("aria-labelledby", "heading-" + key);

  body.addEventListener("focus", onFocus);
  body.addEventListener("blur", () => {
    notice.hidden = true;
    renderSection(body, getValue());
  });
  body.addEventListener("input", (event) => {
    if (event.isComposing) return;
    const value = serializeSection(body);
    if (value.length > 8000) {
      renderSection(body, getValue());
      notice.textContent = "This section can contain up to 8,000 characters.";
      notice.hidden = false;
      return;
    }
    body.toggleAttribute("data-empty", !value);
    notice.hidden = true;
    onEdit(value);
  });
  body.addEventListener("compositionend", () => body.dispatchEvent(new Event("input")));
  body.addEventListener("paste", (event) => {
    event.preventDefault();
    const text = event.clipboardData?.getData("text/plain");
    if (text) document.execCommand("insertText", false, text);
  });
  body.addEventListener("drop", (event) => event.preventDefault());
}
