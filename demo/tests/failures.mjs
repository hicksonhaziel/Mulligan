import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

globalThis.matchMedia = () => ({ matches: false });
const { failures, punches } = await import("../page/shop.js");
delete globalThis.matchMedia;
const { shop, flag } = JSON.parse(readFileSync(new URL("../page/recorded/lab.json", import.meta.url)));

test("the recorded shop and discount flag both fail twice but only the prices match", () => {
  const tea = failures(shop);
  assert.equal(tea.same, true);
  assert.deepEqual(tea.pair.map((t) => t.line), [16, 16]);
  const other = failures(flag);
  assert.equal(other.same, false);
  assert.deepEqual(other.pair.map((t) => t.line), [122, 124]);
});

test("a full failure ID is required and the last digit counts", () => {
  for (const replay of [
    undefined, { result: "p", line: 16 }, { ...shop.replay, line: 0 },
    { ...shop.replay, line: 19 }, { ...shop.replay, result: shop.replay.result.slice(0, -1) },
    { ...shop.replay, result: "e" + shop.replay.result.slice(1) },
  ]) {
    assert.equal(failures({ after: shop.after, replay }), null);
  }
  const replay = { ...shop.replay, result: shop.replay.result.slice(0, -1) + "0" };
  assert.equal(failures({ after: shop.after, replay }).same, false);
});

test("reading all four rows of the punch card recovers the exact recorded IDs", () => {
  for (const { result } of [shop.after, shop.replay, flag.after, flag.replay]) {
    const columns = Array.from({ length: 64 }, () => ["0", "0", "0", "0"]);
    const dots = punches(result);
    for (const [, x, y] of dots.matchAll(/M(\d+) ([0-3])h\.01/g)) {
      assert.equal(columns[x][y], "0");
      columns[x][y] = "1";
    }
    const bits = columns.flat().join("");
    assert.equal("f" + BigInt("0b" + bits).toString(16).padStart(64, "0"), result);
  }
});
