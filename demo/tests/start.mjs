import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

// Run the small, dependency-free startup script with the clock stopped.
// Never dispatch a real command, even for a click remembered during load.
const source = readFileSync(new URL("../page/early.js", import.meta.url), "utf8");
function page(hash = "", type = "navigate", prints = []) {
  const clicks = [], events = {}, timers = new Map(), window = {};
  let layout;
  const fields = {
    notice: { hidden: true }, next: {}, message: {}, machine: { dataset: {} }, state: {},
    studio: { classList: { add() {}, remove() {} } },
    "cafe-offline": { hidden: true, querySelector: () => ({}) },
    proof: { closest: () => true, scrollIntoView: () => clicks.push("align") },
  };
  const listen = (name, fn) => {
    const earlier = events[name];
    events[name] = (event) => {
      earlier?.(event);
      fn(event);
    };
  };
  const document = {
    getElementById: (id) => fields[id],
    querySelectorAll: (selector) => selector.includes("img[data-print]") ? prints : [],
    addEventListener: listen,
  };
  runInNewContext(source, {
    document, window, location: { hash }, AbortController,
    setTimeout: (fn, delay) => { timers.set(delay, fn); return delay; },
    clearTimeout: (id) => timers.delete(id),
    addEventListener: listen,
    removeEventListener: (name) => delete events[name],
    performance: { getEntriesByType: () => [{ type }] },
    ResizeObserver: class {
      constructor(fn) { layout = fn; }
      observe() {}
      disconnect() { layout = undefined; }
    },
  });
  function press(name) {
    const button = { click: () => clicks.push(name) };
    events.click?.({ target: { closest: () => name ? button : null } });
  }
  return { document, events, fields, press, clicks, timers, ready: window.controlsReady, resize: () => layout?.() };
}

test("only the last control pressed during loading runs, and only once", () => {
  const view = page();
  view.press("terminal");
  view.press("delete");
  assert.deepEqual(view.clicks, []);
  view.ready();
  view.ready();
  view.events.DOMContentLoaded();
  assert.deepEqual(view.clicks, ["delete"]);
  assert.equal(view.fields.notice.hidden, true);
  assert.equal(view.timers.size, 0);
});

test("leaving, hiding the tab or clicking elsewhere cancels an early press", () => {
  for (const interrupt of ["pagehide", "visibilitychange", "other"]) {
    const view = page();
    view.press("delete");
    view.document.hidden = interrupt === "visibilitychange";
    if (interrupt === "other") view.press(null);
    else view.events[interrupt]();
    view.document.hidden = false;
    view.ready();
    assert.deepEqual(view.clicks, []);
  }
});

test("a timeout or missing module exposes recovery without firing a late command", () => {
  for (const fail of [view => view.timers.get(12000)(), view => view.events.DOMContentLoaded()]) {
    const view = page();
    view.press("delete");
    fail(view);
    assert.equal(view.fields.notice.hidden, false);
    assert.equal(view.fields["cafe-offline"].hidden, false);
    view.press("delete");
    view.ready();
    assert.equal(view.fields["cafe-offline"].hidden, true);
    assert.deepEqual(view.clicks, []);
  }
});

test("new links align through layout changes until the reader takes control", () => {
  for (const input of ["wheel", "touchstart", "pointerdown", "keydown", "hashchange", "pagehide"]) {
    const view = page("#proof");
    view.resize();
    view.resize();
    view.events[input]();
    view.resize();
    assert.deepEqual(view.clicks, ["align", "align"], input);
  }
  for (const type of ["back_forward", "reload"]) {
    const view = page("#proof", type);
    view.resize();
    assert.deepEqual(view.clicks, []);
  }
});

test("the ink print covers a late picture and substitutes for a missing one", () => {
  function photo(complete, naturalWidth) {
    const events = {};
    const drawing = new Set();
    return {
      complete, naturalWidth, src: "photo.webp", srcset: "photo.webp 900w", dataset: { print: "ink.webp" },
      events, drawing,
      addEventListener: (name, fn) => { events[name] = fn; },
      removeAttribute(name) { delete this[name]; },
      style: { removeProperty() { delete this.backgroundImage; } },
      classList: { add: (name) => drawing.add(name), remove: (name) => drawing.delete(name) },
    };
  }

  const ready = photo(true, 900), late = photo(false, 0);
  const absent = photo(true, 0), lost = photo(false, 0);
  page("", "navigate", [ready, late, absent, lost]);
  assert.equal(ready.src, "photo.webp");
  assert.equal(ready.drawing.size, 0);
  assert.equal(late.style.backgroundImage, 'url("ink.webp")');
  assert.ok(late.drawing.has("printing"));
  late.events.load();
  assert.equal(late.style.backgroundImage, undefined);
  assert.equal(late.drawing.size, 0);
  assert.equal(late.srcset, "photo.webp 900w");
  lost.events.error();
  lost.events.error();
  assert.ok(lost.drawing.has("paper-only"));
  for (const image of [absent, lost]) {
    assert.equal(image.src, "ink.webp");
    assert.equal(image.srcset, undefined);
  }
});
