// Every file of the machine as one square, grouped by folder. The squares
// change only when the program inside the machine reports a change.

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const still = matchMedia("(prefers-reduced-motion: reduce)");

/** Folders to draw as one block: deep where there are many files. */
function blocks(files) {
  const found = new Map();
  files.forEach((path, number) => {
    const parts = path.split("/").slice(1, -1);
    const deep = path.startsWith("/usr/local/lib/python") ? 5 : 3;
    const name = "/" + parts.slice(0, deep).join("/");
    if (!found.has(name)) found.set(name, []);
    found.get(name).push(number);
  });
  // Small folders join their parent, or they would be specks.
  for (const [name, inside] of [...found].sort((a, b) => b[0].length - a[0].length)) {
    if (inside.length >= 20 || name === "/") continue;
    const parent = name.slice(0, name.lastIndexOf("/")) || "/";
    found.set(parent, [...(found.get(parent) ?? []), ...inside]);
    found.delete(name);
  }
  return [...found].map(([name, inside]) => ({ name, inside })).sort((a, b) => b.inside.length - a.inside.length);
}

/** Squarified treemap: cut the longer side, keep the pieces near square. */
function lay(items, x, y, w, h, place) {
  if (!items.length) return;
  if (items.length === 1) return place(items[0], x, y, w, h);
  const total = items.reduce((sum, item) => sum + item.weight, 0);
  let half = 0, cut = 0;
  while (cut < items.length - 1 && (cut === 0 || half + items[cut].weight / 2 < total / 2)) half += items[cut++].weight;
  const share = half / total;
  if (w >= h) {
    lay(items.slice(0, cut), x, y, w * share, h, place);
    lay(items.slice(cut), x + w * share, y, w * (1 - share), h, place);
  } else {
    lay(items.slice(0, cut), x, y, w, h * share, place);
    lay(items.slice(cut), x, y + h * share, w, h * (1 - share), place);
  }
}

export class Plan {
  constructor(canvas, label) {
    this.canvas = canvas;
    this.label = label;
    this.draw = canvas.getContext("2d");
    this.files = [];
    this.state = new Uint8Array(0); // 0 there, 1 gone, 2 changed
    this.since = new Float64Array(0);
    this.spots = [];
    this.fresh = [];
    this.asleep = true;
    new ResizeObserver(() => this.lay()).observe(canvas);
    canvas.addEventListener("pointermove", (event) => this.point(event));
    canvas.addEventListener("pointerdown", (event) => this.point(event));
    canvas.addEventListener("pointerleave", () => (label.textContent = ""));
  }

  // The first report gives the number of watched files. Its deltas may
  // arrive before the HTTP request for their names finishes.
  expect(size) {
    if (!Number.isSafeInteger(size) || size < 0 || size > 100000) return;
    if (this.state.length === size) return;
    this.state = new Uint8Array(size);
    this.since = new Float64Array(size).fill(-1e9);
    if (size !== this.files.length) this.files = [];
  }

  show(files) {
    this.expect(files.length);
    this.files = files;
    this.lay();
  }

  lay() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!this.draw || !w || !h || !this.files.length) return;
    const scale = devicePixelRatio || 1;
    this.canvas.width = w * scale;
    this.canvas.height = h * scale;
    this.draw.setTransform(scale, 0, 0, scale, 0, 0);
    this.spots = new Array(this.files.length);
    this.names = [];
    const items = blocks(this.files).map((one) => ({ ...one, weight: one.inside.length + 14 }));
    lay(items, 8, 8, w - 16, h - 16, (one, x, y, bw, bh) => {
      const top = bh > 48 && bw > 40 ? 17 : 1, pad = top === 1 ? 1 : 5;
      const iw = Math.max(1, bw - pad * 2), ih = Math.max(1, bh - pad - top);
      let step = Math.min(14, Math.sqrt((iw * ih) / one.inside.length));
      while (step > 0.75 && Math.floor(iw / step) * Math.floor(ih / step) < one.inside.length) step -= 0.1;
      const across = Math.max(1, Math.floor(iw / step));
      const side = Math.max(1, step - Math.max(1, step * 0.18));
      one.inside.forEach((number, i) => {
        this.spots[number] = [x + pad + (i % across) * step, y + top + Math.floor(i / across) * step, side];
      });
      if (top > 1) this.names.push({ text: one.name, x: x + pad, y: y + 12, room: iw });
    });
    this.wake();
  }

  report({ gone = [], changed = [], same = [], names }) {
    const now = performance.now();
    for (const [list, state] of [[gone, 1], [changed, 2], [same, 0]]) {
      list.forEach((n) => {
        this.state[n] = state;
        this.since[n] = now;
      });
    }
    if (names) this.fresh = names;
    if (gone.length || changed.length || same.length) this.wake();
  }

  /** The machine is at its mark again. */
  back() {
    this.state.fill(0);
    this.since.fill(-1e9);
    this.fresh = [];
    this.silent = false;
    this.wake();
  }

  gone() {
    return this.state.reduce((sum, one) => sum + (one === 1), 0);
  }

  hush(silent) {
    if (this.silent === silent) return;
    this.silent = silent;
    this.wake();
  }

  wake() {
    if (!this.draw || !this.asleep || !this.canvas.clientWidth) return;
    this.asleep = false;
    requestAnimationFrame((now) => this.paint(now));
  }

  paint(now) {
    const { draw, canvas } = this;
    const colors = Object.fromEntries(
      ["cell", "cell-gone", "cell-hit", "cell-changed", "soft", "ground"].map((n) => [n, css("--" + n)]),
    );
    draw.globalAlpha = 1;
    draw.fillStyle = colors.ground;
    draw.fillRect(0, 0, canvas.clientWidth, canvas.clientHeight);
    let moving = false;
    const glow = still.matches ? 0 : 520;
    const dim = this.silent ? 0.35 : 1;
    this.spots.forEach(([x, y, side], n) => {
      const age = now - this.since[n];
      let color = colors.cell, alpha = 1, grow = 0;
      if (this.state[n] === 1) {
        color = colors["cell-gone"];
        alpha = 1;
        if (age < glow) {
          moving = true;
          color = colors["cell-hit"];
          alpha = 1 - age / glow;
          grow = side * 0.45 * (age / glow);
        }
      } else if (this.state[n] === 2) color = colors["cell-changed"];
      draw.globalAlpha = Math.max(alpha, 0.05) * dim;
      draw.fillStyle = color;
      draw.fillRect(x - grow, y - grow, side + grow * 2, side + grow * 2);
    });
    draw.globalAlpha = dim;
    draw.fillStyle = colors.soft;
    draw.font = "13px " + css("--code");
    for (const { text, x, y, room } of this.names ?? []) {
      let word = text, cut = 0;
      while (cut < text.length && draw.measureText(word).width > room) word = "…" + text.slice(++cut);
      if (word.length > 3) draw.fillText(word, x, y);
    }
    this.asleep = !moving;
    if (moving) requestAnimationFrame((next) => this.paint(next));
  }

  point(event) {
    const box = this.canvas.getBoundingClientRect();
    const x = event.clientX - box.left, y = event.clientY - box.top;
    const n = this.spots.findIndex((s) => s && x >= s[0] - 1 && x <= s[0] + s[2] + 1 && y >= s[1] - 1 && y <= s[1] + s[2] + 1);
    this.label.textContent = n < 0 ? "" : this.files[n] + ["", "  gone", "  changed"][this.state[n]];
  }
}
