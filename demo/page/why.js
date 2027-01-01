import { $, node, read, sound, time } from "./ui.js";
import { explanation, flip, format, prices, sameSteps, total, validChanges } from "./trials.js";

const limit = 14;
const question = $("challenge").textContent;
const print = $("print");

function ticket(trial, label, custom) {
  const lines = trial.says.trim().split("\n");
  const amount = total(trial);
  const standard = !custom && lines[0] === "Corner Cafe" && lines.length === 5 && amount;
  $("stamp").hidden = false;
  $("edition").textContent = label;
  $("items").hidden = !standard;
  $("farewell").hidden = !standard;
  $("output").hidden = Boolean(standard);
  if (standard) {
    $("coffee").textContent = lines[1].split(/ +/).pop();
    $("cake").textContent = lines[2].split(/ +/).pop();
    $("total").textContent = amount;
    $("farewell").textContent = lines[4];
  } else {
    $("output").textContent = trial.says || "No output";
  }
  print.classList.toggle("ok", trial.fine);
  $("stamp").textContent = trial.fine ? "Passed" : "Failed";
}

// Keep the current trial reader intact until the next search actually
// begins. A different selection gives the same indices different names.
function setAside() {
  const visible = ["bill-pair", "inspect-all", "live-again", "trial-room", "counter", "feed"]
    .map($).filter((field) => !field.hidden);
  const prompt = ["cafe-source", "question", "challenge"].map((id) => [$(id), [...$(id).childNodes]]);
  for (const field of visible) field.hidden = true;
  return () => {
    for (const field of visible) field.hidden = false;
    for (const [field, content] of prompt) field.replaceChildren(...content);
  };
}

function feed() {
  print.classList.remove("printing");
  void print.offsetWidth;
  print.classList.add("printing");
  sound("paper");
}

export class Search {
  constructor(ask, cancel, watch, recordingsOnly) {
    this.ask = ask;
    this.rows = [];
    this.recordingsOnly = recordingsOnly;
    if (recordingsOnly) {
      $("availability").textContent = "This copy plays a recorded search. Open the live demo to try your own changes.";
      $("customise").querySelector("span").textContent = "See changes";
      $("edits").querySelector("h3").textContent = "The ten changes";
      $("edits").querySelector("p").textContent = "Each trial tests a selection of these changes in order.";
      $("reset").hidden = $("own").hidden = $("test-edits").hidden = true;
      $("live-again").textContent = "Open live demo";
    }
    this.initial = $("availability").textContent;
    this.trials = [];
    $("find").onclick = () => this.changes ? this.start() : this.loadChanges();
    $("give-up").onclick = cancel;
    $("live-again").onclick = () => {
      if (recordingsOnly) return location.assign("https://mulligan.boxd.sh/#why");
      cancel();
      this.start();
    };
    $("watch").onclick = watch;
    $("customise").onclick = () => {
      const opening = $("edits").hidden;
      $("edits").hidden = !opening;
      $("customise").setAttribute("aria-expanded", opening);
      if (opening) $("edits").scrollIntoView({ block: "nearest" });
    };
    $("own").onsubmit = (event) => {
      event.preventDefault();
      const command = $("command").value.trim();
      if (command && this.rows.length < limit && !this.busy && Array.from(command).length <= 300) {
        this.add({ says: command, runs: command }, true);
        $("command").value = "";
        this.enable();
      }
    };
    $("test-edits").onclick = () => this.start();
    $("reset").onclick = () => this.show(this.changes);
    $("reveal").onclick = () => {
      const visible = $("steps").classList.toggle("commands");
      $("reveal").textContent = visible ? "Hide commands" : "Show commands";
    };
    $("choose").oninput = () => this.inspect(Number($("choose").value) - 1);
    $("inspect-all").onclick = () => {
      $("finding").focus({ preventScroll: true });
      $("trial-room").scrollIntoView();
    };
    this.switches = [[$("new-prices"), prices], [$("german"), format]];
    for (const [button, step] of this.switches) {
      button.onclick = () => this.inspect(flip(this.trials, this.trials[this.at].kept, step), true);
    }
    $("prev").onclick = () => this.inspect(this.at - 1);
    $("after").onclick = () => this.inspect(this.at + 1);
    $("feed").onclick = () => {
      if (!this.trials.length) this.sample(!this.wrong);
      else this.inspect((this.at + 1) % this.trials.length, true);
    };
    $("regular").onclick = () => this.sample(false);
    $("wrong").onclick = () => this.sample(true);
    $("counter").hidden = true;
    this.loadChanges();
    this.samples();
  }

  async loadChanges() {
    const find = $("find");
    const label = find.querySelector("span");
    const focused = find.matches(":focus-visible");
    find.disabled = true;
    find.setAttribute("aria-busy", "true");
    label.textContent = "Loading…";
    $("availability").textContent = this.initial;
    const list = await read("changes.json").catch(() => null);
    find.removeAttribute("aria-busy");
    if (validChanges(list)) {
      find.querySelector("use").setAttribute("href", "#arrow");
      this.show(list);
    } else {
      $("availability").textContent = "The ten changes didn’t load. Check your connection.";
      label.textContent = "Retry loading";
      find.disabled = false;
    }
    if (focused && document.activeElement === document.body) find.focus({ preventScroll: true });
  }

  async samples() {
    try {
      const record = await read("recorded/why.json");
      if (this.started) return;
      const trials = record.events.map(([, e]) => e).filter((e) => e.kind === "trial");
      this.baseline = trials[0];
      this.failure = trials.find((e) => e.kept.length === 10);
      if (!record.date || !this.failure || !this.baseline?.fine) throw new Error("Incomplete example");
      this.sampleDate = record.date;
      if (!this.pending) this.showSamples();
    } catch {
      if (!this.started) $("paper-source").textContent = "Example order";
    }
  }

  showSamples() {
    $("paper-source").textContent = `Recording · ${this.sampleDate}`;
    $("counter").hidden = false;
    this.sample(true, false);
  }

  sample(wrong, animate = true) {
    this.wrong = wrong;
    $("regular").setAttribute("aria-pressed", !wrong);
    $("wrong").setAttribute("aria-pressed", wrong);
    ticket(wrong ? this.failure : this.baseline, wrong ? "All 10 changes" : "At the mark", false);
    $("feed").disabled = false;
    if (animate) feed();
  }

  add(change, custom = false) {
    const row = node("label");
    const input = node("input");
    input.type = "checkbox";
    input.checked = true;
    input.onchange = () => this.enable();
    const text = node("span", change.says);
    row.append(input, text);
    if (!custom) text.append(node("code", change.runs));
    else text.className = "mono";
    $("steps").append(row);
    this.rows.push({ input, row, change, custom });
  }

  show(changes) {
    this.changes = changes;
    if (!this.started && !this.pending) $("availability").textContent = this.initial;
    this.rows = [];
    $("steps").replaceChildren($("steps").querySelector("legend"));
    changes.forEach((entry) => this.add(entry));
    $("command").value = "";
    this.enable();
  }

  enable() {
    // A visit starting or ending must leave the download button alone.
    if (!this.changes) return;
    const n = this.rows.filter(({ input }) => input.checked).length;
    const disabled = !n || this.busy;
    $("find").disabled = $("test-edits").disabled = disabled;
    $("test-edits").firstChild.nodeValue = n ? `Test ${n} ${n === 1 ? "change" : "changes"}` : "Choose a change";
    $("steps").disabled = $("reset").disabled = this.recordingsOnly || Boolean(this.busy);
    $("command").disabled = $("own").querySelector("button").disabled = this.busy || this.rows.length >= limit;
    $("customise").disabled = !this.rows.length || Boolean(this.busy);
    const label = $("find").querySelector("span");
    if (!n) label.textContent = "Choose a step";
    else if (!this.busy) label.textContent = this.started ? "Run again" : "Find the cause";
    else if (!this.pending && !this.active) label.textContent = "Machine busy";
  }

  lock(busy, source, ticket) {
    this.busy = busy;
    if (this.pending && !this.active) this.wait(source, ticket);
    this.enable();
  }

  start() {
    const chosen = this.rows.filter(({ input }) => input.checked);
    if (this.busy || this.pending || !chosen.length) return false;
    const used = chosen.map(({ change }) => change);
    const manual = chosen.some(({ custom }) => custom);
    const custom = manual || used.length !== this.changes.length;
    $("edits").hidden = true;
    $("customise").setAttribute("aria-expanded", "false");
    this.pending = { used, custom, manual, restore: setAside() };
    // Keep the feedback in view for visitors arriving from the edit list.
    // Once the run starts they can scroll and follow any trial themselves.
    const question = $("question");
    if (document.activeElement.matches(":focus-visible")) question.focus({ preventScroll: true });
    if (question.getBoundingClientRect().top < 0) question.scrollIntoView();
    const accepted = this.ask({ name: "why", steps: used.map(({ runs }) => runs), custom });
    if (!accepted) this.stop();
    return accepted;
  }

  wait(text, ticket = null) {
    const slip = $("queue-paper");
    if (ticket) {
      $("queue-position").textContent = "#" + ticket.place;
      $("queue-time").textContent = ticket.estimate;
      if (slip.hidden) {
        $("cafe-source").textContent = "Find the cause";
        $("setup").hidden = true;
        $("question").textContent = "In line.";
        $("challenge").textContent = "Your search starts as soon as a machine is free.";
        feed();
      }
    } else if (!slip.hidden) {
      $("question").textContent = "One moment.";
      $("challenge").textContent = question;
    }
    slip.hidden = !ticket;
    $("availability").textContent = ticket ? `${ticket.line}. ${ticket.estimate}.` : text;
    $("find").querySelector("span").textContent = ticket ? "Waiting…" : "Connecting…";
    $("give-up").hidden = false;
    $("watch").hidden = !ticket?.canWatch;
  }

  begin(date) {
    this.used = this.pending.used;
    this.custom = this.pending.custom;
    this.manual = this.pending.manual;
    this.pending = null;
    this.started = this.active = true;
    this.trials = [];
    this.date = date;
    $("question").classList.remove("answer");
    this.rows.forEach(({ row }) => row.classList.remove("cause"));
    const label = date ? `Recording · ${date}` : "Live · Your machine";
    $("cafe-source").textContent = $("trial-source").textContent = label;
    $("question").textContent = "Testing…";
    $("setup").hidden = true;
    $("challenge").textContent = "First, run the check 20 times at the clean mark. Then try the changes in smaller groups.";
    $("finding").textContent = "Starting from clean…";
    $("verdict").textContent = "";
    $("trials").replaceChildren();
    $("choose").value = 1;
    $("counter").hidden = $("compare").hidden = $("give-up").hidden = $("watch").hidden = true;
    $("queue-paper").hidden = true;
    $("feed").hidden = false;
    $("feed").disabled = true;
    $("edition").textContent = "Waiting for the first trial";
    $("items").hidden = $("output").hidden = $("farewell").hidden = $("stamp").hidden = true;
    $("paper-source").textContent = label;
    $("trial-room").hidden = true;
    $("availability").textContent = date ? "Playing the recorded search…" : "Rewinding between trials…";
    $("find").querySelector("span").textContent = "Testing…";
    feed();
  }

  trial(event) {
    this.trials.push(event);
    const n = this.trials.length;
    $("trial-room").hidden = false;
    $("trials").append(node("i", "", event.fine ? "pass" : "fail"));
    $("choose").max = n;
    $("finding").textContent = n <= 20 ? `Clean check ${n} / 20` : `Trial ${n}`;
    if (n === 21) $("challenge").textContent = "Try every change. Take some out and test again until removing any more makes the check pass.";
    $("find").querySelector("span").textContent = `Trial ${String(n).padStart(2, "0")}`;
    this.inspect(n - 1);
  }

  inspect(index, animate = false) {
    const event = this.trials[index];
    if (!event) return;
    this.at = index;
    const { kept, fine, took } = event;
    const number = index + 1;
    $("choose").value = number;
    $("trials").querySelector(".picked")?.classList.remove("picked");
    $("trials").children[index].classList.add("picked");
    $("prev").disabled = index === 0;
    $("after").disabled = number === this.trials.length;
    $("sequence").textContent = `${number} / ${this.trials.length}`;
    $("outcome").textContent = fine ? "Pass" : "Fail";
    $("duration").textContent = time(took);
    $("trial-total").textContent = this.manual ? "" : total(event) || "";
    $("tried").textContent = kept.length ? kept.map((i) => this.used[i].says).join(" · ") : "Clean mark · No changes";
    $("choose").setAttribute("aria-valuetext", `Trial ${number}, ${fine ? "passed" : "failed"}, ${kept.length} changes`);
    for (const example of $("examples").children) example.setAttribute("aria-pressed", Number(example.dataset.at) === index);
    const label = `Trial ${String(number).padStart(2, "0")} · ${kept.length} ${kept.length === 1 ? "step" : "steps"}`;
    if (!$("bill-pair").hidden) {
      for (const [button, step] of this.switches) {
        button.setAttribute("aria-checked", kept.includes(step));
      }
      $("picked-trial").textContent = label;
      $("picked-total").textContent = total(event) || "";
      $("picked-outcome").textContent = fine ? "Passed" : "Failed";
      $("picked-outcome").classList.toggle("pass", fine);
    }
    ticket(event, label, this.manual);
    if (animate) feed();
  }

  found(event) {
    this.active = false;
    const { title, why, verdict, cause, compare } = explanation(this.used, this.trials, event, !this.custom);
    $("question").textContent = title;
    $("question").classList.add("answer");
    $("challenge").textContent = why;
    $("finding").textContent = this.trials.length === 1 ? "One trial." : `${this.trials.length} trials, one mark.`;
    $("verdict").textContent = verdict || why;
    $("examples").replaceChildren();
    $("feed").disabled = !this.trials.length;
    $("availability").textContent = "";
    const n = this.trials.length;
    $("inspect-all").textContent = n === 1 ? "Inspect the trial ↓" : `Inspect all ${n} trials ↓`;
    $("inspect-all").hidden = !n;
    $("bill-pair").hidden = !compare;
    if (cause) {
      const picked = this.rows.filter(({ input }) => input.checked);
      cause.forEach((i) => picked[i].row.classList.add("cause"));
      $("compare").hidden = false;
      const add = (word, steps) => {
        const at = this.trials.findIndex((trial) => sameSteps(trial.kept, steps));
        if (at < 0) return;
        const button = node("button", word);
        button.dataset.at = at;
        button.onclick = () => this.inspect(at, true);
        $("examples").append(button);
      };
      add("Clean", []);
      if (compare) {
        add("Just the setting", [format]);
        add("Just the prices", [prices]);
      }
      add("Cause", cause);
      add("Remaining steps", this.trials.at(-1).kept);
      const index = this.trials.findIndex((trial) => sameSteps(trial.kept, cause));
      this.inspect(index, true);
    }
    if (this.date) this.complete();
    $("live-again").hidden = !this.date;
    if (!this.date) {
      $("cafe-source").textContent = $("trial-source").textContent = $("paper-source").textContent = "Your live run";
    }
  }

  complete() {
    this.active = false;
    this.enable();
  }

  stop(text) {
    if (this.active || this.pending) {
      $("queue-paper").hidden = true;
      $("setup").hidden = Boolean(this.started);
      $("availability").textContent = text || "Search cancelled. Try again when ready.";
      $("give-up").hidden = $("watch").hidden = true;
      if (this.pending) {
        this.pending.restore();
        this.pending = null;
        if (!this.started && this.sampleDate && $("counter").hidden) this.showSamples();
      } else {
        this.active = false;
        $("question").textContent = "Try again.";
        $("challenge").textContent = question;
        $("finding").textContent = "Search interrupted.";
        $("live-again").hidden = !text || !this.recordingsOnly;
        if (!this.trials.length) $("edition").textContent = "No result";
        if (!this.date) {
          $("cafe-source").textContent = $("trial-source").textContent = $("paper-source").textContent = "Interrupted live run";
        }
      }
    } else if (!this.started && this.rows.length) $("availability").textContent = this.initial;
    this.busy = false;
    this.enable();
  }
}
