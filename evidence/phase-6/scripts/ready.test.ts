import { expect, test } from "bun:test";
import { VirtaxError } from "virtax";
import { ready } from "./ready.js";

const unavailable = new VirtaxError({
  class: "unavailable", code: "unreachable", machine: "mch_test", message: "starting",
});

test("only unreachable is repeated", async () => {
  let calls = 0;
  await ready(async () => {
    if (++calls <= 2) throw unavailable;
    return "same";
  }, "same");
  expect(calls).toBe(3);
});

test("wrong boot ID and other errors stop immediately", async () => {
  let calls = 0;
  await expect(ready(async () => { calls++; return "different"; }, "same")).rejects.toThrow("changed");
  const refused = new VirtaxError({ class: "invalid", code: "refused", message: "refused" });
  for (const error of [refused, new Error("unreachable")]) {
    await expect(ready(async () => { calls++; throw error; }, "same")).rejects.toBe(error);
  }
  expect(calls).toBe(3);
});

test("the deadline cancels a hung call and bounds repeated unavailability", async () => {
  let signal: AbortSignal | undefined;
  await expect(ready(s => {
    signal = s;
    return new Promise<string>(() => {});
  }, "same", 40)).rejects.toThrow("deadline");
  expect(signal?.aborted).toBe(true);
  let tries = 0;
  await expect(ready(async () => { tries++; throw unavailable; }, "same", 40)).rejects.toThrow("deadline");
  expect(tries).toBe(1);
});
