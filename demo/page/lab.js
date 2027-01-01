import { $, node, read } from "./ui.js";

function recipes() {
  const samples = [...document.querySelectorAll(".recipe")];
  const choices = [...$("languages").children];
  const copy = $("copy-code");
  const label = copy.querySelector("span");
  let selected, timer;
  function reset() {
    label.textContent = selected === 3 ? "Copy example" : "Copy commands";
  }
  function select(i) {
    selected = i;
    choices.forEach((button, j) => button.setAttribute("aria-pressed", i === j));
    samples.forEach((sample, j) => (sample.hidden = i !== j));
    reset();
  }
  choices.forEach((button, i) => (button.onclick = () => select(i)));
  copy.onclick = async () => {
    const code = samples[selected].querySelector("code");
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(code.textContent);
      label.textContent = "Copied";
    } catch {
      const range = new Range();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      label.textContent = "Selected for copying";
    }
    timer = setTimeout(reset, 2400);
  };
  select(0);
  $("languages").hidden = copy.hidden = false;
}

function timings({ replacement, rewind }) {
  // Same nearest-rank percentile as the experiment, through a checked read.
  const median = (series) => Math.round([...series].sort((a, b) => a - b)[Math.ceil(series.length / 2) - 1] / 1000);
  $("fast").textContent = median(rewind);
  $("slow").textContent = median(replacement);
  const rows = $("runs");
  const select = $("measure-at");
  const max = Math.max(...replacement, ...rewind);

  function inspect(i) {
    const a = `${(rewind[i] / 1000).toFixed(1)} ms`;
    const b = `${(replacement[i] / 1000).toFixed(1)} ms`;
    const line = `Run ${i + 1} · Rewind ${a} · Replace ${b}`;
    $("one-run").textContent = line;
    select.setAttribute("aria-valuetext", line);
    select.value = i + 1;
    for (let j = 0; j < rows.children.length; j++) {
      rows.children[j].classList.toggle("selected", i === j);
    }
  }

  rewind.forEach((us, i) => {
    const pair = node("div");
    for (const value of [us, replacement[i]]) {
      const bar = node("i");
      bar.style.height = value * 100 / max + "%";
      pair.append(bar);
    }
    pair.onpointerenter = () => inspect(i);
    pair.onclick = () => inspect(i);
    rows.append(pair);
  });
  select.oninput = () => inspect(Number(select.value) - 1);
  $("timings").hidden = false;
  inspect(0);
}

// A retry of the shared data restores every experiment that needs it.
// After that each illustration has its own download and retry control.
// None of these actions ever opens a socket or sends a guest command.
function loadView(notes, label, load, show) {
  let attempt = 0;
  for (const p of notes) p.removeAttribute("data-lab");

  function loading() {
    for (const p of notes) {
      p.textContent = `Loading ${label}…`;
      p.hidden = false;
    }
  }

  async function open() {
    // A failed module URL can stay failed until navigation. Use a fresh
    // URL on an explicit retry and leave the running guest alone.
    const suffix = attempt ? "?retry=" + attempt : "";
    if (attempt) loading();
    const timer = setTimeout(loading, 1800);
    try {
      const result = await load(suffix);
      for (const p of notes) p.hidden = true;
      show(result);
    } catch {
      attempt++;
      for (const p of notes) {
        const retry = node("button", "Try again", "inline");
        retry.onclick = open;
        p.replaceChildren(`Couldn’t load ${label}. `, retry);
        p.hidden = false;
      }
    } finally {
      clearTimeout(timer);
    }
  }

  open();
}

recipes();
const notices = (name) => [...document.querySelectorAll(`[data-lab="${name}"]`)];
const shop = notices("shop");
const search = notices("search");
const timing = notices("timing");

loadView([...timing, ...shop, ...search], "the recorded trials",
  () => read("recorded/lab.json"),
  (data) => {
    timings(data);
    loadView(shop, "the shop experiments",
      (suffix) => import("./shop.js" + suffix),
      (code) => code.shopDemo(data.shop, data.flag));
    loadView(search, "the search trials",
      (suffix) => import("./scale.js" + suffix),
      (code) => code.suite(data.search));
  });

loadView(notices("model"), "the 3D view",
  (suffix) => import("./cutaway.js" + suffix),
  (code) => code.illustration());
