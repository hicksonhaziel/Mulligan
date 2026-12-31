// One visitor, one machine. Nothing here pretends: the squares, the text, the
// times and how far the computer is apart all come from the real machine, or
// from the server that takes it back.

import { FitAddon } from "./vendor/addon-fit.mjs";
import { Terminal } from "./vendor/xterm.mjs";
import { Machine } from "./machine.js";
import { Plan } from "./map.js";
import { Tape } from "./tape.js";
import { Search } from "./why.js";

const $ = (id) => document.getElementById(id);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const count = (n) => n.toLocaleString("en-US");
// This page may also be served from somewhere else than the machines are.
const HOME = document.querySelector("meta[name=live]")?.content || location.origin;
const SILENT = 900; // ms without a report until we say that it is dead

const plan = new Plan(document.querySelector("#plan canvas"), $("name"));
const machine = new Machine($("stage"));
const search = new Search((steps) => {
  if (offline) return tape.play("why");
  whenMine(() => order("why", { steps }));
});
// What the page shows when no real machine can be had. It always says so.
const tape = new Tape((event) => told[event.kind]?.(event));
let files = [];

// The terminal measures its letters once, so the font has to be there first.
const slow = new Promise((done) => setTimeout(done, 2000));
await Promise.race([document.fonts.load("20px " + css("--code")), slow]).catch(() => {});
const terminal = new Terminal({
  fontFamily: css("--code"),
  fontSize: matchMedia("(max-width: 900px)").matches ? 15 : 20,
  lineHeight: 1.15,
  scrollback: 2000,
  cursorBlink: true,
  allowTransparency: true,
  theme: {
    background: "#00000000",
    foreground: css("--glass-ink"),
    cursor: css("--glass-ink"),
    brightRed: css("--bad"),
  },
});
const fit = new FitAddon();
terminal.loadAddon(fit);
terminal.open($("terminal"));
fit.fit();
terminal.write("Type here, or press a button.\r\n# ");

let socket, ends = 0, heard = 0;
let mine = false, dead = false, searching = false, offline = false;
let place = ""; // in the queue
let line = ""; // of the serial console, until it is complete
let pressed = "delete"; // the disaster a recording shows
let waiting = []; // what to do once the machine is ours

function say(text) {
  $("said").textContent = text;
}

function state(text, dead = false) {
  if (tape.on) text = `${place && place + ". "}Recording of ${tape.date}`;
  document.querySelector("#pulse .state").textContent = text;
  $("pulse").classList.toggle("dead", dead);
}

function order(kind, more = {}) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ kind, ...more }));
}

function whenMine(act) {
  if (mine) return act();
  waiting.push(act);
  connect();
}

function type(text) {
  whenMine(() => socket.send(new TextEncoder().encode(text)));
}

function connect() {
  if (socket && socket.readyState <= WebSocket.OPEN) return;
  let told_why = false, reached = false;
  socket = new WebSocket(HOME.replace("http", "ws") + "/machine");
  socket.binaryType = "arraybuffer";
  state("Getting you a computer");
  socket.onopen = () => order("size", { columns: terminal.cols, rows: terminal.rows });
  socket.onmessage = ({ data }) => {
    if (data instanceof ArrayBuffer) return terminal.write(new Uint8Array(data));
    const said = JSON.parse(data);
    reached = true;
    if (said.kind === "end" || said.kind === "full") told_why = true;
    told[said.kind]?.(said);
  };
  socket.onclose = () => {
    const wanted = waiting.length > 0;
    place = "";
    if (!reached) offline = true;
    else if (!told_why) say("The line to the computer is gone. Press a button to get a new one.");
    mine = searching = dead = false;
    waiting = [];
    search.stop();
    state("Not connected");
    plan.back();
    machine.go(0);
    $("up").textContent = $("left").textContent = "";
    if (offline && wanted && !tape.on) tape.play(pressed);
  };
}

/** The real one is gone, so the one in the picture comes apart. */
function died(text) {
  if (dead) return;
  dead = true;
  plan.hush(true);
  machine.go(1);
  state("Nothing inside answers", true);
  say(text);
}

const told = {
  queue({ place: number, seconds }) {
    place = number === 1 ? "You are next" : `Number ${number} in line`;
    state(place);
    if (tape.on) return;
    say(`All the computers are taken. Yours is free in ${Math.ceil(seconds / 60)} min at most. Until then, this is a recording.`);
    tape.play(pressed, 5000);
  },
  full({ text }) {
    waiting = [];
    say(text);
  },
  yours({ seconds }) {
    ends = Date.now() + seconds * 1000;
    place = "";
    tape.stop();
  },
  clear() {
    terminal.reset();
  },
  text({ text }) {
    terminal.write(text);
  },
  dead() {
    died("Nothing inside answers any more. Press Mulligan.");
  },
  back({ why, order: ms, answer, pages, same }) {
    mine = !tape.on;
    dead = false;
    heard = performance.now();
    plan.back();
    machine.go(0);
    $("files").textContent = count(files.length);
    state("Running");
    if (why === "start" && tape.on) say(offline ? "No live computer can be reached right now. This is a recording of a real one." : "This is a recording of a real one. Yours is coming.");
    else if (why === "start") say("This one is yours for five minutes. Everything you do here really happens to it.");
    if (why === "asked")
      say(
        `Back in ${Math.round(ms)} ms. ` +
          (same ? "It is the same machine, and it never restarted. " : "It is not the same start of the machine. ") +
          `A program inside answered after ${Math.round(answer)} ms, and ${count(Math.round((pages * 4) / 102.4) / 10)} MB of changes are gone.`,
      );
    if (mine && why !== "searched" && !search.busy) terminal.focus({ preventScroll: true });
    if (mine) for (const act of waiting.splice(0)) act();
  },
  look(report) {
    heard = performance.now();
    if (dead && !report.beat) return;
    dead = false;
    plan.hush(false);
    plan.report(report);
    const gone = plan.gone();
    machine.go(files.length ? Math.min(1, gone / files.length / 0.9) : 0);
    state(gone > files.length * 0.9 ? "Running, with nothing left" : "Running");
    if (gone > files.length / 2) say(`${count(gone)} of its ${count(files.length)} files are gone, for real. Press Mulligan when you have seen enough.`);
    $("files").textContent = count(files.length - gone + (report.new ?? plan.fresh.length));
    if (report.up) $("up").textContent = `Up ${clock(report.up)}`;
  },
  searching() {
    searching = true;
    state("Searching");
    search.searching();
  },
  trial(said) {
    search.trial(said);
  },
  found(said) {
    searching = false;
    search.found(said);
  },
  console({ text }) {
    // Lines of the kernel. The machine's own init also writes here, about its
    // housekeeping, and nobody needs that in the middle of their typing.
    line += text;
    const lines = line.split("\n");
    line = lines.pop();
    for (const one of lines)
      if (!one.includes("virtax_init")) terminal.write("\x1b[91m" + one.trimEnd() + "\x1b[0m\r\n");
    if (text.includes("Kernel panic")) died("Its kernel is dead. Those were its last words. Press Mulligan.");
  },
  skipped({ bytes }) {
    say(`We left out ${count(Math.round(bytes / 1024))} KB of text. It came too fast to show.`);
  },
  end({ why }) {
    say(
      {
        time: "Your five minutes are over, and somebody else may be waiting. Press a button to get another one.",
        idle: "You were away for a while, so the computer went back. Press a button to get another one.",
        lost: "This one did not come back, so we threw it away and are building a new one. Press a button to get another.",
      }[why] ?? "The connection ended. Press a button to get another computer.",
    );
  },
};

function clock(seconds) {
  const all = Math.floor(seconds), two = (n) => String(n).padStart(2, "0");
  return `${Math.floor(all / 60)}:${two(all % 60)}`;
}

setInterval(() => {
  if (!mine) return;
  $("left").textContent = `${clock(Math.max(0, (ends - Date.now()) / 1000))} left`;
  // The lookout inside speaks ten times a second.
  if (!searching && performance.now() - heard > SILENT) died("Nothing inside answers any more. Press Mulligan.");
}, 150);

terminal.onData((text) => {
  if (tape.on || offline) return say("This is a recording, so you cannot type into it. Reload the page to try for a live computer.");
  type(text);
});
terminal.onResize(({ cols, rows }) => order("size", { columns: cols, rows }));
$("screen").addEventListener("click", () => terminal.focus({ preventScroll: true }));
for (const button of document.querySelectorAll("[data-type]"))
  button.addEventListener("click", () => {
    pressed = button.dataset.tape;
    if (offline || tape.on) return tape.play(pressed);
    type(button.dataset.type + "\r");
  });
for (const button of [$("mulligan"), document.querySelector("#stage button")])
  button.addEventListener("click", () => {
    if (tape.on && tape.held) machine.press();
    if (tape.on) return tape.next();
    if (!mine) return say("Nothing is broken yet. Delete its files or crash it first, then press this.");
    machine.press();
    order("rewind");
  });

const read = async (name) => (await fetch(name)).json();
machine.load().catch(() => $("stage").classList.add("plain"));
read("files.json").then((list) => {
  files = list;
  plan.show(files);
  $("files").textContent = count(files.length);
});
search.show(await read("changes.json"));

const early = window.early;
window.early = undefined;
early[0]?.click();
