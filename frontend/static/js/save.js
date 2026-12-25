export class DraftSave {
  constructor(draft, persist, report) {
    this.base = draft;
    this.revision = draft.revision;
    this.persist = persist;
    this.report = report;
    this.fields = new Map();
    this.sections = new Map();
    this.inFlight = null;
    this.chatInFlight = null;
    this.conflict = null;
    this.timer = null;
  }

  get pending() {
    return this.fields.size > 0 || this.sections.size > 0;
  }

  editField(field, value) {
    this.fields.set(field, value);
    this.schedule();
  }

  editSection(section, value) {
    this.sections.set(section, value);
    this.schedule();
  }

  schedule() {
    if (this.conflict) return;
    this.report(this.chatInFlight ? "Save queued" : "Unsaved");
    clearTimeout(this.timer);
    if (!this.chatInFlight) this.timer = setTimeout(() => this.flush().catch(() => {}), 700);
  }

  async flush() {
    clearTimeout(this.timer);
    if (this.conflict) throw this.conflict;
    while (this.pending || this.inFlight) {
      if (this.chatInFlight) {
        await this.chatInFlight.catch(() => {});
        continue;
      }
      if (!this.inFlight) {
        this.inFlight = this.saveBatch().finally(() => { this.inFlight = null; });
      }
      await this.inFlight;
    }
  }

  async withSavedDraft(operation) {
    for (;;) {
      await this.flush();
      if (!this.chatInFlight) break;
      await this.chatInFlight.catch(() => {});
    }
    const outgoing = Promise.resolve().then(() => operation(this.revision));
    this.chatInFlight = outgoing;
    try {
      return await outgoing;
    } finally {
      this.chatInFlight = null;
      if (this.pending) this.schedule();
    }
  }

  async saveBatch() {
    const fields = new Map(this.fields);
    const sections = new Map(this.sections);
    this.report("Saving…");
    try {
      if (fields.has("title") && !fields.get("title").trim()) {
        throw new Error("Enter a proposal title to save this draft.");
      }
      const saved = await this.persist({
        ...Object.fromEntries(fields),
        sections: Object.fromEntries(sections),
        revision: this.revision,
      });
      this.revision = saved.revision;
      this.base = { ...this.base, ...Object.fromEntries(fields),
        sections: { ...this.base.sections, ...Object.fromEntries(sections) } };
      for (const [pending, snapshot] of [[this.fields, fields], [this.sections, sections]]) {
        for (const [key, value] of snapshot) {
          if (pending.get(key) === value) pending.delete(key);
        }
      }
      this.report(this.pending ? "Unsaved" : "Saved");
    } catch (error) {
      if (error.status === 409) {
        this.conflict = error;
        this.report("Conflict", "This draft changed elsewhere. Review the saved version to recover your edits.");
      } else {
        this.report("Save failed", error.message);
      }
      throw error;
    }
  }

  conflictsWith(remote) {
    const conflicts = [];
    for (const [group, pending, base, latest] of [
      ["fields", this.fields, this.base, remote],
      ["sections", this.sections, this.base.sections, remote.sections],
    ]) {
      for (const [key, local] of pending) {
        if (local !== base[key] && latest[key] !== base[key] && latest[key] !== local) {
          conflicts.push({ id: group + "." + key, key, local, saved: latest[key] });
        }
      }
    }
    return conflicts;
  }

  rebase(remote, choices) {
    const conflicts = this.conflictsWith(remote);
    if (conflicts.some(({ id }) => !["local", "saved"].includes(choices[id]))) {
      throw new Error("Choose which version to keep for every conflict.");
    }

    for (const [group, pending, base, latest] of [
      ["fields", this.fields, this.base, remote],
      ["sections", this.sections, this.base.sections, remote.sections],
    ]) {
      for (const [key, value] of pending) {
        if (base[key] === value || latest[key] === value || choices[group + "." + key] === "saved") pending.delete(key);
      }
    }
    this.base = remote;
    this.revision = remote.revision;
    this.conflict = null;
    const merged = {
      ...remote, ...Object.fromEntries(this.fields),
      sections: { ...remote.sections, ...Object.fromEntries(this.sections) },
    };
    this.report(this.pending ? "Unsaved" : "Saved");
    return merged;
  }
}
