import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { Visit, bootResult, queueTicket } from "../page/visit.js";

const original = { WebSocket, fetch, setTimeout, clearTimeout };
const ready = { kind: "back", why: "start", same: true, order: 2, answer: 10 };
const pending = new Set();
function tick() {
  // Run to the next point that needs a human action, without a wall clock.
  for (const callback of pending) {
    pending.delete(callback);
    callback();
  }
}

class Wire {
  static OPEN = 1;
  sent = [];
  readyState = 1;

  send(data) {
    this.sent.push(typeof data === "string" ? JSON.parse(data) : new TextDecoder().decode(data));
  }

  hear(event) {
    this.onmessage({ data: JSON.stringify(event) });
  }

  admit() {
    this.hear({ kind: "yours", seconds: 300, idle: 75 });
    this.hear({ kind: "clear" });
    this.hear(ready);
  }

  close() {
    this.readyState = 3;
    this.onclose();
  }
}

let visit, events, files;
beforeEach(() => {
  events = [];
  files = [];
  pending.clear();
  globalThis.setTimeout = (callback) => {
    pending.add(callback);
    return callback;
  };
  globalThis.clearTimeout = (callback) => pending.delete(callback);
  globalThis.WebSocket = Wire;
  globalThis.fetch = async (file) => {
    files.push(file);
    const tape = [ready, { kind: "dead" }, { kind: "press" }, { ...ready, why: "asked" }];
    return { ok: true, json: async () => ({ date: "31 December 2026", events: tape.map((e) => [0, e]) }) };
  };
  visit = new Visit("https://example.org", (event) => events.push(event));
});
afterEach(() => {
  visit.reset();
  Object.assign(globalThis, original);
});

test("queue estimates round up, with no promise of an immediate start", () => {
  const guest = { name: "delete" };
  assert.deepEqual(queueTicket({ place: 7, seconds: 313 }, guest), {
    place: 7, line: "No. 7 in line", estimate: "Estimated wait up to 6 min", canWatch: true,
  });
  for (const seconds of [0, 1, 59]) {
    const ticket = queueTicket({ place: 1, seconds }, guest);
    assert.equal(ticket.line, "You’re next");
    assert.equal(ticket.estimate, "Estimated wait under 1 min");
  }
  for (const [place, seconds] of [[0, 2], [1.5, 3], [1, -1], [1, NaN], [null, 0]]) {
    assert.equal(queueTicket({ place, seconds }, guest), null);
  }
});

test("a place in line cannot offer a recording for a custom search or interactive shell", () => {
  const event = { place: 2, seconds: 60 };
  assert.ok(queueTicket(event, { name: "why" }).canWatch);
  assert.equal(queueTicket(event, { name: "why", custom: true }).canWatch, false);
  assert.equal(queueTicket(event, { name: "terminal" }).canWatch, false);
});

function queue(action) {
  visit.run(action);
  const socket = visit.socket;
  socket.onopen();
  socket.hear({ kind: "queue", place: 2, seconds: 30 });
  return socket;
}

test("send only a size while waiting, then just the first request", () => {
  assert.equal(visit.socket, undefined);
  const wire = queue({ name: "delete" });
  visit.run({ name: "crash" });
  wire.hear({ kind: "yours" });
  wire.hear({ kind: "clear" });
  assert.equal(visit.type("early"), false);
  assert.deepEqual(wire.sent, [{ kind: "size", columns: 80, rows: 24 }]);
  wire.hear(ready);
  assert.deepEqual(wire.sent.slice(1), ["rm -rf /* 2>/dev/null\r"]);
  assert.equal(visit.rewind(), true);
  assert.equal(visit.rewind(), false);
  wire.hear({ kind: "clear" });
  wire.hear({ kind: "look", files: 3030 });
  assert.equal(visit.live, false);
  wire.hear({ ...ready, why: "asked", same: false });
  assert.equal(events.at(-1).same, false);
  assert.equal(visit.live, true);
  assert.deepEqual(wire.sent.slice(2), [{ kind: "rewind" }]);
});

test("a stale queue ticket cannot send a command or close the next guest", () => {
  const old = queue({ name: "crash" });
  visit.end("cancel");
  const next = queue({ name: "terminal" });
  old.hear(ready);
  old.onclose();
  next.admit();
  assert.equal(visit.live, true);
  assert.equal(next.sent.length, 1);
  const input = "tea".repeat(2048);
  assert.ok(visit.type(input));
  assert.equal(next.sent.slice(1).join(""), input);
});

test("a search keeps the shell closed until a fresh answer", () => {
  const action = { name: "why", steps: ["echo 1"], custom: true };
  const wire = queue(action);
  wire.admit();
  assert.deepEqual(wire.sent[1], { kind: "why", steps: action.steps });
  wire.hear({ kind: "found", reason: "reproduced" });
  assert.equal(visit.type("late"), false);
  wire.hear({ ...ready, why: "searched" });
  assert.equal(visit.live, true);
});

test("an ended guest never turns into a successful rewind or recording", () => {
  for (const why of ["lost", "time", "idle"]) {
    const wire = queue({ name: "kill" });
    wire.admit();
    visit.rewind();
    wire.hear({ kind: "end", why });
    wire.hear({ ...ready, why: "asked" });
    assert.equal(events.at(-1).why, why);
    assert.equal(visit.live, false);
  }
  assert.deepEqual(files, []);
});

test("release the queue before playback and wait at the recorded press", async () => {
  const wire = queue({ name: "crash" });
  await visit.record();
  assert.equal(wire.readyState, 3);
  tick();
  assert.equal(events.find((e) => e.kind === "recording").date, "31 December 2026");
  assert.equal(events.at(-1).kind, "dead");
  assert.equal(visit.type("live?"), false);
  assert.ok(visit.rewind());
  tick();
  assert.equal(events.at(-1).why, "asked");
  assert.equal(visit.live, false);
});

test("never substitute a recording for a custom search or terminal", () => {
  for (const action of [{ name: "terminal" }, { name: "why", steps: ["echo 2"], custom: true }]) {
    const wire = queue(action);
    wire.hear({ kind: "full", text: "No room" });
    assert.equal(events.at(-1).why, "unavailable");
    assert.equal(events.at(-1).reason, "No room");
    assert.deepEqual(files, []);
  }
});

test("late fetches cannot cross from a recording into a live visit", async () => {
  const old = queue({ name: "delete" });
  old.hear({ kind: "full", text: "No room" });
  visit.end("cancel");
  queue({ name: "terminal" }).admit();
  await new Promise((resolve) => setImmediate(resolve));
  tick();
  assert.equal(events.at(-1).name, "terminal");
  assert.equal(visit.live, true);
});

test("an out-of-order acknowledgement never repeats a command", () => {
  const wire = queue({ name: "delete" });
  wire.admit();
  wire.hear(ready);
  assert.equal(wire.sent.length, 2);
  assert.equal(visit.live, false);
  assert.equal(events.at(-1).why, "disconnected");
});

test("a lost connection during a rewind cannot load a recording", () => {
  const wire = queue({ name: "crash" });
  wire.admit();
  assert.ok(visit.rewind());
  wire.hear({ kind: "clear" });
  tick();
  assert.equal(events.at(-1).why, "disconnected");
  assert.deepEqual(files, []);
  assert.equal(wire.readyState, 3);
});

test("a new command after playback requests a real guest", async () => {
  queue({ name: "delete" });
  await visit.record();
  tick();
  assert.equal(visit.live, false);
  visit.run({ name: "why", steps: ["echo tea"], custom: true });
  assert.equal(visit.phase, "connecting");
  visit.socket.admit();
  assert.deepEqual(visit.socket.sent, [{ kind: "why", steps: ["echo tea"] }]);
  assert.deepEqual(files, ["recorded/delete.json"]);
});

test("a static copy plays all four real recordings without contacting the server", async () => {
  visit = new Visit(null, (event) => events.push(event));
  globalThis.fetch = async (file) => ({
    ok: true, json: async () => JSON.parse(readFileSync(new URL("../page/" + file, import.meta.url))),
  });
  for (const name of ["delete", "crash", "kill", "why"]) {
    events = [];
    await visit.run({ name });
    tick();
    assert.equal(visit.socket, null);
    assert.equal(visit.live, false);
    assert.ok(events.find((e) => e.kind === "recording")?.date);
    assert.equal(events.some((e) => e.why === "asked"), false);
    if (name === "why") {
      assert.equal(events.at(-1).kind, "found");
      assert.equal(events.filter((e) => e.kind === "trial").length, 46);
    } else {
      assert.equal(visit.rewind(), true);
      tick();
      const answers = events.filter((e) => e.why === "asked");
      assert.equal(answers.length, 1);
      assert.ok(answers[0].same && answers[0].answer >= answers[0].order);
    }
    assert.equal(visit.rewind(), false);
  }
});

test("an early key press keeps every file report before the recorded rewind", async () => {
  const tape = JSON.parse(readFileSync(new URL("../page/recorded/delete.json", import.meta.url)));
  visit = new Visit(null, (event) => events.push(event));
  globalThis.fetch = async () => ({ ok: true, json: async () => tape });
  await visit.run({ name: "delete" });
  const gone = () => events.flatMap((e) => e.gone || []);
  for (const callback of pending) {
    pending.delete(callback);
    callback();
    if (gone().length >= 492) break;
  }
  assert.equal(gone().length, 492);
  assert.ok(visit.rewind());
  tick();
  assert.equal(gone().length, 3023);
  assert.deepEqual(gone(), tape.events.flatMap(([, event]) => event.gone || []));
  assert.equal(events.filter((e) => e.why === "asked").length, 1);
  assert.ok(events.findLastIndex((e) => e.gone) < events.findIndex((e) => e.kind === "rewinding"));
});

test("no date or missing result means no playback", async () => {
  visit = new Visit(null, (event) => events.push(event));
  for (const date of ["", "31 December 2026"]) {
    globalThis.fetch = async () => ({ ok: true, json: async () => ({ date, events: [[0, ready]] }) });
    await visit.run({ name: "crash" });
    tick();
    assert.equal(events.at(-1).why, "missing");
    assert.equal(visit.live, false);
  }
  assert.equal(events.some((e) => e.kind === "recording"), false);
});

test("same boot needs two matching live IDs or the original recorded verdict", () => {
  assert.equal(bootResult("start", { same: true, boot: "start" }, false), "Same boot");
  assert.equal(bootResult("start", { same: true, boot: "next" }, false), "Different boot");
  assert.equal(bootResult("start", { same: false, boot: "start" }, false), "Different boot");
  assert.equal(bootResult("", { same: true, boot: "" }, false), "Boot ID unavailable");
  assert.equal(bootResult("", { same: true }, true), "Same boot");
});

test("a cold read can recover without dispatching a second guest command", async () => {
  const recording = globalThis.fetch;
  let tries = 0;
  globalThis.fetch = async (path) => ++tries === 1 ? { ok: false, status: 503 } : recording(path);
  const wire = queue({ name: "kill" });
  await visit.record();
  tick();
  assert.equal(tries, 2);
  assert.equal(wire.sent.length, 1);
  assert.equal(events.at(-1).kind, "dead");
});
