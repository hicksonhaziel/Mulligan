// Only retry reads. An interrupted request to a guest must never be
// repeated on the visitor's behalf.
export async function read(path, signal) {
  for (const attempt of [1, 2]) {
    const controller = new AbortController();
    const cancel = () => controller.abort();
    const timeout = setTimeout(cancel, 9000);
    signal?.addEventListener("abort", cancel);
    try {
      signal?.throwIfAborted();
      const response = await fetch(path, { signal: controller.signal });
      if (response.ok) return await response.json();
      if (response.status < 500) break;
    } catch (error) {
      if (signal?.aborted || attempt === 2) throw error;
    } finally {
      signal?.removeEventListener("abort", cancel);
      clearTimeout(timeout);
    }
  }
  throw new Error("Could not load " + path);
}

// Real events from demo/record.py. Wait where the visitor pressed the key.
// A recording owns neither a queue ticket nor a socket.
export class Replay {
  constructor(tell) {
    this.tell = tell;
  }

  async play(name) {
    this.stop();
    const token = (this.token = new AbortController());
    const { date, events } = await read(`recorded/${name}.json`, token.signal);
    if (this.token !== token) return;
    const isSearch = name === "why";
    const start = events.findIndex(([, e]) => e.kind === "back" && e.why === "start");
    this.press = events.findIndex(([, e]) => e.kind === "press");
    const result = events.findIndex(([, e]) => isSearch ? e.kind === "found" : e.kind === "back" && e.why === "asked");
    if (!date || start < 0 || result <= start || (!isSearch && (this.press <= start || this.press >= result))) {
      throw new Error("Incomplete recording");
    }
    this.events = events;
    this.at = 0;
    this.tell({ kind: "recording", date });
    this.run();
  }

  run() {
    if (!this.events || this.at >= this.events.length) return;
    const [delay, event] = this.events[this.at];
    this.timer = setTimeout(() => {
      this.at++;
      if (event.kind === "press") return;
      this.tell(event);
      this.run();
    }, delay);
  }

  rewind() {
    if (!this.events || this.press < 0) return false;
    clearTimeout(this.timer);
    // Fast-forward the recording's clock, never its evidence. A visitor
    // can press while files are still disappearing, but the recorded
    // timings describe the state at the original press.
    while (this.events && this.at < this.press) this.tell(this.events[this.at++][1]);
    if (!this.events) return false;
    this.at = this.press + 1;
    this.press = -1;
    this.run();
    return true;
  }

  stop() {
    clearTimeout(this.timer);
    this.token?.abort();
    this.token = this.events = null;
  }
}
