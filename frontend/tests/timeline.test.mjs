import assert from "node:assert/strict";
import test from "node:test";
import { readPhases, revisePhase } from "../static/js/diagram.js";

const plan = [
  "Phase 1: Discovery [Week 1]",
  "Interview the client.",
  "",
  "Phase 2: Build [Weeks 2-3]",
  "Complete the prototype.",
  "",
  "Phase 3: Launch [Week 4]",
  "Confirm handover.",
].join("\r\n");

test("a one-week phase moves with a single input and preserves the rest of the plan", () => {
  const result = revisePhase(plan, 1, { label: "Discovery", start: "2", end: "" });
  assert.equal(result, plan.replace("[Week 1]", "[Week 2]"));
  assert.deepEqual(readPhases(result).map(({ start, end }) => [start, end]), [[2, 2], [2, 3], [4, 4]]);
});

test("a phase can be scheduled or cleared independently", () => {
  const revised = revisePhase(plan, 2, { label: "Build", start: "", end: "" });
  assert.equal(readPhases(revised)[1].start, null);
  const rescheduled = revisePhase(revised, 2, { label: "Build", start: "4", end: "6" });
  assert.match(rescheduled, /Phase 2: Build \[Weeks 4-6\]/);
});

test("invalid weeks and duplicate names get specific errors", () => {
  assert.throws(() => revisePhase(plan, 2, { label: "Build", start: "5", end: "4" }), /End week must/);
  assert.throws(() => revisePhase(plan, 2, { label: "Build", start: "", end: "4" }), /Enter a start week/);
  assert.throws(() => revisePhase(plan, 2, { label: "Build", start: "2.5", end: "" }), /whole week number/);
  assert.throws(() => revisePhase(plan, 2, { label: "discovery", start: "2", end: "" }), /different name/);
});

test("adding week nine to a five-phase plan preserves the existing dates and notes", () => {
  const original = [
    "Phase 1: Discovery [Week 1]", "",
    "Phase 2: Design [Weeks 2-3]", "",
    "Phase 3: Build [Weeks 4-6]", "",
    "Phase 4: Testing [Week 7]", "",
    "Phase 5: Launch [Week 8]", "Publish the site.", "",
    "## Dependencies and handover", "Client sign-off is required.",
  ].join("\r\n");
  const result = revisePhase(original, 6, { label: "Support", start: "9", end: "" });
  assert.equal(result, original.replace("## Dependencies", "Phase 6: Support [Week 9]\r\n\r\n## Dependencies"));
  assert.equal(readPhases(result).length, 6);
  assert.equal(readPhases(result).at(-1).end, 9);
  assert.match(revisePhase(plan, 4, { label: "Support", start: "5", end: "" }), /\r\n\r\nPhase 4: Support \[Week 5\]$/);
});
