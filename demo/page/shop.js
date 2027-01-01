import { $, node, sound } from "./ui.js";

// Each row comes from a different intervention on the same mark.
// "After" and "replay" must share a *particular* failure, not just a colour.
function experiments(shop) {
  const { before, after } = shop.change;
  const same = shop.after.result === shop.replay.result;
  const choices = [
    ["alone", "Print a receipt", before, "At the mark, tea costs 3. The receipt passes on its own."],
    ["after", "Run the sale first", after, "The sale drops the price to 2 and leaves it there. The next receipt fails five times out of five."],
    ["undo", "Undo just the price", before, "Run the sale. Put just the price back to 3. The failure disappears."],
    ["replay", "Replay just the price", after, same
      ? "Skip the sale. Change just the price to 2. The very same assertion fails. That proves it both ways."
      : "The failures differ. This price alone cannot explain the original failure."],
  ];
  const buttons = [];
  let selected;
  function select(i) {
    const [stage, , price, story] = choices[i];
    const trial = shop[stage];
    if (selected !== undefined && selected !== i) sound("key");
    selected = i;
    buttons.forEach((button, j) => button.setAttribute("aria-pressed", i === j));
    $("drum").classList.toggle("normal", price === before);
    $("price").textContent = price;
    $("lights").classList.toggle("pass", trial.result === "p");
    $("dial").style.setProperty("--angle", (i - 1.5) * 51 + "deg");
    $("observation").textContent = story;
    $("proof-jobs").replaceChildren(
      node("dt", "Jobs"), node("dd", trial.jobs.join("  ")),
      node("dt", "Result"), node("dd", trial.result === "p" ? "Pass" : trial.result),
    );
  }

  choices.forEach(([stage, label, price], i) => {
    const { jobs, result } = shop[stage];
    const pass = result === "p";
    const button = node("button");
    button.append(
      node("span", (i + 1).toString().padStart(2, "0"), "mono"),
      node("span", label),
      node("strong", price, "mono"),
      node("small", `${pass ? "Pass" : "Fail"} ×${jobs.length}`, pass ? "pass" : "fail"),
    );
    button.onclick = () => select(i);
    buttons.push(button);
    $("proof-choices").append(button);
  });
  $("dial").onclick = () => select((selected + 1) % choices.length);
  $("dial").disabled = false;
  select(1);
}

function score(field, attempts) {
  const passed = attempts.filter(Boolean).length;
  const row = $(field);
  row.textContent = `${passed}/${attempts.length} pass`;
  row.previousElementSibling.replaceChildren(
    ...attempts.map((pass) => node("i", pass ? "✓" : "×", pass ? "green" : "red")),
  );
}

function repairs(shop) {
  const patches = [...$("patches").children];
  function choose(edit) {
    patches.forEach((button) => button.setAttribute("aria-pressed", button.dataset.edit === edit));
    const row = shop[edit];
    const lines = row.diff.split("\n").slice(3);
    const linesOfSale = lines.slice(lines.findIndex((line) => line.includes("def test_sale")));
    // Show just this function. Never parse diff text as markup.
    $("diff").replaceChildren();
    for (const line of linesOfSale) {
      if (!line.trim()) break;
      const style = line[0] === "-" ? "remove" : line[0] === "+" ? "insert" : "";
      $("diff").append(node("span", line + "\n", style));
    }
    score("receipts", row.receipt);
    score("sales", row.sale);
    const accepted = row.status === "passed";
    $("decision").classList.toggle("pass", accepted);
    $("ruling").textContent = accepted ? "Accepted for this order" : "Rejected";
    $("reason").textContent = {
      replace: "The receipt passes, but the discount is gone.",
      append: "The sale passes. The receipt still fails.",
      restore: "Both tests pass. The original still fails without the patch.",
    }[edit];
    $("orders").textContent = `${row.orders}/6`;
  }
  for (const button of patches) {
    button.disabled = false;
    button.onclick = () => {
      sound("key");
      choose(button.dataset.edit);
    };
  }
  choose("replace");
  $("patches").hidden = false;
}

// Each of the 64 columns represents one hex digit. Read a column
// from top to bottom. A one prints a dot. Omit the leading f (failure).
export function punches(result) {
  let path = "";
  for (let column = 0; column < 64; column++) {
    const digit = parseInt(result[column + 1], 16);
    for (let row = 0; row < 4; row++) {
      if (digit & (8 >> row)) path += `M${column} ${row}h.01`;
    }
  }
  return path;
}

// The page illustrates two verdicts already checked by the extractor.
// Two red outcomes alone are never sufficient evidence of a match.
export function failures(record) {
  const pair = [record?.after, record?.replay];
  if (!pair.every((t) => Number.isSafeInteger(t?.line) && t.line > 0 &&
      typeof t.result === "string" && /^f[0-9a-f]{64}$/.test(t.result))) return null;
  const [original, replay] = pair;
  const same = original.result === replay.result;
  if (same && original.line !== replay.line) return null;
  return { pair, same };
}

function compare(shop, flag) {
  const discount = failures(flag);
  const price = failures(shop);
  // Keep the text and original source link if this is an older recording.
  if (!discount || discount.same || !price?.same) return;
  if (discount.pair[1].line - discount.pair[0].line !== 2) return;
  const desk = $("failures");
  const card = desk.querySelector(".punch-card");
  const strips = card.querySelectorAll(".strip");
  const results = $("failure-details").querySelectorAll("dd");
  const stamp = card.querySelector(".card-result");
  let current;

  function print(sample) {
    if (current === sample) return;
    const { pair, same } = sample;
    const title = same ? "test_receipt" : "test_wrong_read";
    const verdict = same ? "Proved" : "Unknown";
    $("flag-case").setAttribute("aria-pressed", !same);
    $("price-case").setAttribute("aria-pressed", same);
    $("test-name").textContent = title;
    strips.forEach((strip, i) => {
      const { result, line } = pair[i];
      strip.querySelector(".prefix").textContent = result.slice(1, 9) + "…";
      strip.querySelector("strong").textContent = `Line ${line}`;
      strip.querySelector("path").setAttribute("d", punches(result));
      results[i].textContent = result;
    });
    card.setAttribute("aria-label",
      `${title}. Original failure at line ${pair[0].line}. Replay at line ${pair[1].line}. ${verdict}.`);
    stamp.querySelector("span").textContent = same ? "Same failure" : "Different failure";
    stamp.querySelector(".verdict").textContent = verdict;
    card.classList.toggle("match", same);
    $("flag-links").hidden = same;
    $("price-links").hidden = !same;
    $("match-answer").textContent = same
      ? "Yes. The price alone tripped the very same assertion five times out of five. Mulligan proved the cause."
      : "No. Replaying just the discount flag tripped a different assertion two lines later. Mulligan reported unknown.";
    if (current) {
      sound("paper");
      card.classList.remove("stamp");
      void card.offsetWidth;
      card.classList.add("stamp");
    }
    current = sample;
  }

  $("flag-case").onclick = () => print(discount);
  $("price-case").onclick = () => print(price);
  print(discount);
  $("false-lead").hidden = true;
  desk.hidden = $("compare-failures").hidden = $("failure-details").hidden = false;
}

export function shopDemo(shop, flag) {
  experiments(shop);
  repairs(shop);
  compare(shop, flag);
}
