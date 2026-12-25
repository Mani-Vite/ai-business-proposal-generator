// Keep the phase heading contract in sync with backend/app/exports/document.py.
export function readPhases(body) {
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
  const valid = phases.length >= 3 && phases.every(({ number, label, start, end }, index) =>
    number === index + 1 && label && [...label].length <= 32 && !label.includes("[") &&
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

  const timed = phases.some(({ start }) => start !== null);
  const lastWeek = Math.max(...phases.map(({ end }) => end || 1));
  document.querySelector("#phase-caption").textContent = timed ? "Implementation timeline" : "Implementation sequence";
  list.classList.toggle("timed", timed);
  mini.classList.toggle("timed", timed);
  for (const phase of phases) {
    const step = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "phase-edit";
    button.dataset.editPhase = phase.number;
    const date = timing(phase) || (timed ? "Unscheduled" : "Phase " + phase.number);
    button.setAttribute("aria-label", `Edit ${phase.label}, ${date}`);
    const marker = document.createElement("span");
    marker.className = "phase-date";
    marker.textContent = date;
    const label = document.createElement("strong");
    label.textContent = phase.label;
    button.append(marker, label);
    const mark = document.createElement("span");
    mark.title = [phase.label, timing(phase)].filter(Boolean).join(" · ");
    if (timed) {
      const track = document.createElement("span");
      track.className = "timeline-track";
      track.setAttribute("aria-hidden", "true");
      if (phase.start !== null) {
        const bar = document.createElement("i");
        const offset = (phase.start - 1) / lastWeek * 100 + "%";
        const width = (phase.end - phase.start + 1) / lastWeek * 100 + "%";
        for (const element of [bar, mark]) {
          element.style.marginLeft = offset;
          element.style.width = width;
        }
        track.append(bar);
      } else {
        mark.hidden = true;
      }
      button.append(track);
    }
    step.append(button);
    list.append(step);
    mini.append(mark);
  }
}

export function revisePhase(body, number, values) {
  const phases = readPhases(body);
  const phase = phases.find((item) => item.number === number);
  const adding = !phase && phases.length > 0 && number === phases.length + 1;
  if (!phase && !adding) throw new Error("This phase is no longer in the timeline.");
  const label = values.label.trim();
  if (!label || [...label].length > 32 || label.includes("[")) {
    throw new Error("Enter a phase name of 1–32 characters without an opening bracket.");
  }
  if (phases.some((item) => item !== phase && item.label.toLowerCase() === label.toLowerCase())) {
    throw new Error("Use a different name from the other phases.");
  }
  for (const value of [values.start, values.end]) {
    if (value && (!/^\d+$/.test(value) || Number(value) < 1 || Number(value) > 104)) {
      throw new Error("Enter a whole week number from 1 to 104.");
    }
  }
  const start = values.start ? Number(values.start) : null;
  const end = values.end ? Number(values.end) : start;
  if (start === null && end !== null) throw new Error("Enter a start week or clear the end week.");
  if (end < start) throw new Error("End week must be the same as or later than start week.");

  if (phase && label === phase.label && start === phase.start && end === phase.end) return body;
  const range = start === null ? "" : start === end ? ` [Week ${start}]` : ` [Weeks ${start}-${end}]`;
  const lines = body.split(/(\r\n|\r|\n)/);
  const heading = `Phase ${number}: ${label}${range}`;
  if (adding) {
    const newline = lines[1] || "\n";
    const afterLastPhase = phases.at(-1).index * 2;
    const nextHeading = lines.findIndex((line, index) => index > afterLastPhase && /^##\s/.test(line.trim()));
    if (nextHeading < 0) return checkedPlan(body.trimEnd() + newline.repeat(2) + heading);
    const leading = lines[nextHeading - 2]?.trim() ? ["", newline] : [];
    lines.splice(nextHeading, 0, ...leading, heading, newline, "", newline);
  } else {
    lines[phase.index * 2] = heading;
  }
  return checkedPlan(lines.join(""));
}

function checkedPlan(value) {
  if (value.length > 8000) throw new Error("The plan can contain up to 8,000 characters.");
  return value;
}

export function connectTimelineEditor(getBody, saveBody) {
  const dialog = document.querySelector("#timeline-editor");
  const form = document.querySelector("#timeline-form");
  const title = document.querySelector("#timeline-editor-title");
  const error = document.querySelector("#timeline-error");
  const list = document.querySelector("#phase-steps");
  const status = document.querySelector("#timeline-status");
  const { label, start, end } = form.elements;
  let selected;
  let original;
  let adding;

  function open(number) {
    original = getBody();
    const phases = readPhases(original);
    if (!phases.length) return;
    adding = number === undefined;
    selected = adding ? phases.length + 1 : number;
    const phase = phases.find((item) => item.number === selected);
    if (!adding && !phase) return;
    const lastWeek = Math.max(0, ...phases.map((item) => item.end || 0));
    title.textContent = adding ? "Add phase" : `Edit phase ${selected}`;
    label.value = phase?.label ?? "";
    start.value = phase?.start ?? (adding && lastWeek > 0 && lastWeek < 104 ? lastWeek + 1 : "");
    end.value = phase && phase.end !== phase.start ? phase.end : "";
    error.hidden = true;
    dialog.showModal();
  }

  list.addEventListener("click", (event) => {
    const button = event.target.closest("[data-edit-phase]");
    if (button) open(Number(button.dataset.editPhase));
  });
  document.querySelector("#add-phase").addEventListener("click", () => open());
  document.querySelector("#cancel-timeline").addEventListener("click", () => dialog.close());
  form.addEventListener("input", () => { error.hidden = true; });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    try {
      if (getBody() !== original) throw new Error("The plan changed. Close this editor and open the phase again.");
      if (start.validity.badInput || end.validity.badInput) throw new Error("Enter a whole week number from 1 to 104.");
      const revised = revisePhase(original, selected, { label: label.value, start: start.value, end: end.value });
      dialog.close();
      if (revised !== original) {
        saveBody(revised);
        status.textContent = `Phase ${selected} ${adding ? "added" : "updated"}.`;
      }
      list.querySelector(`[data-edit-phase="${selected}"]`)?.focus({ preventScroll: !adding });
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
    }
  });
}
