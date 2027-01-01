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

export function shopDemo(shop) {
  experiments(shop);
  repairs(shop);
}
