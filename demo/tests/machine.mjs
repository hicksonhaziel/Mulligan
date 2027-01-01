import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { after, test } from "node:test";

// Control the order in which the browser decodes a still or a sheet.
// The large still may finish before or after its small print.
const motion = { matches: false, addEventListener() {} };
let small, observe, loads;
globalThis.matchMedia = (query) => query.includes("reduce") ? motion : { matches: small };
globalThis.IntersectionObserver = class {
  constructor(fn) { observe = (visible) => fn([{ isIntersecting: visible }]); }
  disconnect() {}
  observe() {}
};
globalThis.Image = class {
  decode() {
    const { promise, resolve, reject } = Promise.withResolvers();
    loads.set(this.src, { resolve, reject });
    return promise;
  }
};
const { Machine } = await import("../page/machine.js");

function page({ phone, reduce, connection } = {}) {
  const frames = [];
  const stage = {
    classList: { toggle() {}, remove() {} },
    style: { setProperty() {} },
  };
  const elements = {
    "queue-digits": { setAttribute(name, value) { this[name] = value; } },
    whole: { complete: true, naturalWidth: 1200, addEventListener() {} },
    flight: { getContext: () => ({ drawImage: (img) => frames.push(img.src) }) },
    studio: { addEventListener() {} },
    device: stage,
  };
  small = phone;
  motion.matches = reduce;
  Object.defineProperty(navigator, "connection", { value: connection, configurable: true });
  globalThis.document = { getElementById: (id) => elements[id] };
  loads = new Map();
  const machine = new Machine();
  return { machine, frames, digits: elements["queue-digits"] };
}

after(() => {
  for (const key of ["matchMedia", "IntersectionObserver", "Image", "document"]) delete globalThis[key];
  delete navigator.connection;
});

const print = "studio/36-print.webp";
const photo = "studio/36.webp";

test("a direct link loads no animation until the machine is in view", () => {
  const { machine } = page();
  observe(false);
  assert.equal(loads.size, 0);
  observe(true);
  assert.deepEqual([...loads.keys()], [print, photo, "studio/travel-1.webp"]);
  machine.prepare();
  assert.deepEqual([...loads.keys()].slice(3), ["studio/travel-2.webp", "studio/travel-3.webp"]);
});

test("a phone requests only one small sheet, even on a second press", () => {
  const { machine } = page({ phone: true });
  machine.prepare();
  machine.prepare();
  assert.deepEqual([...loads.keys()], [print, "studio/36-small.webp", "studio/travel-small.webp"]);
  for (const path of loads.keys()) assert.ok(existsSync(new URL("../page/" + path, import.meta.url)));
});

test("with data saving the print still shows the break, even after a fast press", async () => {
  for (const connection of [{ saveData: true }, { effectiveType: "slow-2g" }]) {
    const { machine, frames } = page({ connection });
    machine.prepare();
    assert.deepEqual([...loads.keys()], [print]);
    machine.draw(1);
    loads.get(print).resolve();
    await Promise.resolve();
    assert.deepEqual(frames, [print]);
  }
});

test("reduced motion uses stills, the large one always wins in either order", async () => {
  for (const order of [[print, photo], [photo, print]]) {
    const { machine, frames } = page({ reduce: true });
    observe(true);
    assert.deepEqual([...loads.keys()], [print, photo]);
    machine.draw(1);
    for (const src of order) {
      loads.get(src).resolve();
      await Promise.resolve();
    }
    assert.deepEqual(frames, order[0] === print ? [print, photo] : [photo]);
  }
});

test("each of the two hundred places has a distinct display on the glass", () => {
  const { machine, digits } = page();
  const pictures = new Set();
  for (let place = 1; place <= 200; place++) {
    machine.showPlace(place);
    assert.match(digits.d, /^(M\d+ \dh1v1h-1Z)+$/);
    pictures.add(digits.d);
  }
  assert.equal(pictures.size, 200);
});
