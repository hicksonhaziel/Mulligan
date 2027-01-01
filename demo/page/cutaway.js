import { $, sound, still } from "./ui.js";

// An orthographic cutaway. +y points toward the visitor, +z up the
// stack. Draw the boards from the bottom up. Within a board we order
// the raised parts by their distance from the camera.
const rad = Math.PI / 180;
const key = "#ffbf16";
const white = "#eeede3";
const dark = "#242a29";

function draw(ctx, zoom, angle, change, note, check) {
  const c = Math.cos(angle * rad), s = Math.sin(angle * rad);
  const v = .411, up = Math.sqrt(1 - v * v);
  const x0 = 355, y0 = 337;
  const point = (x, y, z) => [x0 + c * x - s * y, y0 + (s * x + c * y) * v - up * z];
  const grid = (z) => {
    ctx.setTransform(zoom, 0, 0, zoom, 0, 0);
    ctx.transform(c, s * v, -s, c * v, ...point(0, 0, z));
  };
  const flat = () => ctx.setTransform(zoom, 0, 0, zoom, 0, 0);
  flat();
  ctx.clearRect(0, 0, 810, 710);

  function plate(x, y, z, w, h, depth, radius, top, side) {
    grid(z - depth);
    const edge = new Path2D();
    edge.roundRect(x - w / 2, y - h / 2, w, h, radius);
    ctx.fillStyle = side;
    ctx.fill(edge);
    const path = (i) => {
      const a = (i * 180 / 24 - angle) * rad;
      return [x + Math.sign(Math.cos(a)) * (w / 2 - radius) + radius * Math.cos(a),
        y + Math.sign(Math.sin(a)) * (h / 2 - radius) + radius * Math.sin(a)];
    };
    if (depth > 0) {
      // Extrude the visible half of a rounded rectangular cross section.
      flat();
      ctx.beginPath();
      for (let i = 0; i <= 24; i++) ctx.lineTo(...point(...path(i), z));
      for (let i = 24; i >= 0; i--) ctx.lineTo(...point(...path(i), z - depth));
      ctx.closePath();
      ctx.fill();
    }
    grid(z);
    ctx.fillStyle = top;
    ctx.fill(edge);
  }

  function line(points, color, width = 1.5) {
    ctx.beginPath();
    for (const xy of points) ctx.lineTo(...xy);
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.stroke();
  }
  function dot(x, y, r, color) {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
  }
  function text(str, x, y, color, size, align = "center") {
    ctx.textAlign = align;
    ctx.font = size + "px Commit, monospace";
    ctx.fillStyle = color;
    ctx.fillText(str, x, y);
  }
  function board(z) {
    const edge = check > .5 ? "#7fe0a2" : "#aab7ad";
    plate(0, 0, z - 4, 363, 225, 10, 14, "#87948d", "#384941");
    plate(0, 0, z - 1, 369, 231, 4, 16, edge, "#828d81");
    plate(0, 0, z, 365, 227, 2, 14, "#345247", "#192f2b");
    for (const x of [-1, 1]) {
      for (const y of [-1, 1]) {
        dot(x * 159, y * 92, 9, "#c09d53");
        dot(x * 159, y * 92, 5, "#192422");
        for (let i = 0; i < 7; i++) {
          const a = x * (130 - i * 8);
          line([[a, 100 * y], [a, 59 * y], [a * .72, y * (20 + i * 4)], [x * 51, y * (20 + i * 4)]], "#668478", 2);
          dot(a, y * 99, 2, "#f2d69a");
        }
      }
    }
    for (let i = 0; i < 37; i++) {
      if (i === 8 || i === 29) continue;
      ctx.fillStyle = i % 3 ? "#dcb360" : "#f4ce7c";
      ctx.fillRect(-68 + i * 3.7, 99, 2.4, 14);
    }
    for (const x of [-1, 1]) {
      for (let i = 0; i < 14; i++) {
        dot(x * 171, -66 + 10 * i, 2.3, "#a0ae9f");
      }
    }
  }

  function processor(z) {
    board(z);
    const parts = [];
    for (const i of [-1, 1]) {
      for (let j = 0; j < 3; j++) {
        const x = 129 * i, y = (j - 1) * 53;
        parts.push({ x, y, body() {
          plate(x, y, z + 1, 49, 38, 1, 2, "#d4c0a1", "#534536");
          plate(x, y, z + 10, 38, 41, 10, 2, "#303736", "#101719");
          dot(x - 12, y - 12, 2, "#879288");
          for (let k = 0; k < 5; k++) {
            ctx.fillStyle = "#343f3e";
            ctx.fillRect(x - 11, y - 5 + 4 * k, 22, 2);
          }
        } });
      }
    }
    parts.push({ x: 0, y: 0, body() {
      plate(0, 0, z + 5, 168, 168, 5, 6, "#97a49a", "#182120");
      plate(0, 0, z + 12, 161, 161, 7, 5, "#d4a24e", "#67542c");
      for (const i of [-1, 1]) {
        for (let j = 0; j < 28; j++) {
          ctx.fillStyle = "#4d412b";
          ctx.fillRect(-68 + 5 * j, i * 77 - 3, 2, 7);
          ctx.fillRect(i * 77 - 3, -68 + 5 * j, 7, 2);
        }
      }
      plate(0, 0, z + 26, 148, 148, 14, 10, white, "#7f847f");
      plate(0, 0, z + 28, 140, 140, 2, 8, "#c6ccc4", "#acb3ab");
      plate(0, 0, z + 31, 132, 132, 3, 7, change > .5 ? "#fea58b" : check > .5 ? "#9ce2b3" : white, "#9ca499");
      dot(-51, -53, 4, dark);
      for (const x of [-35, 5]) {
        ctx.beginPath();
        ctx.moveTo(x - 3, -7);
        ctx.lineTo(x + 31, -32);
        ctx.lineTo(x + 31, 18);
        ctx.closePath();
        ctx.fillStyle = dark;
        ctx.fill();
      }
      text("CPU", 0, 48, dark, 22);
    } });
    stack(parts);
  }

  function stack(parts) {
    const depth = ({ x, y }) => x * s + y * c;
    parts.sort((a, b) => depth(a) - depth(b)).forEach((p) => p.body());
  }

  function tiles(z, dx, nx, ny) {
    const parts = [];
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        const x = dx + (i - (nx - 1) / 2) * 34;
        const y = (j - (ny - 1) / 2) * 34;
        const changed = (j * 13 + i * 11 + i * j) % 9 < 3;
        parts.push({ x, y, body() {
          plate(x, y, z + 9, 29, 29, 9, 4, check > .5 ? "#a6e4b7" : "#d7dbd0", "#5a665e");
          if (changed && change > .025) {
            const rise = 6 + 30 * change;
            ctx.globalAlpha = change;
            plate(x, y, z + 9 + rise, 29, 29, rise, 4, "#ff815f", "#b94221");
            ctx.globalAlpha = 1;
          }
        } });
      }
    }
    stack(parts);
  }
  function storage(z) {
    board(z);
    tiles(z, 90, 4, 5);
    plate(-70, 0, z + 5, 159, 160, 5, 12, "#242a28", "#161e1c");
    const disk = ctx.createConicGradient(angle * rad, -70, 0);
    for (let i = 0; i <= 8; i++) disk.addColorStop(i / 8, i % 2 ? "#888f8b" : "#e4e6e0");
    dot(-70, 0, 69, disk);
    dot(-70, 0, 26, "#222b28");
    dot(-70, 0, 18, "#717f74");
    dot(-70, 0, 9, "#dadecf");
    line([[-128, 58], [-95, 39], [-63, 46]], "#65675f", 12);
    line([[-128, 56], [-95, 37], [-63, 44]], "#d4d6c7", 7);
    dot(-128, 56, 8, "#ecece4");
  }

  // The notebook is beside the guest. No animation of the machine moves
  // its contents. A result written during Run remains after Rewind.
  flat();
  ctx.setLineDash([5, 6]);
  line([point(155, -44, 5), [596, 304], [665, 304]], "#9fa69c", 1.5);
  ctx.setLineDash([]);
  storage(-209);
  board(0);
  tiles(0, 0, 9, 5);
  processor(207);
  grid(-43);
  const a = point(0, 0, -43);
  const bookX = (672 - a[0]) * c + (332 - a[1]) * s / v;
  const bookY = -(672 - a[0]) * s + (332 - a[1]) * c / v;
  plate(bookX, bookY, -43, 141, 195, 25, 11, key, "#c07802");
  plate(bookX, bookY, -36, 121, 172, 8, 5, "#fffae8", "#c2b99d");
  for (let j = 0; j < 10; j++) {
    ctx.fillStyle = "#2b2f2d";
    ctx.fillRect(bookX - 47 + j * 10, bookY - 95, 5, 20);
    ctx.fillStyle = "#b8b8a9";
    ctx.fillRect(bookX - 46, bookY - 57 + j * 14, 92, 1.6);
  }
  if (note > 0) {
    ctx.globalAlpha = note;
    text("FAIL", bookX, bookY + 14, "#bf3a18", 30);
    ctx.globalAlpha = 1;
  }

  flat();
  function label(name, top, z) {
    const xy = point(-148, 63, z);
    const target = [Math.min(xy[0], 140), top + 17];
    line([[17, top + 17], target, xy], "#747c77");
    dot(...xy, 4, key);
    text(name, 17, top, white, 21, "left");
  }
  label("CPU + devices", 48, 211);
  label("Memory", 271, 11);
  label("Disk", 487, -204);
  text("Notebook", 678, 440, key, 21);
  text("Outside", 678, 467, "#b0b5ad", 18);
}

function cutaway(canvas, angle) {
  const ctx = canvas.getContext("2d");
  if (!ctx || !ctx.createConicGradient || !Path2D.prototype.roundRect) return null;
  let hand, frame, zoom;
  let from = [0, 0, 0], to = from, values = from;
  let start = 0;
  function paint() {
    cancelAnimationFrame(frame);
    if (zoom) draw(ctx, zoom, Number(angle.value), ...values);
  }
  function resize() {
    zoom = Math.min(2, canvas.clientWidth * Math.min(2.5, devicePixelRatio) / 810);
    canvas.width = Math.round(810 * zoom);
    canvas.height = Math.round(710 * zoom);
    paint();
  }
  function animate(now) {
    const t = still.matches ? 1 : Math.min(1, Math.max(0, now - start) / 480);
    const k = t * t * (3 - 2 * t);
    values = to.map((end, i) => from[i] + (end - from[i]) * k);
    paint();
    if (t < 1) frame = requestAnimationFrame(animate);
  }
  function request() {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(animate);
  }
  canvas.onpointerdown = (e) => {
    hand = { x: e.clientX, angle: Number(angle.value) };
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    if (!hand) return;
    angle.value = hand.angle + 100 * (e.clientX - hand.x) / canvas.clientWidth;
    request();
  };
  canvas.onlostpointercapture = () => (hand = null);
  angle.oninput = request;
  new ResizeObserver(resize).observe(canvas);
  resize();
  return (index) => {
    from = values;
    start = performance.now();
    to = [[0, 0, 0], [1, 1, 0], [0, 1, 0], [0, 1, 1]][index];
    request();
  };
}

function illustration() {
  const canvas = $("cutaway");
  const paint = cutaway(canvas, $("angle"));
  if (!paint) return;
  const controls = [...$("chapters").children];
  const copy = [...$("chapter").children];
  function display(i) {
    controls.forEach((button, j) => button.setAttribute("aria-pressed", j === i));
    copy.forEach((item, j) => (item.hidden = j !== i));
    paint(i);
  }
  controls.forEach((button, i) => (button.onclick = () => {
    sound(i === 2 ? "wind" : "key");
    display(i);
  }));
  $("chapters").hidden = canvas.parentElement.hidden = false;
  display(0);
}

illustration();
