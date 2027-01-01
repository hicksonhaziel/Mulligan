// The café calls the same search as the Python client. A command that
// times out counts as a failure, so avoid interpreting arbitrary output.
export function total(trial) {
  return trial?.says.match(/^Total +([\d.,]+)$/m)?.[1];
}

export function sameSteps(a, b) {
  return a.length === b.length && a.every((value, i) => b[i] === value);
}

// The ten presets also index the dated recording. A short list could
// give a real trial the wrong label, even if every command were valid.
export function validChanges(list) {
  const text = (s) => typeof s === "string" && s.trim().length > 0;
  return Array.isArray(list) && list.length === 10 &&
    list.every((step) => text(step?.says) && text(step.runs) && Array.from(step.runs).length <= 300);
}

// In shop/changes.json these are the number format and the price list.
// Only offer a switch when all four combinations have a matching receipt.
export const format = 2, prices = 7;
const pair = [format, prices];

function canCompare(trials) {
  const cases = [[[], "8.00"], [[format], "8,00"], [[prices], "6.00"], [pair, "6.000,00"]];
  return cases.every(([steps, amount]) => {
    const records = trials.filter(({ kept }) => sameSteps(kept, steps));
    return records.length && records.every((t) => t.fine === (steps.length < 2) && total(t) === amount);
  });
}

// The graph can show additional steps. Switches compare just the pair.
export function flip(trials, current, change) {
  const next = pair.filter((i) => i === change ? !current.includes(i) : current.includes(i));
  return trials.findIndex(({ kept }) => sameSteps(kept, next));
}

export function explanation(used, trials, found, standard) {
  const { cause, reason, without } = found;
  const size = used.length;
  if (reason === "not reproduced") return { title: "No failure", why: "The check passed with every selected change. Try another selection." };
  if (reason === "fails alone") return { title: "It fails alone", why: "The check failed even at the clean mark. No earlier change is needed." };
  if (reason !== "reproduced" || !cause.length) {
    return { title: "Unknown", why: "The results disagreed across trials. There isn’t enough evidence to name a cause." };
  }
  const rest = used.map((_, i) => i).filter((i) => !cause.includes(i));
  // Separate the final trial with the remaining steps from the five
  // alternating pairs that immediately precede it.
  const pairs = trials.slice(-11, -1);
  const confirmed = pairs.length === 10 && pairs.every(({ fine, kept }, i) =>
    i % 2 ? fine && !kept.length : !fine && sameSteps(kept, cause));
  const last = trials.at(-1);
  if (!confirmed || !last || last.fine !== without || !sameSteps(last.kept, rest)) {
    return { title: "Incomplete record", why: "We didn’t receive every confirmation. Run the search again." };
  }
  const compare = standard && size === 10 && sameSteps(cause, pair) && without && canCompare(trials);
  const title = compare ? "Two changes. One dot." : cause.length === 1 ? "One step made it fail." : `${cause.length} steps made it fail.`;
  const why = compare
    ? "The supplier priced a coffee at 1.250, meaning 1.25. The German setting read the dot as a thousands separator and charged 1,250. Switch off either change."
    : cause.map((i) => used[i].says).join(" → ");
  const again = without
    ? rest.length ? `The other ${rest.length} together passed in a separate trial.` : "There were no other steps."
    : "The remaining steps also failed. Try a search with just those steps.";
  const verdict = `5/5 failures with just the selected cause. 5/5 passes from clean. ${again}`;
  return { title, why, verdict, cause, compare };
}
