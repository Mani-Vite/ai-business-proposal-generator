const SECTION_ACTIONS = {
  scope: ["Separate included deliverables from exclusions", "Add measurable scope acceptance criteria", "Clarify what the client must supply"],
  solutions: ["Compare the recommended approach with an alternative", "Connect each solution to a project goal", "Explain the tradeoffs for the client"],
  plan: ["Turn the implementation plan into a phased timeline", "Identify dependencies and review gates", "Detail responsibilities for each phase"],
  milestones: ["Add measurable criteria for each milestone", "Identify who approves each milestone", "Connect milestones to implementation phases"],
  risks: ["Identify early warning signs for each risk", "Assign a mitigation owner to each risk", "Clarify which risks need a contingency plan"],
};

export function contextualActions(section, content, lastRequest) {
  const choices = [...SECTION_ACTIONS[section]];
  if (!content.trim()) choices.unshift("Draft this section from the project brief");
  if (section === "plan" && /^Phase +[1-9]/im.test(content)) {
    const timed = /\[Weeks? [0-9]+(?:-[0-9]+)?\]/i.test(content);
    choices.splice(0, 1, timed
      ? "Check phase overlaps against the stated project deadline"
      : "Add proposed week ranges to the existing phases");
    choices.splice(1, 0, "Explain how phase dependencies affect delivery");
  } else if (/timeline|phase|diagram|schedule/i.test(lastRequest) && section !== "plan") {
    choices.unshift("Check this section against the implementation timeline");
  } else if (/budget|cost|investment/i.test(lastRequest)) {
    choices.unshift("Clarify how this section fits the stated budget");
  }
  return choices.slice(0, 3).map((prompt) => ({ section_key: section, prompt }));
}
