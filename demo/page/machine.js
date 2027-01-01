import { $, still } from "./ui.js";

// Each view is the same 3D assembly, rendered from a fixed camera. Load both
// endpoints first. Intermediate frames can arrive in any order, or not at all.
const last = 36;
const sheets = [
  [3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, "pressed"],
  [1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34],
  [2, 5, 8, 11, 14, 17, 20, 23, 26, 29, 32, 35],
];
const constrained = () => navigator.connection?.saveData || /2g/.test(navigator.connection?.effectiveType);
const spare = () => navigator.deviceMemory <= 4 || matchMedia("(max-width: 700px)").matches;

// Match the five-row pixels on the face. The # sign is two dots wider.
const glyphs = {
  "#": "01010/11111/01010/11111/01010",
  0: "111/101/101/101/111",
  1: "010/110/010/010/111",
  2: "111/001/111/100/111",
  3: "111/001/111/001/111",
  4: "101/101/111/001/001",
  5: "111/100/111/001/111",
  6: "111/100/111/101/111",
  7: "111/001/010/010/010",
  8: "111/101/111/101/111",
  9: "111/101/111/001/111",
};

export class Machine {
  constructor() {
    this.stage = $("device");
    this.canvas = $("flight");
    this.ctx = this.canvas.getContext("2d");
    this.images = new Map([[0, $("whole")]]);
    this.position = this.target = 0;
    this.loading = new Set();
    this.display = $("face");
    this.draw(0);
    // A direct link from the README might never show the computer.
    // Wait for both the poster and a view of the stage before downloading
    // the animation. A deliberate press still calls prepare immediately.
    const visible = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      visible.disconnect();
      this.prepare(false);
    });
    const poster = $("whole");
    const prepare = () => {
      this.stage.classList.toggle("no-photo", poster.naturalWidth === 0);
      visible.observe(this.stage);
    };
    if (poster.complete) prepare();
    poster.addEventListener("load", prepare);
    poster.addEventListener("error", prepare);
    still.addEventListener("change", () => this.go(this.target));
    this.gaze();
  }

  showPlace(place) {
    const digits = `#${place}`;
    const width = 1 + 4 * digits.length;
    let x = 0, path = "";
    for (const digit of digits) {
      const rows = glyphs[digit].split("/");
      rows.forEach((row, y) => {
        for (let i = 0; i < row.length; i++) {
          if (row[i] === "1") path += `M${x + i} ${y}h1v1h-1Z`;
        }
      });
      x += rows[0].length + 1;
    }
    const scale = Math.min(1.38, 17 / width);
    $("queue-digits").setAttribute("transform", `translate(6.5 5) scale(${scale}) translate(${-width / 2} -2.5)`);
    $("queue-digits").setAttribute("d", path);
  }

  async fetch(n) {
    if (this.loading.has(n) || !this.ctx) return;
    this.loading.add(n);
    const photo = new Image();
    photo.decoding = "async";
    photo.fetchPriority = typeof n === "number" && n < last ? "low" : "auto";
    if (n === "print") photo.src = "studio/36-print.webp";
    else if (n === last) photo.src = spare() ? "studio/36-small.webp" : "studio/36.webp";
    else photo.src = n === 0 && spare() ? "studio/travel-small.webp" : `studio/travel-${n + 1}.webp`;
    try {
      await photo.decode();
      if (n === last || n === "print") {
        // Never replace a finished photograph with the smaller print.
        if (n === "print" && this.images.has(last)) return;
        this.images.set(last, { photo, x: 0, y: 0, w: photo.width, h: photo.height });
        if (this.drawn === last) this.drawn = null;
      } else {
        const w = photo.width / 3, h = photo.height / 4;
        sheets[n].forEach((frame, index) => {
          this.images.set(frame, { photo, x: index % 3 * w, y: Math.floor(index / 3) * h, w, h });
        });
      }
      if (this.position > 0) this.draw(this.position);
    } catch {
      this.loading.delete(n);
    }
  }

  // One sheet covers the whole journey. The others fill in the gaps
  // on larger screens, after the visitor reaches for a control.
  prepare(interactive = true) {
    this.fetch("print");
    if (constrained()) return;
    this.fetch(last);
    if (still.matches) return;
    this.fetch(0);
    if (interactive && !spare()) {
      this.fetch(1);
      this.fetch(2);
    }
  }

  draw(progress) {
    this.position = progress;
    const goal = progress * last;
    let number = 0;
    for (const n of this.images.keys()) {
      if (n !== "pressed" && Math.abs(n - goal) < Math.abs(number - goal)) number = n;
    }
    if (progress === 1 && this.down && this.images.has("pressed")) number = "pressed";
    // The key stays under the same finger as the case opens around it.
    const fraction = number === "pressed" ? 1 : number / last;
    this.stage.style.setProperty("--split", fraction);
    this.stage.classList.toggle("struck", this.target === 1 && number === 0);
    if (this.drawn === number) return;
    this.drawn = number;
    const whole = number === 0;
    this.stage.classList.toggle("apart", !whole);
    if (!whole) {
      const { photo, x, y, w, h } = this.images.get(number);
      if (this.canvas.width !== w) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
      this.ctx.globalCompositeOperation = "copy";
      this.ctx.drawImage(photo, x, y, w, h, 0, 0, w, h);
    }
    if (number === last || whole) this.stage.classList.remove("moving");
  }

  go(end) {
    if (end) this.prepare();
    this.target = end;
    this.down = false;
    this.stage.classList.remove("depressed");
    cancelAnimationFrame(this.motion);
    const from = this.position;
    if (from === end || still.matches || constrained() || this.images.size < 3) return this.draw(end);
    const duration = (end ? 800 : 390) * Math.abs(end - from);
    this.stage.classList.add("moving");
    const start = performance.now();
    const step = (now) => {
      const t = Math.min(1, Math.max(0, (now - start) / duration));
      // The pieces leave the keyboard fastest and coast to a stop.
      const u = end ? 1 - (1 - t) ** 2.6 : t * t * (3 - 2 * t);
      this.draw(from + (end - from) * u);
      if (t < 1) this.motion = requestAnimationFrame(step);
      else this.stage.classList.remove("moving");
    };
    this.motion = requestAnimationFrame(step);
  }

  press() {
    this.down = true;
    this.stage.classList.add("depressed");
    this.draw(this.position);
  }

  tap() {
    clearTimeout(this.release);
    this.stage.classList.add("depressed");
    this.release = setTimeout(() => this.stage.classList.remove("depressed"), 190);
  }

  gaze() {
    const face = this.display;
    const track = (e) => {
      if (still.matches || this.position > 0 || e.pointerType !== "mouse") return;
      const box = face.getBoundingClientRect();
      if (box.bottom < 0) return;
      const shift = (d) => Math.max(-1, Math.min(1, d));
      const x = shift((e.clientX - box.left - box.width / 2) / 300);
      const y = shift((e.clientY - box.top - box.height / 2) / 280);
      $("eyes").style.transform = `translate(${x * 0.82}px, ${y * 0.6}px)`;
    };
    $("studio").addEventListener("pointermove", track);
    $("studio").addEventListener("pointerleave", () => $("eyes").style.removeProperty("transform"));
  }
}
