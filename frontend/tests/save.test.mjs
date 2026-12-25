import test from "node:test";
import assert from "node:assert/strict";
import { DraftSave } from "../static/js/save.js";

const draft = {
  revision: 1, title: "Bakery redesign", sections: { scope: "Original scope", plan: "Original plan" },
};
const stale = () => Object.assign(new Error("Stale revision"), { status: 409 });

test("chat uses the saved revision and queues edits made during the request", async () => {
  const writes = [];
  let finishChat;
  const chatReply = new Promise((resolve) => { finishChat = resolve; });
  let chatStarted;
  const started = new Promise((resolve) => { chatStarted = resolve; });
  const save = new DraftSave(draft, async (data) => {
    writes.push(data);
    return { revision: data.revision + 1 };
  }, () => {});

  save.editSection("scope", "Scope at send time");
  const chat = save.withSavedDraft((revision) => {
    chatStarted(revision);
    return chatReply;
  });
  assert.equal(await started, 2);
  assert.equal(writes[0].sections.scope, "Scope at send time");
  save.editSection("plan", "Changed during chat");
  const flush = save.flush();
  assert.equal(writes.length, 1);
  finishChat("Reply");
  assert.equal(await chat, "Reply");
  await flush;
  assert.deepEqual(writes[1], { revision: 2, sections: { plan: "Changed during chat" } });
});

test("a conflict pauses automatic retry and requires a choice for overlapping edits", async () => {
  const writes = [];
  const save = new DraftSave(draft, async (data) => {
    writes.push(data);
    if (data.revision === 1) throw stale();
    return { revision: data.revision + 1 };
  }, () => {});
  save.editField("title", "My title");
  save.editSection("scope", "My scope");
  save.editSection("plan", "My plan");
  await assert.rejects(save.flush(), { status: 409 });
  await assert.rejects(save.flush(), { status: 409 });
  assert.equal(writes.length, 1);

  const remote = { revision: 2, title: "Saved title", sections: { scope: "Saved scope", plan: "Original plan" } };
  assert.deepEqual(save.conflictsWith(remote).map(({ id }) => id), ["fields.title", "sections.scope"]);
  assert.throws(() => save.rebase(remote, {}), /Choose which version/);
  assert.equal(save.sections.get("scope"), "My scope");

  const merged = save.rebase(remote, { "fields.title": "saved", "sections.scope": "local" });
  assert.equal(merged.title, "Saved title");
  assert.deepEqual(merged.sections, { scope: "My scope", plan: "My plan" });
  await save.flush();
  assert.deepEqual(writes[1], { revision: 2, sections: { scope: "My scope", plan: "My plan" } });
});

test("independent edits are rebased without asking to overwrite saved changes", async () => {
  const writes = [];
  const save = new DraftSave(draft, async (data) => {
    writes.push(data);
    if (data.revision === 1) throw stale();
    return { revision: 3 };
  }, () => {});
  save.editSection("plan", "My plan");
  await assert.rejects(save.flush(), { status: 409 });

  const remote = { ...draft, revision: 2, sections: { ...draft.sections, scope: "Other scope edit" } };
  assert.deepEqual(save.conflictsWith(remote), []);
  assert.deepEqual(save.rebase(remote, {}).sections, { scope: "Other scope edit", plan: "My plan" });
  await save.flush();
  assert.deepEqual(writes[1], { revision: 2, sections: { plan: "My plan" } });
});

test("restoring a named version waits for chat and releases the restored revision for the next request", async () => {
  let finishChat;
  const hold = new Promise((resolve) => { finishChat = resolve; });
  const save = new DraftSave(draft, async () => assert.fail("No autosave expected"), () => {});
  const chat = save.withSavedDraft(() => hold);
  let restored = false;
  const restore = save.withSavedDraft((revision) => {
    assert.equal(revision, 1);
    restored = true;
    return save.rebase({ ...draft, revision: 2, title: "Restored" }, {});
  });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(restored, false);
  finishChat();
  await chat;
  assert.equal((await restore).title, "Restored");
  assert.equal(await save.withSavedDraft((revision) => revision), 2);
});
