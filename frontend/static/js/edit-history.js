const HISTORY_LIMIT = 100;
const TYPING_WINDOW_MS = 700;

export class EditHistory {
  constructor() {
    this.clear();
  }

  clear() {
    this.past = [];
    this.future = [];
    this.seal();
  }

  seal() {
    this.typing = null;
  }

  record(change, { typing = false, now = Date.now() } = {}) {
    if (change.before === change.after) return;
    this.future.length = 0;
    const previous = this.past.at(-1);
    if (typing && this.typing && now - this.typing.time <= TYPING_WINDOW_MS &&
        previous === this.typing.change && previous.kind === change.kind &&
        previous.key === change.key && previous.after === change.before) {
      previous.after = change.after;
      if (previous.before === previous.after) {
        this.past.pop();
        this.seal();
      } else {
        this.typing.time = now;
      }
      return;
    }

    const entry = { ...change };
    this.past.push(entry);
    if (this.past.length > HISTORY_LIMIT) this.past.shift();
    this.typing = typing ? { change: entry, time: now } : null;
  }

  undo() {
    this.seal();
    const change = this.past.pop();
    if (change) this.future.push(change);
    return change;
  }

  redo() {
    this.seal();
    const change = this.future.pop();
    if (change) this.past.push(change);
    return change;
  }
}
