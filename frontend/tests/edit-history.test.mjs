import assert from "node:assert/strict";
import test from "node:test";
import { EditHistory } from "../static/js/edit-history.js";

test("undo and redo restore changes across fields and sections in order", () => {
  const history = new EditHistory();
  const title = { kind: "field", key: "title", before: "Original", after: "Revised" };
  const plan = { kind: "section", key: "plan", before: "Week 8", after: "Week 9" };
  history.record(title);
  history.record(plan);
  assert.deepEqual(history.undo(), plan);
  assert.deepEqual(history.undo(), title);
  assert.equal(history.undo(), undefined);
  assert.deepEqual(history.redo(), title);
  assert.deepEqual(history.redo(), plan);
  assert.equal(history.redo(), undefined);
});

test("typing groups within one editing burst and new edits clear redo", () => {
  const history = new EditHistory();
  const change = { kind: "section", key: "scope" };
  history.record({ ...change, before: "", after: "A" }, { typing: true, now: 100 });
  history.record({ ...change, before: "A", after: "AB" }, { typing: true, now: 300 });
  history.record({ ...change, before: "AB", after: "ABC" }, { typing: true, now: 1100 });
  history.seal();
  history.record({ ...change, before: "ABC", after: "ABCD" }, { typing: true, now: 1150 });
  assert.deepEqual(history.undo(), { ...change, before: "ABC", after: "ABCD" });
  assert.deepEqual(history.undo(), { ...change, before: "AB", after: "ABC" });
  assert.deepEqual(history.undo(), { ...change, before: "", after: "AB" });
  history.record({ ...change, before: "", after: "X" });
  assert.equal(history.redo(), undefined);
});

test("typing and removing the same text leaves no history entry", () => {
  const history = new EditHistory();
  const change = { kind: "field", key: "client_name" };
  history.record({ ...change, before: null, after: "A" }, { typing: true, now: 100 });
  history.record({ ...change, before: "A", after: null }, { typing: true, now: 250 });
  assert.equal(history.undo(), undefined);
});
