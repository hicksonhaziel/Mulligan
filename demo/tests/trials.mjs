import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { explanation, flip, total, validChanges } from "../page/trials.js";

const read = (name) => JSON.parse(readFileSync(new URL(name, import.meta.url)));
const used = read("../shop/changes.json");
const { events } = read("../page/recorded/why.json");
const trials = events.map(([, event]) => event).filter((e) => e.kind === "trial");
const [, found] = events.at(-1);

test("the café needs all ten labelled commands before offering the search", () => {
  assert.ok(validChanges(used));
  for (const bad of [null, {}, [], used.slice(1), [...used, used[0]]]) {
    assert.equal(validChanges(bad), false);
  }
  const step = used[4];
  for (const row of [
    null, {}, { ...step, says: 2 }, { ...step, says: " " },
    { ...step, runs: {} }, { ...step, runs: "" }, { ...step, runs: "x".repeat(301) },
  ]) {
    const list = [...used];
    list[4] = row;
    assert.equal(validChanges(list), false);
  }
});

test("show the confirmations separately from the single remaining-steps trial", () => {
  assert.deepEqual(found.cause, [2, 7]);
  assert.equal(trials.length, 46);
  const { title, why, verdict, cause } = explanation(used, trials, found, true);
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
    assert.equal(explanation(used, trace, found, true).title, "Incomplete record");
  }
  assert.equal(explanation(used, trials, { ...found, without: false }, true).title, "Incomplete record");
  for (const reason of ["race or timing", "unstable confirmation"]) {
    assert.equal(explanation(used, trials, { reason }, true).title, "Unknown");
  }
});

test("custom steps use the submitted labels, even with the same indices", () => {
  const steps = used.map((_, i) => ({ says: "step " + i }));
  const { why, compare } = explanation(steps, trials, found, false);
  assert.ok(!compare);
  assert.equal(why, "step 2 → step 7");
  assert.equal(total({ says: "Done" }), undefined);
});

test("the two switches lead to four real trials and stay in sync with the graph", () => {
  const { compare } = explanation(used, trials, found, true);
  assert.ok(compare);
  for (const trial of trials) {
    for (const switchIndex of [2, 7]) {
      const at = flip(trials, trial.kept, switchIndex);
      const retained = [2, 7].filter((i) => (i === switchIndex) !== trial.kept.includes(i));
      assert.deepEqual(trials[at].kept, retained);
      assert.equal(trials[at].fine, retained.length !== 2);
    }
  }
  assert.equal(flip(trials, [2, 7], 2) + 1, 34);
  assert.equal(flip(trials, [2, 7], 7) + 1, 35);
  assert.equal(flip(trials, [7], 7) + 1, 1);
  assert.equal(flip(trials, [2], 7) + 1, 33);
});

test("no switch panel or claim about the individual changes without all four results", () => {
  const price = trials.find((t) => t.kept.join() === "7");
  for (const trace of [
    trials.filter((t) => t !== price),
    trials.map((t) => t === price ? { ...price, fine: false } : t),
    trials.map((t) => t === price ? { ...price, says: "timeout" } : t),
    trials.map((t, i) => i === 0 ? { ...t, fine: false } : t),
    [{ ...price, says: "Total 100.00" }, ...trials],
  ]) {
    const answer = explanation(used, trace, found, true);
    assert.ok(!answer.compare);
    assert.doesNotMatch(answer.why, /either|separately|on its own/i);
  }
});
