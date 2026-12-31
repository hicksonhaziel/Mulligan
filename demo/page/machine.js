// The computer in the studio. How far it is apart follows the real machine:
// the share of its files that are gone, or everything once its kernel is dead.
// Going back is the same pictures the other way round.

const still = matchMedia("(prefers-reduced-motion: reduce)");

const NARROW = 0.33; // the empty left part of the picture, cut on a phone

/** The CSS matrix that puts a w by h box on four corners, clockwise from the
 * top left. It is the usual projective map from the unit square. */
export function onto(w, h, [a, b, c, d]) {
  const dx1 = b[0] - c[0], dx2 = d[0] - c[0], dx3 = a[0] - b[0] + c[0] - d[0];
  const dy1 = b[1] - c[1], dy2 = d[1] - c[1], dy3 = a[1] - b[1] + c[1] - d[1];
  const det = dx1 * dy2 - dx2 * dy1;
  const g = (dx3 * dy2 - dx2 * dy3) / det, k = (dx1 * dy3 - dx3 * dy1) / det;
  const cells = [
    (b[0] - a[0] + g * b[0]) / w, (b[1] - a[1] + g * b[1]) / w, 0, g / w,
    (d[0] - a[0] + k * d[0]) / h, (d[1] - a[1] + k * d[1]) / h, 0, k / h,
    0, 0, 1, 0,
    a[0], a[1], 0, 1,
  ];
  return `matrix3d(${cells.map((n) => +n.toFixed(9)).join(",")})`;
}

export class Machine {
  constructor(stage) {
    this.canvas = stage.querySelector("canvas");
    this.screen = document.querySelector("#screen");
    this.button = stage.querySelector("button");
    this.at = 0;
    this.goal = 0;
    this.frames = [];
    new ResizeObserver(() => this.fit()).observe(stage);
  }

  /** `studio/frames.json` names the pictures. The corners of the screen and the
   * middle of the button are parts of the width and height. */
  async load() {
    this.plan = await (await fetch("studio/frames.json")).json();
    const picture = async ({ file, screen, button }) => {
      const image = new Image();
      image.src = "studio/" + file;
      await image.decode();
      return { image, screen, button };
    };
    this.frames[0] = await picture(this.plan.frames[0]);
    this.fit();
    const rest = await Promise.all(this.plan.frames.slice(1).map(picture));
    this.frames.push(...rest);
    // The button stays where it is, and goes down only on the wreck.
    this.pressed = await picture({ ...this.plan.frames.at(-1), ...this.plan.pressed });
    this.go(this.goal);
  }

  fit() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!w || !this.plan) return;
    const { width, height } = this.plan;
    const scale = devicePixelRatio || 1;
    this.canvas.width = w * scale;
    this.canvas.height = h * scale;
    // A wide stage is covered. A narrow one shows only the computer.
    if (w > 900) {
      this.zoom = Math.max(w / width, h / height);
      this.x = w - width * this.zoom;
      this.y = (h - height * this.zoom) * 0.6;
    } else {
      this.zoom = w / (width * (1 - NARROW));
      this.x = -width * NARROW * this.zoom;
      this.y = h - height * this.zoom;
    }
    this.draw();
  }

  draw(frame = this.frames[Math.round(this.at * (this.frames.length - 1))]) {
    if (!frame) return;
    const { zoom, x, y } = this;
    const draw = this.canvas.getContext("2d");
    const scale = devicePixelRatio || 1;
    draw.setTransform(scale * zoom, 0, 0, scale * zoom, scale * x, scale * y);
    draw.imageSmoothingQuality = "high";
    draw.drawImage(frame.image, 0, 0, this.plan.width, this.plan.height);
    const place = ([px, py]) => [px * this.plan.width * zoom + x, py * this.plan.height * zoom + y];
    const narrow = this.canvas.clientWidth <= 900;
    this.screen.style.transform = narrow
      ? "none"
      : onto(this.screen.offsetWidth, this.screen.offsetHeight, frame.screen.map(place));
    this.screen.style.visibility = "visible";
    const [bx, by] = place(frame.button);
    this.button.style.translate = `calc(${bx}px - 50%) calc(${by}px - 50%)`;
    this.button.style.width = `${0.09 * this.plan.width * zoom}px`;
  }

  /** Come apart as far as `goal`, from 0 to 1, or go back together. */
  go(goal) {
    this.goal = goal;
    if (this.running || this.at === goal || this.frames.length < 2) return;
    if (still.matches) {
      this.at = goal;
      return this.draw();
    }
    this.running = true;
    let last = performance.now();
    const step = (now) => {
      // The time of a frame can be a little before the click that asked for it.
      const passed = Math.max(0, Math.min(50, now - last));
      last = now;
      // Together takes a third of the time of apart, and stops hard.
      const most = passed / (this.goal < this.at ? 260 : 800);
      this.at += Math.max(-most, Math.min(most, this.goal - this.at));
      this.draw();
      this.running = this.at !== this.goal;
      if (this.running) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /** The yellow button goes down, and stays down until the machine is back. */
  press() {
    if (this.pressed && this.at === 1) this.draw(this.pressed);
  }
}
