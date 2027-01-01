import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, test } from "node:test";
import { dots, Print } from "../page/files.js";

const read = (name) => JSON.parse(readFileSync(new URL(`../page/recorded/${name}.json`, import.meta.url)));
const paths = read("files");

// Observe geometry and reports without a display or a real-time clock.
globalThis.matchMedia = () => ({ matches: true });
globalThis.ResizeObserver = class { observe() {} };
globalThis.devicePixelRatio = 1;
globalThis.requestAnimationFrame = () => {};
const { Plan } = await import("../page/map.js");
after(() => {
  for (const name of ["matchMedia", "ResizeObserver", "devicePixelRatio", "requestAnimationFrame"]) delete globalThis[name];
});

function plan(clientWidth, clientHeight) {
  const canvas = {
    clientWidth, clientHeight,
    getContext: () => ({ setTransform() {} }),
    addEventListener() {},
    getBoundingClientRect: () => ({ left: 0, top: 0 }),
  };
  return new Plan(canvas, {});
}

test("watch reports can arrive before the list of paths", () => {
  const map = plan(0, 0);
  map.expect(paths.length);
  map.report({ gone: [1, 2], changed: [8], names: ["/shop/note"] });
  map.show(paths);
  assert.equal(map.gone(), 2);
  assert.equal(map.state[8], 2);
  map.report({ same: [1] });
  assert.equal(map.gone(), 1);
  map.back();
  assert.equal(map.gone(), 0);
  assert.equal(map.state[8], 0);
  assert.deepEqual(map.fresh, []);
});

test("each cell centre selects its own path, including on a phone", () => {
  for (const [w, h] of [[280, 98], [276, 174], [336, 326], [841, 438]]) {
    const map = plan(w, h);
    map.show(paths);
    assert.equal(map.spots.length, paths.length);
    map.spots.forEach(([x, y, side], n) => {
      assert.ok(x >= 0 && x + side <= w && y >= 0 && y + side <= h);
      map.point({ clientX: x + side / 2, clientY: y + side / 2 });
      assert.equal(map.label.textContent, paths[n], `${w} × ${h}, cell ${n}`);
    });
  }
});

test("one distinct spot per watched file in both halves of the rewind mark", () => {
  for (const n of [0, 1, 12, 18, 31, paths.length, paths.length + 1]) {
    const places = dots(n);
    assert.equal(places.length, n);
    assert.ok(places.every(({ x, y }) => x > 0 && x < 2 && y > 0 && y < 1));
    assert.equal(new Set(places.map(({ x, y }) => `${x}-${y}`)).size, n);
  }
});

test("the script-free print puts every file in the same place", () => {
  const svg = readFileSync(new URL("../page/studio/files.svg", import.meta.url), "utf8");
  const [, width, height] = svg.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/);
  const [, shift] = svg.match(/<use href="#half" x="([\d.]+)"/);
  assert.match(svg, /stroke-dasharray="\.01 \.99"/);
  const places = dots(paths.length);
  let n = 0;
  for (const offset of [0, Number(shift)]) {
    for (const [, x, y, length] of svg.matchAll(/M([\d.]+) (\d+)v([\d.]+)/g)) {
      for (let row = 0; row < Number(length); row++) {
        const point = places[n++];
        assert.ok(Math.abs(Number(x) + offset - point.x * width / 2) < .002);
        assert.ok(Math.abs(Number(y) + row - point.y * height) < .002);
      }
    }
  }
  assert.equal(n, paths.length);
});

test("the print loses precisely the dots reported in the recorded deletion", () => {
  const map = plan(0, 0);
  map.show(paths);
  let shown;
  const print = new Print({
    getContext: () => ({
      clearRect() { shown = 0; },
      beginPath() {}, moveTo() {}, arc() { shown++; }, fill() {},
    }),
  });
  assert.equal(shown, paths.length, "opening artwork reflects the recorded file count");
  assert.equal(map.gone(), 0);
  for (const [, e] of read("delete").events) {
    if (e.kind === "press") break;
    if (e.kind === "look") map.report(e);
  }
  print.paint(map.state);
  assert.equal(shown, 7);
  map.back();
  print.paint(map.state);
  assert.equal(shown, paths.length);
});
