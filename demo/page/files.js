// The opening print is based on recorded/files.json. It has no say in
// the live counter. That starts with the first watch report or path list.
const recordedCount = 3030;

// 1 + 3 + 5 + ... dots make a triangle. Centre a short last column
// on the base so every interior point represents a file at the mark.
export function dots(total) {
  const points = [];
  const side = Math.ceil(Math.sqrt(Math.ceil(total / 2)));
  for (const offset of [0, 1]) {
    let left = offset ? Math.floor(total / 2) : Math.ceil(total / 2);
    for (let column = 0; left; column++) {
      const height = Math.min(left, 2 * column + 1);
      for (let row = 0; row < height; row++) {
        points.push({
          x: offset + (column + 1) / (side + 2),
          y: .5 + (row - (height - 1) / 2) / (2 * side),
        });
      }
      left -= height;
    }
  }
  return points;
}

export class Print {
  constructor(canvas) {
    this.ctx = canvas.getContext("2d");
    this.points = [];
    this.paint(new Uint8Array(recordedCount));
  }

  // Already-hidden, changed or removed files never invent a new dot.
  // File names and new paths are shown in full in the inspector.
  paint(state) {
    if (!this.ctx) return;
    this.ctx.clearRect(0, 0, 1360, 950);
    if (!state.length || state.length > 16000) return;
    if (this.points.length !== state.length) this.points = dots(state.length);
    this.ctx.fillStyle = "#ffbd0a";
    this.ctx.beginPath();
    this.points.forEach(({ x, y }, i) => {
      if (state[i] === 1) return;
      const w = 680 * x;
      const h = 950 * y;
      const r = (5.1 + 2.5 * (x % 1)) * Math.sqrt(recordedCount / state.length);
      this.ctx.moveTo(w + r, h);
      this.ctx.arc(w, h, r, 0, Math.PI * 2);
    });
    this.ctx.fill();
  }
}
