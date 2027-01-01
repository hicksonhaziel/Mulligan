import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, test } from "node:test";
import { queueTicket } from "../page/visit.js";

const json = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const changes = json("../shop/changes.json");
const record = json("../page/recorded/why.json");
const trials = record.events.map(([, e]) => e).filter((e) => e.kind === "trial");

// Only the fields used by the printer, controls and trial reader.
// No socket, timers or network in these transitions.
const fields = new Map();
function field(name) {
  if (!fields.has(name)) fields.set(name, {
    hidden: false, textContent: "", children: [], firstChild: {},
    get childNodes() { return [this.textContent]; },
    replaceChildren(text) { this.textContent = text; this.children = []; },
    querySelector() { return field(name + "-child"); },
    setAttribute() {},
    getBoundingClientRect() { return { top: 0 }; },
    classList: { add() {}, remove() {}, toggle() {} },
  });
  return fields.get(name);
}
globalThis.document = { getElementById: field, activeElement: { matches: () => false } };
globalThis.matchMedia = () => ({ matches: false });
const { Search } = await import("../page/why.js");
after(() => {
  delete globalThis.document;
  delete globalThis.matchMedia;
});

function enqueue(first = false) {
  fields.clear();
  const search = Object.create(Search.prototype);
  const rows = changes.map((change, i) => ({ change, input: { checked: i !== 2 }, row: field("row-" + i) }));
  Object.assign(search, {
    rows, changes, started: !first,
    ask(action) {
      assert.equal(action.steps.length, 9);
      const ticket = queueTicket({ place: 2, seconds: 80 }, action);
      assert.equal(ticket.canWatch, false);
      search.lock(true, ticket.line, ticket);
      return true;
    },
  });
  field("queue-paper").hidden = field("counter").hidden = true;
  field("trial-room").hidden = field("bill-pair").hidden = first;
  if (!first) {
    Object.assign(search, { date: record.date, trials, used: changes });
    field("trials").children = trials.map((_, i) => field("trial-" + i));
    field("question").textContent = "Two changes. One dot.";
    field("trial-source").textContent = field("cafe-source").textContent = "Recording · " + record.date;
  }
  search.start();
  return search;
}

test("a queued edit and its cancellation never relabel an earlier receipt", () => {
  const search = enqueue();
  assert.equal(field("trial-room").hidden, true);
  assert.equal(field("queue-paper").hidden, false);
  search.stop();
  assert.equal(field("trial-room").hidden, false);
  assert.equal(field("bill-pair").hidden, false);
  assert.equal(field("question").textContent, "Two changes. One dot.");
  assert.equal(field("cafe-source").textContent, "Recording · " + record.date);
  search.switches = [];
  search.inspect(34);
  assert.equal(field("tried").textContent, "Write numbers the German way");
  assert.equal(field("trial-total").textContent, "8,00");
  search.inspect(45);
  assert.match(field("tried").textContent, /Tidy the temporary folder/);
});

test("only an admitted search binds the new steps and clears the old paper", () => {
  const search = enqueue();
  assert.deepEqual(search.used, changes);
  search.lock(true, "Waiting for Linux…");
  search.begin(null);
  assert.equal(field("queue-paper").hidden, true);
  assert.equal(search.used.length, 9);
  assert.equal(search.used[2].says, "Empty the old log");
  assert.equal(search.trials.length, 0);
  assert.equal(field("trial-room").hidden, true);
  assert.equal(field("stamp").hidden, true);
  search.stop("The connection closed.");
  assert.equal(field("availability").textContent, "The connection closed.");
  assert.equal(field("edition").textContent, "No result");
});

test("a late sample waits for the ticket to leave the printer", async (t) => {
  const search = enqueue(true);
  const get = globalThis.fetch;
  t.after(() => { globalThis.fetch = get; });
  globalThis.fetch = async () => ({ ok: true, json: async () => record });
  await search.samples();
  assert.equal(field("counter").hidden, true);
  search.stop();
  assert.equal(field("counter").hidden, false);
  assert.equal(field("paper-source").textContent, "Recording · " + record.date);
  assert.equal(field("edition").textContent, "All 10 changes");
  assert.equal(field("total").textContent, "6.000,00");
});
