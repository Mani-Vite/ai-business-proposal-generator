import { request, submitOnEnter } from "./api.js";

const form = document.querySelector("#generate-form");
const prompt = document.querySelector("#prompt");
const generate = document.querySelector("#generate");
const status = document.querySelector("#generation-status");
const examples = document.querySelectorAll("[data-example]");
const viewDrafts = document.querySelector("#view-drafts");
const allDraftsDialog = document.querySelector("#all-drafts");
let busy = false;

const generateLabel = document.querySelector("#generate-label");

function showStatus(message, error = false) {
  status.textContent = message;
  status.classList.toggle("error", error);
  status.hidden = !message;
}

function resizePrompt() {
  prompt.style.height = "auto";
  prompt.style.height = prompt.scrollHeight + "px";
}

for (const example of examples) {
  example.addEventListener("click", () => {
    prompt.value = example.dataset.example;
    examples.forEach((button) => button.setAttribute("aria-pressed", button === example));
    prompt.removeAttribute("aria-invalid");
    showStatus("");
    resizePrompt();
    prompt.focus();
  });
}
window.addEventListener("resize", resizePrompt);
prompt.addEventListener("keydown", submitOnEnter);
prompt.addEventListener("input", () => {
  examples.forEach((button) => button.setAttribute("aria-pressed", "false"));
  if (prompt.hasAttribute("aria-invalid")) {
    prompt.removeAttribute("aria-invalid");
    showStatus("");
  }
  resizePrompt();
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  const brief = prompt.value.trim();
  if (!brief) {
    prompt.setAttribute("aria-invalid", "true");
    showStatus("Enter a project brief to generate a proposal.", true);
    prompt.focus();
    return;
  }

  busy = true;
  generate.disabled = true;
  generateLabel.textContent = "Generating…";
  form.setAttribute("aria-busy", "true");
  prompt.readOnly = true;
  examples.forEach((button) => { button.disabled = true; });
  showStatus("Generating your proposal…");
  let navigating = false;
  try {
    const draft = await request("/api/proposals", { method: "POST", data: { prompt: brief } });
    if (draft.kind === "refusal") {
      showStatus(draft.message, true);
    } else {
      navigating = true;
      window.location.assign("/workspace/" + draft.id);
    }
  } catch (error) {
    showStatus(error.message, true);
  } finally {
    if (!navigating) {
      busy = false;
      generate.disabled = false;
      generateLabel.textContent = "Generate proposal";
      form.removeAttribute("aria-busy");
      prompt.readOnly = false;
      examples.forEach((button) => { button.disabled = false; });
    }
  }
});

const formatter = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function renderDrafts(list, drafts) {
  list.replaceChildren();
  for (const draft of drafts) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    const title = document.createElement("strong");
    const metadata = document.createElement("span");
    const time = document.createElement("time");
    const arrow = document.createElement("span");
    link.href = "/workspace/" + draft.id;
    title.textContent = draft.title;
    metadata.className = "draft-meta";
    time.dateTime = draft.updated_at;
    time.textContent = formatter.format(new Date(draft.updated_at));
    const details = [draft.client_name, draft.budget, draft.timeline].filter(Boolean);
    if (details.length) metadata.append(details.join(" · "), " · ");
    metadata.append(time);
    arrow.textContent = "↗";
    arrow.setAttribute("aria-hidden", "true");
    link.append(title, metadata, arrow);
    item.append(link);
    list.append(item);
  }
}

async function loadRecent() {
  const section = document.querySelector("#recent");
  const list = document.querySelector("#draft-list");
  const errorMessage = document.querySelector("#recent-status");
  const retry = document.querySelector("#recent-retry");
  retry.hidden = true;
  errorMessage.hidden = true;

  try {
    const drafts = await request("/api/proposals?limit=3");
    section.hidden = drafts.length === 0;
    renderDrafts(list, drafts);
    viewDrafts.hidden = !drafts.length;
  } catch (error) {
    section.hidden = false;
    viewDrafts.hidden = true;
    errorMessage.textContent = error.message;
    errorMessage.hidden = false;
    retry.hidden = false;
  }
}

document.querySelector("#recent-retry").addEventListener("click", loadRecent);
loadRecent();

async function loadAllDrafts() {
  const list = document.querySelector("#all-drafts-list");
  const feedback = document.querySelector("#all-drafts-status");
  const retry = document.querySelector("#all-drafts-retry");
  list.replaceChildren();
  retry.hidden = true;
  feedback.hidden = false;
  feedback.classList.remove("error");
  feedback.textContent = "Loading drafts…";
  try {
    const drafts = await request("/api/proposals?all_drafts=true");
    renderDrafts(list, drafts);
    feedback.textContent = drafts.length ? "" : "No saved drafts yet.";
    feedback.hidden = drafts.length > 0;
  } catch (error) {
    feedback.textContent = error.message;
    feedback.classList.add("error");
    retry.hidden = false;
  }
}

viewDrafts.addEventListener("click", () => {
  allDraftsDialog.showModal();
  loadAllDrafts();
});
document.querySelector("#all-drafts-retry").addEventListener("click", loadAllDrafts);
