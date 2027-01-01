import { $, node, read } from "./ui.js";
import { shopDemo } from "./shop.js";
import { suite } from "./scale.js";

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

async function evidence() {
  let data;
  try {
    data = await read("recorded/lab.json");
  } catch {
    const error = node("p", "The recorded trials could not load. ");
    const retry = node("button", "Try again", "inline");
    error.setAttribute("role", "alert");
    error.append(retry);
    $("proof-choices").append(error);
    retry.onclick = () => {
      error.remove();
      evidence();
    };
    return;
  }
  shopDemo(data.shop);
  timings(data);
  suite(data.search);
}

recipes();
evidence();
