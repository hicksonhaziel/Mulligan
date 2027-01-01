import assert from "node:assert/strict";
import { test } from "node:test";
import { caption, drawPoster, shareable } from "../page/slip.js";

const result = {
  incident: "3,023 files gone", answer: "71 ms", same: "Same boot", issue: "Live session · One rewind",
  boot: "test-id", command: "echo private", paths: ["/tmp/test"], text: "shell output",
};
const image = new Blob(["receipt"], { type: "image/png" });

test("the caption contains only the public result and the canonical address", () => {
  assert.equal(caption(result), "Mulligan · Live session · One rewind\n" +
    "3,023 files gone. Linux answered in 71 ms on the same boot.\n" +
    "Timed at the server. Break this computer. https://mulligan.boxd.sh/");
});

test("a recording names its date first and an unverified boot stays unverified", () => {
  for (const same of ["Boot ID unavailable", "Different boot"]) {
    const issue = "Recording · 31 December 2026";
    const text = caption({ ...result, same, issue });
    assert.equal(text.split("\n")[0], "Mulligan · " + issue);
    assert.ok(text.includes(same));
    assert.doesNotMatch(text, /same boot|live session/i);
  }
});

test("offer only a supported file and caption, never open the share sheet in advance", async () => {
  const browser = { share: assert.fail, canShare: () => true };
  const data = shareable(result, image, browser);
  assert.deepEqual(Object.keys(data).sort(), ["files", "text"]);
  assert.equal(data.text, caption(result));
  assert.equal(data.files.length, 1);
  const [file] = data.files;
  assert.equal(file.name, "mulligan-receipt.png");
  assert.equal(file.type, "image/png");
  assert.equal(await file.text(), await image.text());
});

test("keep the copy action when only text, only files, or neither can be shared", () => {
  for (const canShare of [undefined, () => false, ({ text }) => !!text, ({ text }) => !text,
    () => { throw new Error("Blocked"); }]) {
    assert.equal(shareable(result, image, { share: assert.fail, canShare }), null);
  }
  assert.equal(shareable(result, image, { canShare: () => true }), null);
});

test("the full face lands in the same place for every responsive poster", () => {
  let frame;
  const out = {
    canvas: { width: 144, height: 133 },
    fillRect() {}, drawImage: (...args) => { frame = args; },
  };
  assert.equal(drawPoster(out, { complete: false }), false);
  assert.equal(drawPoster(out, { complete: true, naturalWidth: 0 }), false);
  assert.equal(frame, undefined);
  for (const [naturalWidth, naturalHeight] of [[569, 486], [1229, 1050], [110, 94]]) {
    const image = { complete: true, naturalWidth, naturalHeight };
    assert.equal(drawPoster(out, image), true);
    // Crop in the output plate, never in the source file's raw pixels.
    assert.equal(frame.length, 5);
    const [source, x, y, w, h] = frame;
    assert.equal(source, image);
    assert.equal(Math.round(x + w * .501), 71);
    assert.equal(Math.round(y + h * .468), 54);
  }
});
