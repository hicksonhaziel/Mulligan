import { Replay } from "./replay.js";

// These shortcuts go to the demo guest through the same channel as the
// terminal. A live machine is requested only after an explicit action.
export const commands = {
  delete: "rm -rf /* 2>/dev/null",
  crash: "echo c > /proc/sysrq-trigger",
  kill: "kill -9 -1",
};

// Positions and estimates come from the desk. A place can change
// between reports. Never count down to a promised start in the browser.
export function queueTicket({ place, seconds }, action) {
  if (!Number.isSafeInteger(place) || place < 1 || !Number.isFinite(seconds) || seconds < 0) return null;
  return {
    place,
    line: place === 1 ? "You’re next" : `No. ${place} in line`,
    estimate: seconds < 60 ? "Estimated wait under 1 min" : `Estimated wait up to ${Math.ceil(seconds / 60)} min`,
    canWatch: !action.custom && action.name !== "terminal",
  };
}

const bytes = new TextEncoder();

// A tape omits the actual boot ID. A live receipt can also check that
// two nonempty IDs agree, independently of the server's comparison.
export function bootResult(before, back, recorded) {
  if (!back.same) return "Different boot";
  if (recorded) return "Same boot";
  if (!before || !back.boot) return "Boot ID unavailable";
  return before === back.boot ? "Same boot" : "Different boot";
}

export class Visit {
  constructor(home, tell) {
    if (home) {
      this.url = new URL("/machine", home);
      this.url.protocol = this.url.protocol === "https:" ? "wss:" : "ws:";
    }
    this.tell = tell;
    this.phase = "idle";
    this.size = { columns: 80, rows: 24 };
    this.mode = "live";
  }

  get busy() {
    return !["idle", "ready", "ended"].includes(this.phase);
  }

  get live() {
    return this.phase === "ready" && this.mode === "live";
  }

  run(action) {
    if (this.busy) return;
    this.action = action;
    if (this.live) return this.dispatch();
    if (!this.url) return this.record("This copy of the demo has recordings only.");
    if (this.mode === "tape" && action.name !== "terminal" && !action.custom) return this.record();
    this.reset();
    this.phase = "connecting";
    this.tell({ kind: "connecting" });
    let socket;
    try {
      socket = this.socket = new WebSocket(this.url);
    } catch {
      return this.record();
    }
    socket.binaryType = "arraybuffer";
    this.timer = setTimeout(() => this.record(), 15000);
    socket.onopen = () => {
      if (this.socket === socket) this.send("size", this.size);
    };
    socket.onmessage = ({ data }) => {
      if (this.socket !== socket) return;
      if (data instanceof ArrayBuffer) {
        this.tell({ kind: "bytes", data: new Uint8Array(data) });
        return;
      }
      let event;
      try {
        event = JSON.parse(data);
      } catch {
        return this.end("disconnected");
      }
      this.receive(event);
    };
    socket.onclose = () => {
      if (this.socket !== socket) return;
      if (this.phase === "connecting") this.record();
      else this.end("disconnected");
    };
  }

  // The queue reports every five seconds. A guest gets ten seconds
  // to answer a rewind. Allow for a slow link without waiting forever.
  expectReply() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.end("disconnected"), 24000);
  }

  receive(event) {
    if (!event?.kind) return this.end("disconnected");
    switch (event.kind) {
      case "queue":
        this.expectReply();
        this.phase = "queued";
        break;
      case "full":
        return this.record(event.text);
      case "yours":
        this.expectReply();
        this.phase = "preparing";
        break;
      case "end":
        return this.end(event.why);
      case "back": {
        const expected = { preparing: "start", loading: "start", searching: "searched", rewinding: "asked" };
        if (!event.why || event.why !== expected[this.phase] ||
            !Number.isFinite(event.order) || !Number.isFinite(event.answer) ||
            event.order < 0 || event.answer < event.order) {
          return this.end(this.mode === "tape" ? "missing" : "disconnected");
        }
        // "clear" only means the old shell went away. "back" is emitted
        // after the new lookout in the guest has answered.
        clearTimeout(this.timer);
        this.phase = "ready";
        this.tell(event);
        if (event.why === "start") this.dispatch();
        return;
      }
      case "trial":
        if (this.mode === "live") this.expectReply();
        break;
      case "found":
        // The live server still has to rewind and reopen the shell.
        // The search recording finishes here and has no shell.
        if (this.mode === "tape") this.phase = "ready";
        break;
    }
    this.tell(event);
  }

  dispatch() {
    const { name, steps } = this.action;
    if (name === "why") this.phase = "searching";
    this.tell({ kind: "begin", name });
    if (this.mode === "tape") return;
    if (name === "why") {
      this.expectReply();
      this.send("why", { steps });
    } else if (Object.hasOwn(commands, name)) this.type(commands[name] + "\r");
  }

  send(kind, fields = {}) {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify({ kind, ...fields }));
  }

  type(text) {
    if (!this.live || this.socket?.readyState !== WebSocket.OPEN) return false;
    const data = bytes.encode(text);
    // Match the server's input limit even for a multiline paste.
    for (let i = 0; i < data.length; i += 4096) this.socket.send(data.subarray(i, i + 4096));
    return true;
  }

  resize(columns, rows) {
    this.size = { columns, rows };
    this.send("size", this.size);
  }

  rewind() {
    if (this.phase !== "ready") return false;
    if (this.mode === "tape") {
      if (!this.tape.rewind()) return false;
    } else {
      if (this.socket?.readyState !== WebSocket.OPEN) return false;
      this.expectReply();
      this.send("rewind");
    }
    this.phase = "rewinding";
    this.tell({ kind: "rewinding" });
    return true;
  }

  async record(reason = "") {
    const { name, custom } = this.action;
    // A canned result can never answer a request about a custom command.
    if (custom || name === "terminal") return this.end("unavailable", reason);
    this.reset();
    this.phase = "loading";
    this.mode = "tape";
    this.tell({ kind: "fallback", reason });
    const tape = (this.tape = new Replay((event) => {
      if (this.tape === tape) this.receive(event);
    }));
    try {
      await tape.play(name);
    } catch {
      if (this.tape === tape) this.end("missing");
    }
  }

  reset() {
    clearTimeout(this.timer);
    this.tape?.stop();
    this.tape = null;
    const socket = this.socket;
    this.socket = null;
    socket?.close();
    this.mode = "live";
  }

  end(why, reason = "") {
    this.reset();
    this.phase = "ended";
    this.tell({ kind: "end", why, reason });
  }
}
