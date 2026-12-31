// The second half: many small changes, one wrong receipt, and the search for
// the change that did it. Each column is one real run on the visitor's machine.

const $ = (id) => document.getElementById(id);

export class Search {
  constructor(ask) {
    this.ask = ask; // sends the steps to the visitor's machine
    this.rows = [];
    $("find").addEventListener("click", () => this.start());
    $("own").addEventListener("submit", (event) => {
      event.preventDefault();
      const text = $("command").value.trim();
      if (!text || this.busy || this.rows.length >= 14) return;
      this.add({ says: text, runs: text }, true);
      $("command").value = "";
    });
  }

  show(changes) {
    for (const change of changes) this.add(change);
  }

  add({ says, runs }, own = false) {
    const row = document.createElement("li");
    const label = document.createElement("label");
    const box = Object.assign(document.createElement("input"), { type: "checkbox", checked: true });
    const text = document.createElement(own ? "code" : "span");
    text.textContent = says;
    label.title = runs;
    label.append(box, text);
    const runsHere = document.createElement("div");
    runsHere.className = "runs";
    if (!own) runsHere.append(Object.assign(document.createElement("code"), { textContent: runs }));
    row.append(label, runsHere);
    $("changes").append(row);
    this.rows.push({ row, box, runs, runsHere });
  }

  start() {
    this.used = this.rows.filter(({ box }) => box.checked);
    if (!this.used.length) return this.say("Choose at least one change first.");
    this.say("Getting the computer ready.");
    this.wait(true);
    this.ask(this.used.map(({ runs }) => runs));
  }

  wait(busy) {
    this.busy = busy;
    $("find").disabled = busy;
    for (const { box } of this.rows) box.disabled = busy;
  }

  say(text) {
    $("verdict").textContent = text;
  }

  searching() {
    this.count = 0;
    this.wait(true);
    for (const { row, runsHere } of this.rows) {
      row.className = "";
      runsHere.replaceChildren();
    }
    $("outcomes").replaceChildren();
    this.say("Trying the changes in different combinations.");
  }

  trial({ kept, fine, says, took }) {
    this.count += 1;
    const inside = new Set(kept);
    this.rows.forEach(({ runsHere }) => runsHere.append(document.createElement("i")));
    this.used.forEach(({ runsHere }, n) => {
      if (inside.has(n)) runsHere.lastChild.className = fine ? "in" : "in bad";
    });
    const mark = document.createElement("i");
    mark.className = fine ? "fine" : "bad";
    mark.title = `${kept.length} changes, receipt ${fine ? "right" : "wrong"}, ${Math.round(took)} ms`;
    $("outcomes").append(mark);
    this.print(says, fine);
    $("tries").textContent = `Run ${this.count}. ${kept.length} of ${this.used.length} changes made. ${Math.round(took)} ms.`;
  }

  print(text, fine) {
    $("receipt").textContent = text.trim() || "No receipt came out.";
    $("receipt").className = fine ? "" : "bad";
  }

  found({ reason, cause, without }) {
    this.wait(false);
    if (reason !== "reproduced")
      return this.say(
        {
          "not reproduced": "The receipt is right with these changes. Nothing to blame.",
          "fails alone": "The receipt is wrong without any change, so none of them is to blame.",
        }[reason] ?? "The receipt was right one time and wrong the next. We name nobody without proof.",
      );
    this.used.forEach(({ row }, n) => (row.className = cause.includes(n) ? "cause" : "cleared"));
    const who = cause.length === 1 ? "This one change broke it." : `These ${cause.length} changes broke it, together.`;
    const back = without ? " With all the others but not " + (cause.length === 1 ? "this one" : "these") + ", the receipt is right." : " But with all the others it is wrong too, so there is a second cause. Untick " + (cause.length === 1 ? "this one" : "these") + " and search again.";
    this.say(`${who} With only ${cause.length === 1 ? "it" : "them"}, the receipt was wrong 5 times of 5. Without, right 5 of 5.${back}`);
  }

  stop() {
    if (this.busy) this.say("The computer went back before the search ended. Press the button to try again.");
    this.wait(false);
  }
}
