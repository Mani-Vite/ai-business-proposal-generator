import { request } from "./api.js";
import { connectChat } from "./chat.js";
import { DraftSave } from "./save.js";
import { EditHistory } from "./edit-history.js";
import { connectSelectedText } from "./selected-text.js";
import { connectVersions } from "./versions.js";
import { connectSaveConflict } from "./save-conflict.js";
import { connectTimelineEditor, renderPhaseDiagram } from "./diagram.js";
import { reviewDraft } from "./export-review.js";
import { renderSuggestionPreview } from "./suggestion-preview.js";
import { connectLayout } from "./layout.js";
import { connectSectionEditor, renderSection } from "./document-format.js";

const workspace = document.querySelector("#workspace");
const url = "/api/proposals/" + workspace.dataset.proposalId;
const paper = document.querySelector("#proposal-paper");
const canvas = document.querySelector("#canvas");
const viewBar = document.querySelector(".document-view-bar");
const viewButtons = [...viewBar.querySelectorAll("[data-document-view]")];
const undoButton = document.querySelector("#undo-edit");
const redoButton = document.querySelector("#redo-edit");
const historyStatus = document.querySelector("#edit-history-status");
const pageGrid = document.querySelector("#proposal-grid");
const gridCards = [...pageGrid.querySelectorAll("[data-grid-page]")];
const sheets = Object.fromEntries([...paper.children].map((sheet) => [sheet.id.slice(5), sheet]));
const notice = document.querySelector("#workspace-status");
const indicator = document.querySelector("#save-state");
const toolbarPagePosition = document.querySelector("#toolbar-page-position");
const retry = document.querySelector("#retry-save");
const menu = document.querySelector("#export-menu");
const sectionNodes = [...document.querySelectorAll(".document-section")];
const editors = Object.fromEntries([...document.querySelectorAll("[data-body]")]
  .map((node) => [node.dataset.body, node]));
const previews = Object.fromEntries([...document.querySelectorAll("[data-preview]")]
  .map((node) => [node.dataset.preview, node]));
const headings = Object.fromEntries(sectionNodes.map((node) => [
  node.dataset.key, node.querySelector("h2").textContent.trim().replace(/^\d+\.\s*/, ""),
]));
const thumbnails = [...document.querySelectorAll(".thumbnail")];
const sectionLinks = [...document.querySelectorAll(".contents [data-jump]")];
const titleInputs = [document.querySelector("#bar-title"), document.querySelector("#doc-title")];
const metadataInputs = [...document.querySelectorAll("[data-field]")];
const paneNav = document.querySelector(".workspace-panes");
const paneButtons = [...paneNav.querySelectorAll("[data-workspace-pane]")];
const exportButtons = [...document.querySelectorAll("[data-format]")];
let active = null;
let jumpPosition = null;
let openPreview = null;
connectLayout();
const bodies = {};

function selectPane(pane) {
  if (workspace.dataset.mobilePane === pane) return;
  workspace.dataset.mobilePane = pane;
  for (const button of paneButtons) {
    button.setAttribute("aria-pressed", button.dataset.workspacePane === pane ? "true" : "false");
  }
}

for (const button of paneButtons) {
  button.addEventListener("click", () => selectPane(button.dataset.workspacePane));
}

function showNotice(message) {
  notice.textContent = message;
  notice.hidden = !message;
}

function selectSection(key) {
  const changed = active !== key;
  active = key;
  const page = thumbnails.findIndex((button) => button.dataset.jump === key) + 1;
  document.querySelector("#page-position").textContent = page + " / " + thumbnails.length;
  toolbarPagePosition.textContent = `Page ${page} of ${thumbnails.length}`;
  document.querySelector("#page-progress").value = page;
  document.querySelector("#active-section").textContent = headings[key];
  for (const button of [...thumbnails, ...sectionLinks]) {
    if (button.dataset.jump === key) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
  for (const card of gridCards) {
    if (card.dataset.gridPage === key) card.setAttribute("aria-current", "page");
    else card.removeAttribute("aria-current");
  }
  if (changed) document.dispatchEvent(new Event("proposal:section-changed"));
}

function updateEditor(key, value, redraw = true) {
  if (bodies[key] !== value && openPreview?.key === key) closePreview();
  bodies[key] = value;
  const preview = editors[key];
  if (redraw) renderSection(preview, value);
  const excerpt = [...preview.querySelectorAll("h3, p:not(.empty-section), li, td")]
    .slice(0, 3).map((node) => node.textContent).join(" ");
  previews[key].textContent = excerpt || "Empty section";
  if (key === "plan") renderPhaseDiagram(value);
  if (!pageGrid.hidden) refreshGridPage(key);
}

function reflowTitle() {
  if (!canvas.clientWidth || paper.hidden) return;
  const field = titleInputs[1];
  field.style.height = "auto";
  field.style.height = field.scrollHeight + "px";
}

function refreshGridPage(key) {
  const source = sheets[key];
  const card = gridCards.find((item) => item.dataset.gridPage === key);
  const copy = source.cloneNode(true);
  copy.classList.add("page-grid-paper");
  copy.removeAttribute("id");
  copy.querySelectorAll("[id]").forEach((element) => element.removeAttribute("id"));
  copy.querySelectorAll("[data-suggestion-document], [data-edit-notice], .timeline-heading button")
    .forEach((element) => element.remove());
  const previewBody = copy.querySelector("[data-body]");
  previewBody.hidden = false;
  previewBody.removeAttribute("contenteditable");
  renderSection(previewBody, bodies[key]);
  for (const field of copy.querySelectorAll("input, textarea")) {
    const text = document.createElement(field.matches("textarea") ? "p" : "span");
    text.className = field.matches("textarea") ? "doc-title" : "page-grid-value";
    text.textContent = field.value || field.placeholder;
    field.replaceWith(text);
  }
  card.querySelector(".page-grid-preview").replaceChildren(copy);
}

function setDocumentView(view) {
  const grid = view === "grid";
  if (pageGrid.hidden === !grid) return;
  if (grid) {
    for (const card of gridCards) refreshGridPage(card.dataset.gridPage);
  }
  paper.hidden = grid;
  pageGrid.hidden = !grid;
  for (const button of viewButtons) {
    button.setAttribute("aria-pressed", button.dataset.documentView === view ? "true" : "false");
  }
  if (grid) canvas.scrollTop = 0;
  else reflowTitle();
}

function jumpTo(key, destination) {
  selectPane("document");
  setDocumentView("single");
  selectSection(key);
  const sheet = sheets[key];
  const section = document.querySelector("#section-" + key);
  canvas.scrollTop += (destination || sheet).getBoundingClientRect().top - canvas.getBoundingClientRect().top - viewBar.offsetHeight - 16;
  jumpPosition = canvas.scrollTop;
  section.classList.remove("section-highlight");
  requestAnimationFrame(() => section.classList.add("section-highlight"));
}

function closePreview(owner) {
  if (!openPreview || (owner && openPreview.owner !== owner)) return;
  const { key, panel } = openPreview;
  panel.hidden = true;
  editors[key].hidden = false;
  openPreview = null;
}

function showPreview(key, original, proposed, owner) {
  closePreview();
  const panel = document.querySelector(`[data-suggestion-document="${key}"]`);
  const target = panel.querySelector("[data-suggestion-body]");
  const swap = panel.querySelector("[data-swap-preview]");
  const note = panel.querySelector("[data-preview-note]");
  let showingOriginal = false;
  function render() {
    if (showingOriginal) renderSuggestionPreview(target, proposed, original);
    else renderSuggestionPreview(target, original, proposed);
    swap.textContent = showingOriginal ? "Show suggestion" : "Show original";
    note.textContent = showingOriginal
      ? "Highlights show text that will be replaced or removed."
      : "Highlights show additions and edits.";
  }
  swap.onclick = () => {
    showingOriginal = !showingOriginal;
    render();
  };
  render();
  editors[key].hidden = true;
  panel.hidden = false;
  openPreview = { key, panel, owner };
  const close = panel.querySelector("[data-close-preview]");
  close.onclick = () => {
    closePreview(owner);
    selectPane("assistant");
    owner.focus();
  };
  selectPane("document");
  setDocumentView("single");
  const change = target.querySelector(".suggestion-change");
  const offset = change && change.getBoundingClientRect().top - panel.getBoundingClientRect().top;
  jumpTo(key, offset > canvas.clientHeight / 2 ? change : panel);
  close.focus({ preventScroll: true });
}

function exportFilename(response, format) {
  const match = /filename\*=UTF-8''([^;]+)/i.exec(response.headers.get("Content-Disposition") || "");
  return match ? decodeURIComponent(match[1]) : "proposal." + format;
}

function connectExport(save) {
  const dialog = document.querySelector("#export-review");
  const summary = document.querySelector("#export-review-summary");
  const list = document.querySelector("#export-review-issues");
  const confirm = document.querySelector("#confirm-export");
  let format;
  let downloading = false;

  document.addEventListener("click", (event) => {
    if (!menu.contains(event.target)) menu.open = false;
  });
  menu.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
  document.querySelector("#cancel-export-review").addEventListener("click", () => dialog.close());
  for (const button of exportButtons) {
    button.disabled = false;
    button.addEventListener("click", () => {
      menu.open = false;
      format = button.dataset.format;
      const metadata = Object.fromEntries(metadataInputs.map((input) => [input.dataset.field, input.value]));
      const issues = reviewDraft({ ...metadata, sections: bodies });
      summary.textContent = issues.length ? "Review these items before sharing the proposal." : "Confirm the proposal details before downloading.";
      list.replaceChildren();
      for (const { target, message } of issues) {
        const item = document.createElement("li");
        const link = document.createElement("button");
        link.type = "button";
        link.textContent = headings[target] || { client_name: "Client", budget: "Budget", timeline: "Timeline" }[target];
        link.addEventListener("click", () => {
          dialog.close();
          closePreview();
          if (headings[target]) {
            const heading = document.querySelector("#heading-" + target);
            jumpTo(target, heading);
            heading.focus({ preventScroll: true });
          } else {
            jumpTo("scope");
            metadataInputs.find((input) => input.dataset.field === target).focus();
          }
        });
        item.append(link, document.createTextNode(" " + message));
        list.append(item);
      }
      confirm.textContent = "Download " + (format === "pdf" ? "PDF" : "Word");
      dialog.showModal();
    });
  }
  confirm.addEventListener("click", async () => {
    if (downloading) return;
    downloading = true;
    dialog.close();
    exportButtons.forEach((item) => { item.disabled = true; });
    menu.querySelector("summary").focus();
    try {
      await save.flush();
      const response = await request(url + "/export?" + new URLSearchParams({
        format, revision: save.revision,
      }), { binary: true });
      const href = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = href;
      link.download = exportFilename(response, format);
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(href), 1000);
      showNotice("");
    } catch (error) {
      showNotice(error.message);
    } finally {
      downloading = false;
      exportButtons.forEach((item) => { item.disabled = false; });
    }
  });
}

async function loadWorkspace() {
  const draft = await request(url);
  const save = new DraftSave(draft, (data) => request(url, { method: "PATCH", data }),
    (state, error) => {
      indicator.textContent = state === "Saved" ? "Auto-saved" : state;
      indicator.dataset.state = state;
      retry.hidden = !error;
      retry.textContent = state === "Conflict" ? "Review changes" : "Retry save";
      showNotice(error || "");
    });
  indicator.textContent = "Auto-saved";
  indicator.dataset.state = "Saved";
  window.addEventListener("beforeunload", (event) => {
    if (save.pending) {
      event.preventDefault();
      event.returnValue = true;
    }
  });

  const history = new EditHistory();
  const documentTitle = titleInputs[1];
  const fields = Object.fromEntries(metadataInputs.map((input) => [input.dataset.field, [input]]));
  fields.title = titleInputs;
  const fieldValues = {};

  function updateHistoryButtons() {
    undoButton.disabled = !history.past.length;
    redoButton.disabled = !history.future.length;
  }

  function setField(key, text, typing = false) {
    const value = text.trim() || (key === "title" ? "" : null);
    const before = fieldValues[key];
    fieldValues[key] = value;
    for (const input of fields[key]) {
      if (input.value !== text) input.value = text;
    }
    if (key === "title") reflowTitle();
    if (!pageGrid.hidden) refreshGridPage("scope");
    if (typing) history.record({ kind: "field", key, before, after: value }, { typing: true });
    if (before !== value) save.editField(key, value);
    updateHistoryButtons();
  }

  for (const [key, inputs] of Object.entries(fields)) {
    fieldValues[key] = draft[key];
    for (const input of inputs) {
      input.value = draft[key] ?? "";
      input.disabled = false;
      input.addEventListener("input", () => setField(key, input.value.replace(/[\r\n]+/g, " "), true));
      input.addEventListener("blur", () => history.seal());
    }
  }

  function setSection(key, value, { record = true, typing = false } = {}) {
    const before = bodies[key];
    if (before === value) return;
    if (record) history.record({ kind: "section", key, before, after: value }, { typing });
    updateEditor(key, value, !typing);
    save.editSection(key, value);
    updateHistoryButtons();
  }

  function applyHistory(direction) {
    const change = history[direction]();
    if (!change) return;
    const { kind, key, before, after } = change;
    const value = direction === "undo" ? before : after;
    const scrollTop = canvas.scrollTop;
    if (kind === "section") setSection(key, value, { record: false });
    else setField(key, value ?? "");
    canvas.scrollTop = scrollTop;
    historyStatus.textContent = direction === "undo" ? "Edit undone." : "Edit redone.";
    // Keep the history accessible when the activated control runs out of entries.
    const button = direction === "undo" ? undoButton : redoButton;
    const alternate = direction === "undo" ? redoButton : undoButton;
    if (button.disabled) alternate.focus({ preventScroll: true });
  }
  undoButton.addEventListener("click", () => applyHistory("undo"));
  redoButton.addEventListener("click", () => applyHistory("redo"));

  documentTitle.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) event.preventDefault();
  });
  paper.hidden = false;
  reflowTitle();
  new ResizeObserver(reflowTitle).observe(canvas);
  for (const [key, editor] of Object.entries(editors)) {
    updateEditor(key, draft.sections[key]);
    connectSectionEditor(key, editor, {
      onFocus: () => selectSection(key),
      getValue: () => bodies[key],
      onEdit: (value) => setSection(key, value, { typing: true }),
    });
    editor.addEventListener("blur", () => history.seal());
  }
  for (const button of document.querySelectorAll("[data-jump]")) {
    button.disabled = false;
    button.addEventListener("click", () => {
      const key = button.dataset.jump;
      const fromMobilePages = button.classList.contains("thumbnail") && paneNav.getClientRects().length;
      const heading = fromMobilePages ? document.querySelector("#heading-" + key) : null;
      jumpTo(key, heading);
      heading?.focus({ preventScroll: true });
    });
  }
  for (const button of viewButtons) {
    button.disabled = false;
    button.addEventListener("click", () => {
      if (button.dataset.documentView === "grid") setDocumentView("grid");
      else if (!pageGrid.hidden) jumpTo(active);
    });
  }
  const scalePreviews = new ResizeObserver((entries) => {
    for (const { target, contentRect } of entries) {
      if (contentRect.width) target.style.setProperty("--page-preview-scale", contentRect.width / 720);
    }
  });
  for (const card of gridCards) {
    scalePreviews.observe(card.querySelector(".page-grid-preview"));
    card.querySelector("button").addEventListener("click", () => {
      const key = card.dataset.gridPage;
      const heading = document.querySelector("#heading-" + key);
      jumpTo(key, key === "scope" ? undefined : heading);
      heading.focus({ preventScroll: true });
    });
  }
  canvas.addEventListener("scroll", () => {
    if (!pageGrid.hidden || !canvas.clientHeight || canvas.scrollTop === jumpPosition) return;
    jumpPosition = null;
    const boundary = canvas.getBoundingClientRect().top + Math.min(150, canvas.clientHeight * 0.3);
    const current = [...sectionNodes].reverse().find((node) => node.closest(".paper").getBoundingClientRect().top <= boundary);
    if (current) selectSection(current.dataset.key);
  }, { passive: true });
  selectSection(sectionNodes[0].dataset.key);

  connectTimelineEditor(() => bodies.plan, (value) => {
    setSection("plan", value);
    save.flush().catch(() => {});
  });
  const refinePassage = connectChat({
    url, draftSave: save, headings, history: draft.chat_messages,
    getActive: () => active,
    getSections: () => ({ ...bodies }),
    showPreview, closePreview,
    applySuggestion(key, proposed) {
      const heading = document.querySelector("#heading-" + key);
      setSection(key, proposed);
      jumpTo(key, heading);
      heading.focus({ preventScroll: true });
    },
  });
  connectSelectedText(editors, () => bodies, (passage) => {
    selectSection(passage.key);
    selectPane("assistant");
    refinePassage(passage);
  });

  function applyDraft(merged) {
    history.clear();
    updateHistoryButtons();
    for (const [key, inputs] of Object.entries(fields)) {
      fieldValues[key] = merged[key];
      for (const input of inputs) input.value = merged[key] ?? "";
    }
    reflowTitle();
    for (const [key, value] of Object.entries(merged.sections)) updateEditor(key, value);
  }

  connectSaveConflict({
    save,
    labels: { title: "Proposal title", client_name: "Client", ...headings },
    button: retry,
    loadLatest: () => request(url),
    applyDraft,
  });
  connectVersions({ url, save, headings, applyDraft });
  connectExport(save);
}

loadWorkspace().catch((error) => {
  indicator.textContent = "Draft unavailable";
  showNotice(error.message);
});
