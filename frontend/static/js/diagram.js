// Keep the phase heading contract in sync with backend/app/exports/document.py.
function readPhases(body) {
  const lines = body.split(/\r\n?|\n/);
  const phases = lines.flatMap((line, index) => {
    const match = /^Phase +([0-9]+): +(.+?)(?: +\[Weeks? ([1-9][0-9]{0,2})(?:-([1-9][0-9]{0,2}))?\])?$/i.exec(line.trim());
    if (!match) return [];
    const [, number, label, first, last] = match;
    return [{
      number: Number(number), label: label.trim(), index,
      start: first ? Number(first) : null, end: first ? Number(last || first) : null,
    }];
  });
  const valid = phases.length >= 3 && phases.length <= 5 && phases.every(({ number, label, start, end }, index) =>
    number === index + 1 && [...label].length <= 32 && !label.includes("[") &&
    (start === null || (end >= start && end <= 104)));
  return valid && new Set(phases.map(({ label }) => label.toLowerCase())).size === phases.length ? phases : [];
}

function timing({ start, end }) {
  return start === null ? "" : start === end ? "Week " + start : "Weeks " + start + "–" + end;
}

export function renderPhaseDiagram(body) {
  const figure = document.querySelector("#phase-diagram");
  const list = document.querySelector("#phase-steps");
  const mini = document.querySelector("#timeline-thumbnail");
  const phases = readPhases(body);
  list.replaceChildren();
  mini.replaceChildren();
  figure.hidden = mini.hidden = phases.length === 0;
  if (!phases.length) return;

  const timed = phases.every(({ start }) => start !== null);
  const lastWeek = Math.max(...phases.map(({ end }) => end || 1));
  document.querySelector("#phase-caption").textContent = timed ? "Implementation timeline" : "Implementation sequence";
  list.classList.toggle("timed", timed);
  mini.classList.toggle("timed", timed);
  for (const phase of phases) {
    const step = document.createElement("li");
    const marker = document.createElement("span");
    marker.textContent = timing(phase) || "Phase " + phase.number;
    step.append(marker, document.createTextNode(phase.label));
    const mark = document.createElement("span");
    mark.title = [phase.label, timing(phase)].filter(Boolean).join(" · ");
    if (timed) {
      const track = document.createElement("span");
      track.className = "timeline-track";
      const bar = document.createElement("i");
      const offset = (phase.start - 1) / lastWeek * 100 + "%";
      const width = (phase.end - phase.start + 1) / lastWeek * 100 + "%";
      for (const element of [bar, mark]) {
        element.style.marginLeft = offset;
        element.style.width = width;
      }
      track.append(bar);
      step.append(track);
    }
    list.append(step);
    mini.append(mark);
  }
}

export function connectTimelineEditor(getBody, saveBody) {
  const dialog = document.querySelector("#timeline-editor");
  const fields = document.querySelector("#timeline-fields");
  const error = document.querySelector("#timeline-error");
  let original = "";
  let phases = [];

  document.querySelector("#edit-timeline").addEventListener("click", () => {
    original = getBody();
    phases = readPhases(original);
    if (!phases.length) return;
    fields.replaceChildren();
    error.hidden = true;
    const fragment = document.createDocumentFragment();
    for (const phase of phases) {
      const row = document.createElement("fieldset");
      const legend = document.createElement("legend");
      legend.textContent = "Phase " + phase.number;
      row.append(legend);
      for (const [key, title, value] of [
        ["label", "Phase name", phase.label], ["start", "Start week", phase.start], ["end", "End week", phase.end],
      ]) {
        const label = document.createElement("label");
        label.textContent = title;
        const input = document.createElement("input");
        input.name = key;
        input.value = value ?? "";
        if (key === "label") {
          input.required = true;
          input.maxLength = 32;
        } else {
          input.type = "number";
          input.min = 1;
          input.max = 104;
        }
        label.append(input);
        row.append(label);
      }
      fragment.append(row);
    }
    fields.append(fragment);
    dialog.showModal();
  });
  document.querySelector("#cancel-timeline").addEventListener("click", () => dialog.close());
  document.querySelector("#timeline-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const lines = original.split(/\r\n?|\n/);
    if (getBody() !== original) {
      error.textContent = "The plan changed. Reopen the timeline editor to edit the current version.";
      error.hidden = false;
      return;
    }
    for (const [index, row] of [...fields.querySelectorAll("fieldset")].entries()) {
      const label = row.querySelector('[name="label"]').value.trim();
      const start = row.querySelector('[name="start"]').value;
      const end = row.querySelector('[name="end"]').value;
      if (!label || label.includes("[") || (!start && end) || (end && Number(end) < Number(start))) {
        error.textContent = "Use a phase name and an end week at or after the start week.";
        error.hidden = false;
        return;
      }
      lines[phases[index].index] = "Phase " + (index + 1) + ": " + label +
        (start ? " [Week" + (end && end !== start ? "s " + start + "-" + end : " " + start) + "]" : "");
    }
    const revised = lines.join("\n");
    if (!readPhases(revised).length || revised.length > 8000) {
      error.textContent = "Use distinct phase names and keep the plan within 8,000 characters.";
      error.hidden = false;
      return;
    }
    saveBody(revised);
    dialog.close();
  });
}
