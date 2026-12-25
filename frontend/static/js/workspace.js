import { request } from "./api.js";
import { connectChat } from "./chat.js";
import { DraftSave } from "./save.js";
import { connectSaveConflict } from "./save-conflict.js";
import { connectTimelineEditor, renderPhaseDiagram } from "./diagram.js";
import { connectLayout } from "./layout.js";
import { connectSectionEditor, renderSection } from "./document-format.js";

const workspace = document.querySelector("#workspace");
const url = "/api/proposals/" + workspace.dataset.proposalId;
const paper = document.querySelector("#proposal-paper");
const canvas = document.querySelector("#canvas");
const notice = document.querySelector("#workspace-status");
const indicator = document.querySelector("#save-state");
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
const titleInputs = [document.querySelector("#bar-title"), document.querySelector("#doc-title")];
const exportButtons = [...document.querySelectorAll("[data-format]")];
let active = null;
let jumpPosition = null;
connectLayout();
const bodies = {};

function showNotice(message) {
  notice.textContent = message;
  notice.hidden = !message;
}

function selectSection(key) {
  const changed = active !== key;
  active = key;
  const page = thumbnails.findIndex((button) => button.dataset.jump === key) + 1;
  document.querySelector("#page-position").textContent = page + " / " + thumbnails.length;
  document.querySelector("#page-progress").value = page;
  document.querySelector("#active-section").textContent = headings[key];
  for (const button of thumbnails) {
    if (button.dataset.jump === key) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
  if (changed) document.dispatchEvent(new Event("proposal:section-changed"));
}

function updateEditor(key, value, redraw = true) {
  bodies[key] = value;
  const preview = editors[key];
  if (redraw) renderSection(preview, value);
  const excerpt = [...preview.querySelectorAll("h3, p:not(.empty-section), li, td")]
    .slice(0, 3).map((node) => node.textContent).join(" ");
  previews[key].textContent = excerpt || "Empty section";
  if (key === "plan") renderPhaseDiagram(value);
}

function jumpTo(key) {
  selectSection(key);
  const sheet = document.querySelector("#page-" + key);
  const section = document.querySelector("#section-" + key);
  canvas.scrollTop += sheet.getBoundingClientRect().top - canvas.getBoundingClientRect().top - 16;
  jumpPosition = canvas.scrollTop;
  section.classList.remove("section-highlight");
  requestAnimationFrame(() => section.classList.add("section-highlight"));
}

function exportFilename(response, format) {
  const match = /filename\*=UTF-8''([^;]+)/i.exec(response.headers.get("Content-Disposition") || "");
  return match ? decodeURIComponent(match[1]) : "proposal." + format;
}

function connectExport(save) {
  document.addEventListener("click", (event) => {
    if (!menu.contains(event.target)) menu.open = false;
  });
  menu.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
  for (const button of exportButtons) {
    button.disabled = false;
    button.addEventListener("click", async () => {
      menu.open = false;
      const format = button.dataset.format;
      exportButtons.forEach((item) => { item.disabled = true; });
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
        exportButtons.forEach((item) => { item.disabled = false; });
      }
    });
  }
}

async function loadWorkspace() {
  const draft = await request(url);
  const save = new DraftSave(draft, (data) => request(url, { method: "PATCH", data }),
    (state, error) => {
      indicator.textContent = state;
      indicator.dataset.state = state;
      retry.hidden = !error;
      retry.textContent = state === "Conflict" ? "Review changes" : "Retry save";
      showNotice(error || "");
    });
  indicator.textContent = "Saved";
  indicator.dataset.state = "Saved";
  window.addEventListener("beforeunload", (event) => {
    if (save.pending) {
      event.preventDefault();
      event.returnValue = true;
    }
  });

  const documentTitle = titleInputs[1];
  function reflowTitle() {
    documentTitle.style.height = "auto";
    documentTitle.style.height = documentTitle.scrollHeight + "px";
  }
  for (const input of titleInputs) {
    input.value = draft.title;
    input.disabled = false;
    input.addEventListener("input", () => {
      const title = input.value.replace(/[\r\n]+/g, " ");
      for (const field of titleInputs) if (field.value !== title) field.value = title;
      reflowTitle();
      save.editField("title", input.value.trim());
    });
  }
  for (const input of document.querySelectorAll("[data-field]")) {
    const field = input.dataset.field;
    input.value = draft[field] ?? "";
    input.addEventListener("input", () => save.editField(field, input.value.trim() || null));
  }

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
      onEdit: (value) => {
        if (bodies[key] === value) return;
        updateEditor(key, value, false);
        save.editSection(key, value);
      },
    });
  }
  for (const button of document.querySelectorAll("[data-jump]")) {
    button.disabled = false;
    button.addEventListener("click", () => jumpTo(button.dataset.jump));
  }
  canvas.addEventListener("scroll", () => {
    if (canvas.scrollTop === jumpPosition) return;
    jumpPosition = null;
    const boundary = canvas.getBoundingClientRect().top + Math.min(150, canvas.clientHeight * 0.3);
    const current = [...sectionNodes].reverse().find((node) => node.closest(".paper").getBoundingClientRect().top <= boundary);
    if (current) selectSection(current.dataset.key);
  }, { passive: true });
  selectSection(sectionNodes[0].dataset.key);

  function editSection(key, value) {
    if (editors[key] === document.activeElement) editors[key].blur();
    updateEditor(key, value);
    save.editSection(key, value);
    jumpTo(key);
  }

  connectTimelineEditor(() => bodies.plan, (value) => editSection("plan", value));
  connectChat({
    url, draftSave: save, headings, history: draft.chat_messages,
    getActive: () => active,
    getSections: () => ({ ...bodies }),
    editSection,
  });
  connectSaveConflict({
    save,
    labels: { title: "Proposal title", client_name: "Client", ...headings },
    button: retry,
    loadLatest: () => request(url),
    applyDraft: (merged) => {
      for (const input of titleInputs) input.value = merged.title;
      reflowTitle();
      for (const input of document.querySelectorAll("[data-field]")) {
        input.value = merged[input.dataset.field] ?? "";
      }
      for (const [key, value] of Object.entries(merged.sections)) updateEditor(key, value);
    },
  });
  connectExport(save);
}

loadWorkspace().catch((error) => {
  indicator.textContent = "Draft unavailable";
  showNotice(error.message);
});
