import assert from "node:assert/strict";
import test from "node:test";
import { reviewDraft } from "../static/js/export-review.js";

const draft = {
  client_name: "Flour & Crumb",
  budget: "$15,000",
  timeline: "Eight weeks",
  sections: {
    scope: "Website redesign",
    solutions: "Mobile ordering",
    plan: "Phase 1: Discovery [Week 1]\nPhase 2: Launch [Week 8]",
    milestones: "| Timing | Milestone |\n| --- | --- |\n| Week 8 | Launch |",
    risks: "Client review delays",
  },
};

test("review links missing details and schedule inconsistencies to the right targets", () => {
  const issues = reviewDraft({
    ...draft,
    client_name: "TBD",
    sections: {
      ...draft.sections,
      plan: "Phase 1: Discovery [Week 1]\nPhase 2: Build [Weeks 2–9]",
      milestones: draft.sections.milestones + "\n| Week 10 | Acceptance |",
      risks: "",
    },
  });
  assert.deepEqual(issues.map(({ target }) => target), ["client_name", "risks", "plan", "milestones"]);
  assert.match(issues[3].message, /week 10, after the listed launch in week 8/);
});

test("review checks installment amounts and excludes the totals row", () => {
  const table = "| Installment | Amount |\n| --- | --- |\n| Kickoff | $5,000 |\n| Launch | $10,000 |\n| Total | $15,000 |";
  const build = (scope) => ({ ...draft, sections: { ...draft.sections, scope } });
  assert.deepEqual(reviewDraft(build(table)), []);
  const issues = reviewDraft(build(table.replace("$10,000", "$9,000")));
  assert.equal(issues.length, 1);
  assert.equal(issues[0].target, "scope");
  assert.match(issues[0].message, /\$14,000\.00/);
  assert.deepEqual(reviewDraft(build(table.replace("$10,000", "€9,000"))), []);
});
