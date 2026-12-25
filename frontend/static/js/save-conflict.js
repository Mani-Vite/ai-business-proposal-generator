export function connectSaveConflict({ save, loadLatest, applyDraft, labels, button }) {
  const dialog = document.querySelector("#save-conflict");
  const form = document.querySelector("#save-conflict-form");
  const description = document.querySelector("#save-conflict-description");
  const items = document.querySelector("#save-conflict-items");
  const error = document.querySelector("#save-conflict-error");
  const confirm = form.querySelector('[type="submit"]');
  let latest;

  function present() {
    items.replaceChildren();
    for (const { id, key, saved, local } of save.conflictsWith(latest)) {
      const fieldset = document.createElement("fieldset");
      const legend = document.createElement("legend");
      legend.textContent = labels[key] || key.replaceAll("_", " ");
      fieldset.append(legend);
      for (const [choice, title, value] of [
        ["local", "Keep my edit", local], ["saved", "Keep saved version", saved],
      ]) {
        const label = document.createElement("label");
        const radio = document.createElement("input");
        const text = document.createElement("pre");
        radio.type = "radio";
        radio.name = id;
        radio.value = choice;
        radio.required = true;
        text.textContent = value || "(empty)";
        label.append(radio, title, text);
        fieldset.append(label);
      }
      items.append(fieldset);
    }
    description.textContent = items.children.length
      ? "Choose which version to keep for each conflicting change. Other edits will be merged."
      : "Your edits and the saved changes affect different fields and can be merged.";
    confirm.disabled = false;
  }

  button.addEventListener("click", async () => {
    if (!save.conflict) {
      save.flush().catch(() => {});
      return;
    }
    latest = null;
    items.replaceChildren();
    confirm.disabled = true;
    error.hidden = true;
    description.textContent = "Loading the latest saved version…";
    dialog.showModal();
    try {
      latest = await loadLatest();
      if (dialog.open) present();
    } catch (failure) {
      description.textContent = "Your edits are still in this tab.";
      error.textContent = failure.message;
      error.hidden = false;
    }
  });

  document.querySelector("#cancel-save-conflict").addEventListener("click", () => dialog.close());
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!latest) return;
    try {
      const merged = save.rebase(latest, Object.fromEntries(new FormData(form)));
      dialog.close();
      applyDraft(merged);
      save.flush().catch(() => {});
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
    }
  });
}
