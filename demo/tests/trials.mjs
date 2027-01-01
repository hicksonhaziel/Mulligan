import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { explanation, total } from "../page/trials.js";

const read = (name) => JSON.parse(readFileSync(new URL(name, import.meta.url)));
const used = read("../shop/changes.json");
const { events } = read("../page/recorded/why.json");
const trials = events.map(([, event]) => event).filter((e) => e.kind === "trial");
const [, found] = events.at(-1);

test("show the confirmations separately from the single remaining-steps trial", () => {
  assert.deepEqual(found.cause, [2, 7]);
  assert.equal(trials.length, 46);
  const [title, why, verdict, cause] = explanation(used, trials, found, true);
  assert.deepEqual(cause, [2, 7]);
  assert.match(title, /Two changes/);
  assert.match(why, /German/);
  assert.match(verdict, /other 8 together passed in a separate trial/);
  assert.equal(total(trials[0]), "8.00");
  assert.equal(total(trials[20]), "6.000,00");
  assert.equal(total(trials.find((t) => t.kept.join() === "7")), "6.00");
  assert.equal(total(trials.find((t) => t.kept.join() === "2")), "8,00");
  assert.deepEqual(trials.at(-1).kept, [0, 1, 3, 4, 5, 6, 8, 9]);
});

test("never infer an answer from an incomplete or contradictory sequence", () => {
  const broken = [...trials.slice(0, -4), ...trials.slice(-3)];
  for (const trace of [broken, [], trials.slice(0, -1)]) {
    assert.equal(explanation(used, trace, found, true)[0], "Incomplete record");
  }
  assert.equal(explanation(used, trials, { ...found, without: false }, true)[0], "Incomplete record");
  for (const reason of ["race or timing", "unstable confirmation"]) {
    assert.equal(explanation(used, trials, { reason }, true)[0], "Unknown");
  }
});

test("custom steps use the submitted labels, even with the same indices", () => {
  const steps = used.map((_, i) => ({ says: "step " + i }));
  const [, why] = explanation(steps, trials, found, false);
  assert.equal(why, "step 2 → step 7");
  assert.equal(total({ says: "Done" }), undefined);
});
