import { $, clock, count, read, setupSound, sound, time } from "./ui.js";
import { Machine } from "./machine.js";
import { Inspector } from "./inspector.js";
import { Visit } from "./visit.js";
import { Search } from "./why.js";

const recordingsOnly = Boolean(document.querySelector("meta[name=recordings]"));
const home = recordingsOnly ? null : document.querySelector("meta[name=live]")?.content || location.origin;
const invitation = $("pitch").textContent;
const machine = new Machine();
const visit = new Visit(home, receive);
const inspector = new Inspector(visit, rewind, typed);
const search = new Search(run, () => visit.end("release"), () => visit.record(), recordingsOnly);
const labels = { delete: "Delete its files", crash: "Crash the kernel", kill: "Kill all processes" };
const captions = { delete: "File deletion", crash: "Kernel crash command", kill: "Process shutdown", terminal: "Terminal session" };

let date, deadline, lastReport, before, incident, waiting, pendingReports, line = "";
let active = false, selected = "delete", wrecked = false;
let source, notice, observedPanic = false, awaitingKey = false;

function words(first, last, body) {
  const title = $("headline");
  $("result").hidden = true;
  $("summary").textContent = "";
  title.firstElementChild.textContent = first;
  title.lastElementChild.textContent = last;
  $("pitch").textContent = body;
}

function show(phase, status, message = "") {
  source = date ? `Recording · ${date}` : status;
  notice = message || $("pitch").textContent;
  $("studio").classList.toggle("engaged", active || Boolean(date));
  $("studio").classList.toggle("dark", wrecked || phase === "lost");
  $("machine").dataset.phase = phase;
  $("machine").classList.toggle("recorded", Boolean(date));
  $("state").textContent = source;
  inspector.status(source, notice);
  if (visit.busy && $("physical").matches(":focus-visible")) awaitingKey = true;
  $("physical").disabled = visit.busy || phase === "lost";
  $("physical").setAttribute("aria-label", phase === "back" ? "Show the last rewind receipt" : "Press the yellow rewind key");
  search.lock(visit.busy, source);
}

function primary(icon, text, click, more = false) {
  // Hiding a menu or disabling a focused button leaves the next Tab
  // after that control. Hand it back once the next action is available.
  const current = document.activeElement;
  if (current.matches?.(":focus-visible") &&
      (current === $("action") || $("actions").contains(current))) awaitingKey = true;
  $("action-icon").setAttribute("href", "#" + icon);
  $("action-word").textContent = text;
  $("action").disabled = !click;
  $("action").onclick = click;
  $("action").parentElement.classList.toggle("gold", icon === "rewind" || icon === "new");
  $("more").hidden = !more;
  $("more").setAttribute("aria-expanded", "false");
  $("actions").hidden = true;
  if (click && awaitingKey) {
    const box = $("action").getBoundingClientRect();
    if (document.activeElement === document.body && box.top >= 0 && box.bottom <= innerHeight) {
      $("action").focus({ preventScroll: true });
    }
    awaitingKey = false;
  }
}

function secondary(icon, text, click) {
  $("second-icon").setAttribute("href", "#" + icon);
  $("second-word").textContent = text;
  $("secondary").onclick = click;
  $("secondary").hidden = !click;
}

function note(text = "", more = "", click = null) {
  $("notice").hidden = !text && !more;
  $("resume").hidden = true;
  $("message").textContent = text;
  $("next").hidden = !click;
  $("next").textContent = more;
  $("next").onclick = click;
}

function openTerminal() {
  inspector.open("terminal");
  if (!visit.busy && !active && !date) run({ name: recordingsOnly ? selected : "terminal" });
}

function startButtons() {
  primary(selected === "delete" ? "trash" : selected, labels[selected], () => run({ name: selected }), true);
  secondary("shell", recordingsOnly ? "Watch shell" : "Open terminal", openTerminal);
}

function ready() {
  words("Break this", "computer.", recordingsOnly || date
    ? "Play a real Linux visit. Press the yellow key to see the recorded rewind." : invitation);
  startButtons();
  note();
  show(recordingsOnly ? "off" : "ready",
    recordingsOnly ? "Recorded demo · Linux" : active ? "Live · Linux" : "A rewind key for failing tests");
}

function clearVisit(lost = false) {
  clearTimeout(waiting);
  date = deadline = before = lastReport = incident = waiting = null;
  active = wrecked = inspector.canPlay = false;
  line = "";
  pendingReports = null;
  if (lost) inspector.plan.hush(true);
  else inspector.mark();
  inspector.clear();
  $("remaining").textContent = "";
}

function tryLive() {
  if (recordingsOnly) return location.assign("https://mulligan.boxd.sh/");
  visit.end("release");
  openTerminal();
}

function run(action) {
  if (visit.busy) return false;
  if (action.name !== "why") machine.prepare();
  if (action.name in labels) selected = action.name;
  if (action.name === "why") search.wait("Starting the search…");
  note();
  visit.run(action);
  return true;
}

function cancel() {
  visit.end("cancel");
}

function rewind() {
  if (visit.busy) return;
  if (!visit.rewind()) {
    machine.tap();
    sound("key");
    note("Break it first. Then press this key to get everything back.");
    return;
  }
  sound("key");
}

function toSearch() {
  $("question").focus({ preventScroll: true });
  $("why").scrollIntoView();
}

function begin(name) {
  clearTimeout(waiting);
  note();
  if (name === "why") {
    inspector.canPlay = false;
    search.begin(date);
    show("working", "Testing the receipt");
    primary("again", "Testing…", null);
    secondary("down", "See trials", toSearch);
    return;
  }
  if (name === "terminal") {
    ready();
    inspector.focus();
    return;
  }
  incident = name;
  observedPanic = false;
  inspector.canPlay = true;
  primary("again", "Running…", null);
  secondary("shell", date ? "See recording" : "Open terminal", openTerminal);
  const task = { delete: "Deleting files", kill: "Stopping processes", crash: "Sending crash command" };
  show("working", task[name] + "…", task[name] + " in the guest.");
  waiting = setTimeout(() => {
    if (!wrecked && visit.phase === "ready") {
      primary("rewind", "Rewind", rewind);
      show("working", "Waiting for a report", "The command was sent. There is no confirmed result yet.");
      note("Still waiting for a result. You can inspect the terminal or rewind now.");
    }
  }, 5500);
}

function typed(data) {
  if (data.startsWith("\x1b[") || wrecked) return;
  incident = "terminal";
  primary("rewind", "Rewind", rewind);
  secondary("shell", "Open terminal", openTerminal);
  words("Your", "machine.", "Keep experimenting in the terminal or rewind to the instant before your first command.");
  show("ready", "Live · Shell open");
}

function broken(label, reason) {
  if (visit.phase !== "ready") return;
  clearTimeout(waiting);
  const first = !wrecked;
  if (first) {
    machine.go(1);
    sound("scatter");
  }
  wrecked = true;
  words("Take it", "back.", reason);
  primary("rewind", "Rewind", rewind);
  secondary("shell", date ? "See recording" : "Open terminal", openTerminal);
  show("broken", label);
  if (date) note("This is a recorded visit.", "Try live", tryLive);
  else note();
}

function silent() {
  inspector.plan.hush(true);
  broken("No reply from Linux", "The guest stopped reporting. Press the yellow key to rewind the whole machine.");
}

function observe(event) {
  if (pendingReports) {
    if (pendingReports.length < 32) pendingReports.push(event);
    return;
  }
  lastReport = performance.now();
  const files = inspector.report(event);
  if (!files || visit.phase !== "ready") return;
  const { total, missing } = files;
  if (missing > total / 2) {
    const left = total - missing;
    broken(`${count(missing)} files gone`,
      `${count(missing)} of ${count(total)} watched files are gone. ${left ? `${count(left)} left. ` : ""}Press the yellow key to rewind.`);
  } else if (missing > 0 && incident === "delete" && !wrecked) {
    words("Going,", "going…", `Linux has lost ${count(missing)} of ${count(total)} files so far. Watch the file map or rewind now.`);
    primary("rewind", "Rewind", rewind);
    show("working", "Deleting files…");
  }
}

function returned(event) {
  clearTimeout(waiting);
  const receipt = event.why === "asked";
  const missing = inspector.plan.gone();
  let label = captions[incident] || "Manual rewind";
  if (incident === "delete" && missing) label = `${count(missing)} file${missing === 1 ? "" : "s"} gone`;
  if (incident === "crash" && observedPanic) label = "Kernel panic";
  inspector.mark();
  for (const report of pendingReports || []) inspector.report(report);
  pendingReports = null;
  if (wrecked && receipt) sound("wind");
  machine.go(0);
  inspector.plan.hush(false);
  inspector.canPlay = false;
  active = visit.mode === "live";
  wrecked = false;
  lastReport = performance.now();
  if (event.why === "searched") search.complete();
  if (!receipt) ready();
  else {
    const stamp = inspector.stamp(event, label, date, before);
    const verified = stamp === "Same boot";
    const summary = `${stamp}. Rewind took ${time(event.order)}. Linux answered after ${time(event.answer)}.`;
    words("It’s back.", "", "A test caught a bill for 6,000. Rewind between runs to find the cause.");
    $("result-order").textContent = time(event.order);
    $("result-answer").textContent = time(event.answer);
    $("result-boot").textContent = stamp;
    $("result-boot").classList.toggle("unverified", !verified);
    $("summary").textContent = summary;
    $("result").hidden = false;
    primary("down", "Find a bug", toSearch);
    secondary("again", "Break it again", () => date ? visit.end("release") : ready());
    show("back", verified ? "Same boot verified" : "Guest answered", summary);
    note("", "See receipt", () => inspector.open("receipt"));
    $("resume").hidden = false;
    $("resume").textContent = date ? "Try live" : "Open terminal";
    $("resume").onclick = date ? tryLive : openTerminal;
    inspector.focus();
  }
  incident = null;
  before = event.boot;
}

function end({ why, reason }) {
  clearTimeout(waiting);
  const replay = date;
  const lost = why === "lost" || why === "disconnected";
  const ended = {
    time: "Your five minutes are up. The server released the machine.",
    idle: "After 75 quiet seconds, the server released your machine.",
    lost: "The machine didn’t come back. The server retired it and is preparing another one.",
    disconnected: "The connection closed. We can’t verify the last result.",
    unavailable: reason || "No live machine available. We can’t run custom commands in a recording.",
    missing: "The live machine and its recording are unavailable. Check your connection and try again.",
  }[why];
  search.stop(ended);
  clearVisit(lost);
  if (replay && !recordingsOnly) inspector.load("files.json");
  if (lost) {
    $("file-count").textContent = "Last report";
    words(why === "lost" ? "Machine" : "Link", "lost.", ended);
    primary("new", "New machine", () => run({ name: "terminal" }));
    secondary("shell", "Open terminal", openTerminal);
    note();
    show("lost", "Session ended");
    return;
  }
  machine.go(0);
  ready();
  if (ended) {
    if (inspector.receipt && (why === "idle" || why === "time")) {
      note(ended, "Last receipt", () => inspector.open("receipt"));
    } else note(ended);
    show("off", "No live session", ended);
  }
  if (why === "unavailable" || why === "missing") {
    $("undo").disabled = false;
    $("undo").querySelector("span").textContent = "Try live";
    $("undo").onclick = tryLive;
  }
}

function receive(event) {
  const { kind } = event;
  const action = visit.action;
  switch (kind) {
    case "connecting":
      clearVisit();
      if (!inspector.path) inspector.load("files.json");
      inspector.forgetReceipt();
      if ($("machine").dataset.phase === "lost") {
        words("One", "moment.", "The last visit ended. Waiting for a new machine to answer.");
      }
      $("undo").querySelector("span").textContent = "Rewind";
      $("undo").onclick = rewind;
      primary("again", "Connecting…", null);
      secondary("close", "Cancel", cancel);
      show("working", "Getting a computer…", "Waiting for a live machine.");
      break;
    case "queue": {
      const { place, seconds } = event;
      const line = place === 1 ? "You’re next" : `No. ${place} in line`;
      const estimate = `All machines are busy. Estimated wait up to ${Math.ceil(seconds / 60)} min.`;
      show("working", line, estimate);
      const canWatch = !action.custom && action.name !== "terminal";
      note(estimate, canWatch ? "Leave line and play a recording" : "", canWatch ? () => visit.record() : null);
      primary("again", "Waiting…", null);
      if (action.name === "why") search.wait(`${line}. ${estimate}`, canWatch);
      break;
    }
    case "yours":
      deadline = Date.now() + event.seconds * 1000;
      show("working", "Waiting for Linux…");
      note();
      break;
    case "fallback":
      clearVisit();
      inspector.forgetReceipt();
      primary("again", "Loading…", null);
      secondary("close", "Cancel", cancel);
      show("off", "Loading recording…", event.reason || "No live machine could be reached.");
      note(event.reason || "No live machine could be reached. Loading a recording.");
      if (action.name === "why") search.wait("No live machine available. Loading a recording…");
      break;
    case "recording":
      date = event.date;
      if (!recordingsOnly) inspector.load("recorded/files.json");
      show("off", "Recording");
      break;
    case "clear":
      // Hold the first file report until the guest confirms its return.
      pendingReports = [];
      inspector.clear();
      line = "";
      break;
    case "begin":
      begin(event.name);
      break;
    case "look":
      observe(event);
      break;
    case "rewinding":
      clearTimeout(waiting);
      machine.press();
      primary("again", "Rewinding…", null);
      $("result").hidden = true;
      note();
      $("pitch").textContent = "Waiting for a program inside the machine to answer.";
      show("working", "Waiting for Linux…");
      break;
    case "back":
      returned(event);
      break;
    case "silence":
      if (visit.phase !== "ready") break;
      if (event.part === "lookout") silent();
      else {
        $("log").textContent = "The shell closed. Rewind to open it again.";
        primary("rewind", "Rewind", rewind);
        secondary("shell", "View terminal", openTerminal);
      }
      break;
    case "dead":
      if (!wrecked) silent();
      break;
    case "console": {
      const lines = (line + event.text).split("\n");
      line = lines.pop().slice(-4096);
      for (const entry of lines) {
        if (!entry.includes("virtax_init")) inspector.write("\x1b[91m" + entry.trimEnd() + "\x1b[0m\r\n");
        if (entry.includes("Kernel panic")) {
          observedPanic = true;
          broken("Kernel panic", "Linux crashed. The yellow key works from outside the machine. Press it to rewind.");
        }
      }
      break;
    }
    case "bytes":
      inspector.write(event.data);
      break;
    case "text":
      inspector.write(event.text);
      break;
    case "skipped":
      $("limited").textContent = `Skipped ${count(event.bytes)} bytes of fast output.`;
      break;
    case "trial":
      search.trial(event);
      break;
    case "found":
      search.found(event);
      if (date) {
        show("off", "Recording");
        startButtons();
        note("The search ran in a recorded visit.", "Try live", tryLive);
      }
      break;
    case "end":
      end(event);
      break;
  }
}

function popover(trigger, menu) {
  const button = $(trigger);
  const box = $(menu);
  const close = () => {
    button.setAttribute("aria-expanded", "false");
    box.hidden = true;
  };
  button.onclick = () => {
    if (!box.hidden) return close();
    button.setAttribute("aria-expanded", "true");
    box.hidden = false;
  };
  document.addEventListener("click", (event) => {
    if (!button.contains(event.target)) close();
  });
  document.addEventListener("focusin", (event) => {
    if (!box.contains(event.target) && !button.contains(event.target)) close();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !box.hidden) {
      close();
      button.focus();
    }
  });
}

setupSound();
popover("menu", "jump");
popover("more", "actions");
$("physical").onclick = () => {
  if ($("machine").dataset.phase === "back") {
    machine.tap();
    inspector.open("receipt");
  } else rewind();
};
$("result").onclick = () => inspector.open("receipt");
$("disk-open").onclick = () => {
  inspector.open("map");
  if (!visit.busy && !active && !date && !recordingsOnly) run({ name: "terminal" });
};
for (const action of document.querySelectorAll("[data-incident]")) {
  action.onclick = () => run({ name: action.dataset.incident });
}
for (const intent of ["pointerenter", "focusin"]) {
  $("action").parentElement.addEventListener(intent, () => machine.prepare(), { once: true });
}
$("machine").querySelector(".controls").addEventListener("pointerdown", () => machine.prepare(), { once: true });

setInterval(() => {
  if (!active || !deadline) return;
  const remaining = `${clock(Math.max(0, (deadline - Date.now()) / 1000))} left`;
  if ($("remaining").textContent !== remaining) $("remaining").textContent = remaining;
  if (!visit.live || wrecked || performance.now() - lastReport < 2400) return;
  if (incident === "kill" || incident === "crash") silent();
}, 400);

window.addEventListener("pagehide", () => visit.end("release"));
ready();
// The live path list is large. It is needed only after a visitor starts.
// A static reader can open the recorded map without ever starting a visit.
if (recordingsOnly) inspector.load("files.json");
function loadChanges() {
  read("changes.json").then((list) => search.show(list)).catch(() => search.unavailable(loadChanges));
}
loadChanges();
window.controlsReady?.();
