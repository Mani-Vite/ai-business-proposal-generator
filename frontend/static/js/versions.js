import { request } from "./api.js";
import { renderSection } from "./document-format.js";

export function connectVersions({ url, save, headings, applyDraft }) {
  const open = document.querySelector("#open-versions");
  const dialog = document.querySelector("#versions-dialog");
  const close = document.querySelector("#close-versions");
  const form = document.querySelector("#save-version-form");
  const list = document.querySelector("#version-list");
  const listView = document.querySelector("#version-list-view");
  const preview = document.querySelector("#version-preview");
  const notice = document.querySelector("#version-notice");
  const content = document.querySelector("#version-content");
  const previewTitle = document.querySelector("#version-preview-title");
  const back = document.querySelector("#back-to-versions");
  const restore = document.querySelector("#restore-version");
  const saveButton = form.querySelector('button[type="submit"]');
  const name = form.elements.version_name;
  const endpoint = url + "/versions";
  const formatter = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
  let busy = false;
  let selected = null;

  function report(message, error = false) {
    notice.textContent = message;
    notice.hidden = !message;
    notice.classList.toggle("version-error", error);
  }

  async function run(action) {
    if (busy) return;
    busy = true;
    for (const button of [close, back, restore, saveButton, ...list.querySelectorAll("button")]) button.disabled = true;
    report("");
    try {
      await action();
    } catch (error) {
      report(error.message, true);
    } finally {
      busy = false;
      for (const button of [close, back, restore, saveButton, ...list.querySelectorAll("button")]) button.disabled = false;
    }
  }

  function showList() {
    selected = null;
    preview.hidden = true;
    listView.hidden = false;
  }

  function item(version) {
    const row = document.createElement("li");
    const button = document.createElement("button");
    const date = document.createElement("time");
    date.dateTime = version.created_at;
    date.textContent = formatter.format(new Date(version.created_at));
    button.type = "button";
    button.textContent = version.name;
    button.addEventListener("click", () => run(async () => {
      selected = await request(endpoint + "/" + version.id);
      previewTitle.textContent = selected.name;
      content.replaceChildren();
      const title = document.createElement("p");
      title.className = "version-proposal-title";
      title.textContent = selected.snapshot.title;
      const metadata = document.createElement("dl");
      for (const [label, value] of [
        ["Client", selected.snapshot.client_name],
        ["Budget", selected.snapshot.budget],
        ["Timeline", selected.snapshot.timeline],
      ]) {
        const term = document.createElement("dt");
        const detail = document.createElement("dd");
        term.textContent = label;
        detail.textContent = value || "TBD";
        metadata.append(term, detail);
      }
      content.append(title, metadata);
      for (const [key, label] of Object.entries(headings)) {
        const details = document.createElement("details");
        const heading = document.createElement("summary");
        const section = document.createElement("div");
        heading.textContent = label;
        section.className = "section-preview";
        renderSection(section, selected.snapshot.sections[key]);
        details.append(heading, section);
        content.append(details);
      }
      listView.hidden = true;
      preview.hidden = false;
      back.disabled = false;
      back.focus();
    }));
    row.append(button, date);
    return row;
  }

  open.disabled = false;
  open.addEventListener("click", () => {
    showList();
    name.value = "";
    list.replaceChildren();
    dialog.showModal();
    run(async () => {
      const versions = await request(endpoint);
      list.replaceChildren(...versions.map(item));
      if (!versions.length) report("No saved versions yet.");
    });
  });
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", (event) => { if (busy) event.preventDefault(); });
  back.addEventListener("click", () => {
    report("");
    showList();
    name.focus();
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const label = name.value.trim();
    if (!label) {
      report("Enter a version name.", true);
      return;
    }
    run(async () => {
      const version = await save.withSavedDraft((revision) => request(endpoint, {
        method: "POST", data: { revision, name: label },
      }));
      list.prepend(item(version));
      name.value = "";
      report("Version saved.");
    });
  });
  restore.addEventListener("click", () => {
    if (!selected) return;
    run(async () => {
      await save.withSavedDraft(async (revision) => {
        const draft = await request(endpoint + "/" + selected.id + "/restore", {
          method: "POST", data: { revision },
        });
        applyDraft(save.rebase(draft, {}));
      });
      dialog.close();
      document.querySelector("#edit-history-status").textContent = "Version restored.";
    });
  });
}
