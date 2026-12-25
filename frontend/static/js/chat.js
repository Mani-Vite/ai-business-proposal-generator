import { request, submitOnEnter } from "./api.js";
import { renderSection } from "./document-format.js";
import { contextualActions } from "./suggestions.js";

export function connectChat({ url, draftSave, getActive, getSections, applySuggestion, showPreview, closePreview, headings, history }) {
  const conversation = document.querySelector("#conversation");
  const form = document.querySelector("#chat-form");
  const input = document.querySelector("#chat-input");
  const send = document.querySelector("#chat-send");
  const quickActions = document.querySelector("#quick-actions");
  const context = document.querySelector("#refine-context");
  const excerpt = document.querySelector("#refine-excerpt");
  const contextLabel = document.querySelector("#refine-context-label");
  let selected = null;
  let busy = false;

  function selectPassage(passage) {
    selected = passage;
    context.hidden = !passage;
    contextLabel.textContent = passage ? `Selected text · ${headings[passage.key]}` : "Selected text";
    excerpt.textContent = passage?.excerpt || "";
    excerpt.scrollTop = 0;
    input.placeholder = passage ? "How should this text change?" : "Ask for changes…";
    renderActions();
  }
  document.querySelector("#clear-refine-selection").addEventListener("click", () => {
    selectPassage(null);
    input.focus({ preventScroll: true });
  });
  let lastRequest = [...history].reverse().find(({ role }) => role === "user")?.content || "";
  let followUps = [];
  let followUpSection = null;

  function updateSend() {
    send.disabled = busy || !input.value.trim();
  }

  function renderActions() {
    quickActions.hidden = Boolean(selected);
    if (selected) return;
    const section = getActive();
    const actions = followUps.length && (followUpSection === section || followUps.some((action) => action.section_key === section))
      ? followUps : contextualActions(section, getSections()[section], lastRequest);
    quickActions.replaceChildren();
    for (const action of actions) {
      const button = document.createElement("button");
      button.type = "button";
      button.disabled = busy;
      button.textContent = action.prompt;
      const arrow = document.createElement("span");
      arrow.setAttribute("aria-hidden", "true");
      arrow.textContent = "↗";
      button.append(arrow);
      button.addEventListener("click", () => ask(action.prompt, action.section_key, false));
      quickActions.append(button);
    }
  }

  function append(role, content, tone = "", passage = null) {
    document.querySelector("#chat-intro")?.remove();
    const entry = document.createElement("div");
    entry.className = ["message", role, tone].filter(Boolean).join(" ");
    const name = document.createElement("strong");
    name.textContent = role === "user" ? "You" : "AI Assistant";
    const body = document.createElement("p");
    body.textContent = content;
    entry.append(name, body);
    if (passage) {
      const quote = document.createElement("blockquote");
      quote.className = "chat-selection-quote";
      const label = document.createElement("strong");
      label.textContent = "Selected text";
      const text = document.createElement("p");
      text.textContent = passage.excerpt;
      quote.append(label, text);
      entry.append(quote);
    }
    conversation.append(entry);
    conversation.scrollTop = conversation.scrollHeight;
    return entry;
  }

  function suggestionCard(reply, original, contextMatches) {
    const card = append("assistant", reply.message);
    const comparison = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "Review " + headings[reply.section_key];
    comparison.append(summary);
    for (const [label, value] of [["Original", original], ["Suggestion", reply.proposed_text]]) {
      const title = document.createElement("strong");
      title.textContent = label;
      const body = document.createElement("div");
      body.className = "section-preview";
      renderSection(body, value);
      comparison.append(title, body);
    }

    const actions = document.createElement("div");
    actions.className = "suggestion-actions";
    const preview = document.createElement("button");
    preview.type = "button";
    preview.className = "button button-secondary";
    preview.textContent = "Preview in document";
    const apply = document.createElement("button");
    apply.type = "button";
    apply.className = "button button-primary";
    apply.textContent = "Apply";
    const discard = document.createElement("button");
    discard.type = "button";
    discard.className = "button button-secondary";
    discard.textContent = "Discard";
    const outcome = document.createElement("p");
    outcome.setAttribute("role", "status");

    function resolve(text) {
      preview.disabled = true;
      apply.disabled = true;
      discard.disabled = true;
      outcome.textContent = text;
    }

    preview.addEventListener("click", () => {
      if (!contextMatches()) {
        closePreview(preview);
        resolve("The draft changed. Request a new suggestion.");
        return;
      }
      showPreview(reply.section_key, original, reply.proposed_text, preview);
    });
    apply.addEventListener("click", () => {
      closePreview(preview);
      if (!contextMatches()) {
        resolve("The draft changed. Request a new suggestion.");
        return;
      }
      applySuggestion(reply.section_key, reply.proposed_text);
      resolve("Applied");
    });
    discard.addEventListener("click", () => {
      closePreview(preview);
      resolve("Discarded");
    });
    actions.append(preview, apply, discard);
    card.append(comparison, actions, outcome);
    if (!contextMatches()) resolve("The draft changed. Request a new suggestion.");
    conversation.scrollTop = conversation.scrollHeight;
  }

  async function ask(message, section, typed, passage = null) {
    if (busy || !message) return;
    busy = true;
    updateSend();
    quickActions.querySelectorAll("button").forEach((button) => { button.disabled = true; });
    let snapshot;
    if (typed) input.value = "";
    const userEntry = append("user", message, "", passage);
    const loading = append("assistant", "Reviewing your request…");
    try {
      const reply = await draftSave.withSavedDraft((revision) => {
        snapshot = getSections();
        if (passage && snapshot[section] !== passage.original) {
          throw new Error("The selected text changed. Select it again and retry.");
        }
        return request(url + "/chat", {
          method: "POST",
          data: { message, active_section: section, revision, current_sections: snapshot,
            ...(passage && { selection: passage.parts.length === 1 ? passage.parts[0] : { parts: passage.parts } }) },
        });
      });
      loading.remove();
      if (selected === passage && passage) selectPassage(null);
      if (reply.kind !== "refusal") {
        lastRequest = message;
        followUps = reply.follow_ups || [];
        followUpSection = section;
      }
      if (reply.kind === "suggestion") {
        const key = reply.section_key;
        suggestionCard(reply, snapshot[key], () =>
          draftSave.revision === reply.base_revision && getSections()[key] === snapshot[key]);
      } else {
        append("assistant", reply.message, reply.kind === "refusal" ? "warning" : "");
      }
    } catch (error) {
      loading.remove();
      if (typed && !input.value) input.value = message;
      const failure = append("assistant", error.message, "warning");
      const retry = document.createElement("button");
      retry.className = "button button-secondary button-small";
      retry.type = "button";
      retry.textContent = "Retry";
      retry.addEventListener("click", () => {
        if (busy) return;
        failure.remove();
        userEntry.remove();
        const usesComposer = typed && input.value.trim() === message;
        ask(message, section, usesComposer, passage);
      });
      failure.append(retry);
      conversation.scrollTop = conversation.scrollHeight;
    } finally {
      busy = false;
      updateSend();
      renderActions();
    }
  }

  for (const entry of history) append(entry.role, entry.content);
  input.disabled = false;
  updateSend();
  input.addEventListener("input", updateSend);
  input.addEventListener("keydown", submitOnEnter);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    ask(input.value.trim(), selected?.key ?? getActive(), true, selected);
  });
  document.addEventListener("proposal:section-changed", renderActions);
  renderActions();
  return (passage) => {
    selectPassage(passage);
    input.focus({ preventScroll: true });
  };
}
