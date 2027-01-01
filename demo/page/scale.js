import { $, count, read, still } from "./ui.js";

// Each entry records the actual elapsed time. The player is an index
// through the experiments, not a clock for the 469-second run.
function trialNote(i, { count: n, passed, start }) {
  if (i < 20) return "With nothing before it, the test passes. Mulligan checks this twenty times.";
  if (i === 20) return "Run the whole list before the test and it fails. Which half is enough?";
  if (i === 40) return "These two are enough. Next, check them separately.";
  if (i === 41 || i === 42) {
    const name = start === 2092 ? "test_explain_option_false" : "test_schema";
    return `Just ${name} before it. The failure disappears.`;
  }
  if (i === 43 || i === 44) {
    const drop = start === 2092 ? "second" : "first";
    return `Drop the ${drop} test from the pair. The failure disappears again.`;
  }
  if (i === 54) return "Five failures with both. Five passes without. Neither test can do this alone.";
  if (i >= 45) return n ? "Confirm the failure with just these two earlier tests." : "Check again from a clean mark. It still passes.";
  if (i === 37) return "Just four tests still trigger it. Check the other five too.";
  if (i === 38) return "This half passed. Go back to the four that made it fail.";
  return passed ? "This half passed. Try the other half." : "This half reproduced the failure. Split it again.";
}

function field(length) {
  const canvas = $("order-map");
  const pen = canvas.getContext("2d");
  const pad = 13;
  let trial, names, pending, failed, ix = 0, columns, cell, dy;
  canvas.setAttribute("aria-valuemax", length);

  function point() {
    const known = { 2092: "test_explain_option_false", 2093: "test_schema" };
    const label = names?.[ix] || known[ix] || (failed ? "Touch a dot to retry loading names" : "Earlier test");
    const ran = ix >= trial.start && ix < trial.start + trial.count;
    const title = `${count(ix + 1)} · ${ran ? "In this trial" : "Left out"} · ${label}`;
    canvas.setAttribute("aria-valuenow", ix + 1);
    canvas.setAttribute("aria-valuetext", title);
    $("point").textContent = title;
  }
  function draw() {
    if (!trial || !cell || !pen) return;
    pen.clearRect(0, 0, canvas.width, canvas.height);
    const x = (i) => pad + cell * (i % columns + 0.5);
    const y = (i) => pad + dy * (Math.floor(i / columns) + 0.5);
    const on = trial.passed ? "#26714b" : "#c63a1c";
    const radius = Math.min(cell, dy) * 0.35;
    // Draw outside the chosen range in a single pass.
    function dots(from, to, color, r) {
      pen.beginPath();
      pen.fillStyle = color;
      for (let i = from; i < to; i++) {
        pen.moveTo(x(i) + r, y(i));
        pen.arc(x(i), y(i), r, 0, 2 * Math.PI);
      }
      pen.fill();
    }
    dots(0, length, "#b8baaf", radius * .71);
    dots(trial.start, trial.start + trial.count, on, radius);
    // One or two selected dots are only a few pixels across on a phone.
    // Blow up those exact positions and join them to their place in the run.
    const exploring = canvas.matches(":hover, :focus-visible");
    if (trial.count > 0 && trial.count <= 2 && !exploring) {
      const w = canvas.clientWidth;
      const first = trial.start;
      const width = 71 * trial.count + 10, height = 62;
      const top = y(first) - height - 37;
      const left = Math.max(4, Math.min(x(first) - width / 2, w - width - 4));
      pen.strokeStyle = on;
      pen.lineWidth = 1.6;
      pen.fillStyle = "#fcfbf7";
      pen.beginPath();
      if (pen.roundRect) pen.roundRect(left, top, width, height, 12);
      else pen.rect(left, top, width, height);
      pen.fill();
      pen.stroke();
      pen.font = "14px Commit, monospace";
      pen.textAlign = "center";
      for (let j = 0; j < trial.count; j++) {
        const i = first + j;
        const center = left + 5 + (j + .5) * 71;
        pen.beginPath();
        pen.moveTo(center, top + height);
        pen.lineTo(x(i), y(i));
        pen.stroke();
        pen.fillStyle = on;
        pen.beginPath();
        pen.arc(center, top + 19, 8, 0, Math.PI * 2);
        pen.fill();
        pen.fillStyle = "#171915";
        pen.fillText(count(i + 1), center, top + 48);
      }
    } else if (trial.count && trial.count < 19) {
      for (const i of new Set([trial.start, trial.start + trial.count - 1])) {
        pen.beginPath();
        pen.arc(x(i), y(i), Math.max(radius * 2.8, 7), 0, Math.PI * 2);
        pen.strokeStyle = on;
        pen.lineWidth = 1.6;
        pen.stroke();
      }
    }
    if (exploring) {
      pen.beginPath();
      pen.arc(x(ix), y(ix), Math.max(radius * 1.8, 5), 0, Math.PI * 2);
      pen.strokeStyle = "#171915";
      pen.lineWidth = 2;
      pen.stroke();
    }
    point();
  }
  function resize() {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h || !pen) return;
    const scale = Math.min(2.5, window.devicePixelRatio);
    canvas.width = Math.floor(w * scale);
    canvas.height = Math.floor(h * scale);
    pen.scale(scale, scale);
    columns = Math.ceil(Math.sqrt(length * w / h));
    cell = (w - 2 * pad) / columns;
    dy = (h - 2 * pad) / Math.ceil(length / columns);
    draw();
  }
  async function load() {
    if (names || pending) return;
    pending = true;
    failed = false;
    try {
      names = await read("recorded/order.json");
      draw();
    } catch {
      failed = true;
      point();
    } finally {
      pending = false;
    }
  }
  function focus(i) {
    if (i < 0 || i >= length) return;
    ix = i;
    if (!failed) load();
    draw();
  }
  function hover(e) {
    if (e.target !== canvas) return;
    const x = Math.floor((e.offsetX - pad) / cell);
    const y = Math.floor((e.offsetY - pad) / dy);
    if (x >= 0 && x < columns && y >= 0) focus(y * columns + x);
  }
  canvas.onpointermove = hover;
  canvas.onpointerdown = (event) => {
    if (failed) load();
    hover(event);
  };
  canvas.onfocus = () => {
    if (failed) load();
    focus(ix);
  };
  canvas.onblur = draw;
  canvas.onpointerleave = draw;
  canvas.onkeydown = (e) => {
    const to = {
      Home: 0, End: length - 1,
      ArrowRight: ix + 1, ArrowLeft: ix - 1, ArrowUp: ix - columns, ArrowDown: ix + columns,
    };
    if (Object.hasOwn(to, e.key)) {
      e.preventDefault();
      focus(to[e.key]);
    }
  };
  const near = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting) {
      near.disconnect();
      load();
    }
  }, { rootMargin: "1100px" });
  near.observe(canvas);
  new ResizeObserver(resize).observe(canvas);
  resize();
  return (next) => {
    trial = next;
    ix = next.start;
    draw();
  };
}

export function suite(search) {
  $("hunt").hidden = false;
  const show = field(search[20].count);
  const input = $("scan");
  const play = $("play-search");
  input.max = search.length;
  let at = 20;
  let timer;
  function stop() {
    clearTimeout(timer);
    timer = 0;
    play.firstChild.textContent = at === search.length - 1 ? "Play again" : "Play search";
  }
  function select(i) {
    if (!search[i]) return;
    const trial = search[i];
    at = i;
    const order = `Trial ${i + 1} / ${search.length}`;
    const tests = count(trial.count);
    const verdict = trial.passed ? "Passed" : "Failed";
    $("scan-prev").disabled = i === 0;
    $("scan-next").disabled = i === search.length - 1;
    input.value = i + 1;
    input.setAttribute("aria-valuetext", `${order}, ${tests} earlier tests, ${verdict}`);
    $("nth").textContent = `${order} · ${(trial.us / 1e6).toFixed(2)} s`;
    $("how-many").textContent = tests;
    $("included").textContent = trial.count === 1 ? "earlier test" : "earlier tests";
    $("test-result").textContent = `${verdict} · test_explain_format_text`;
    $("test-result").classList.toggle("pass", trial.passed);
    $("during").textContent = trialNote(i, trial);
    show(trial);
  }
  function seek(i) {
    select(i);
    stop();
  }
  function step() {
    select(at + 1);
    if (at === search.length - 1) return stop();
    timer = setTimeout(step, at < 20 ? 100 : [20, 37, 40, 41, 42].includes(at) ? 1520 : 490);
  }
  input.oninput = () => seek(Number(input.value) - 1);
  $("scan-prev").onclick = () => seek(at - 1);
  $("scan-next").onclick = () => seek(at + 1);
  function frame() {
    const scope = $("hunt").querySelector(".scope");
    const bounds = scope.getBoundingClientRect();
    if (bounds.top < 0 && bounds.height < innerHeight + 90) scope.scrollIntoView({ block: "center" });
  }
  $("pair").onclick = () => {
    seek(40);
    frame();
  };
  play.onclick = () => {
    if (timer) return stop();
    frame();
    play.firstChild.textContent = "Pause";
    if (at === search.length - 1) at = -1;
    step();
  };
  new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) stop();
  }).observe($("hunt"));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stop();
  });
  still.addEventListener("change", stop);
  select(at);
}
