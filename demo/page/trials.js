// The café calls the same search as the Python client. A command that
// times out counts as a failure, so avoid interpreting arbitrary output.
export function total(trial) {
  return trial?.says.match(/^Total +([\d.,]+)$/m)?.[1];
}

export function sameSteps(a, b) {
  return a.length === b.length && a.every((value, i) => b[i] === value);
}

export function explanation(used, trials, found, standard) {
  const { cause, reason, without } = found;
  const size = used.length;
  if (reason === "not reproduced") return ["No failure", "The check passed with every selected change. Try another selection."];
  if (reason === "fails alone") return ["It fails alone", "The check failed even at the clean mark. No earlier change is needed."];
  if (reason !== "reproduced" || !cause.length) {
    return ["Unknown", "The results disagreed across trials. There isn’t enough evidence to name a cause."];
  }
  const rest = used.map((_, i) => i).filter((i) => !cause.includes(i));
  // Separate the final trial with the remaining steps from the five
  // alternating pairs that immediately precede it.
  const pairs = trials.slice(-11, -1);
  const confirmed = pairs.length === 10 && pairs.every(({ fine, kept }, i) =>
    i % 2 ? fine && !kept.length : !fine && sameSteps(kept, cause));
  const last = trials.at(-1);
  if (!confirmed || !last || last.fine !== without || !sameSteps(last.kept, rest)) {
    return ["Incomplete record", "We didn’t receive every confirmation. Run the search again."];
  }
  const cafe = standard && sameSteps(cause, [2, 7]) && size === 10 && without &&
    pairs.every((trial, i) => total(trial) === (i % 2 ? "8.00" : "6.000,00"));
  const title = cafe ? "Two changes broke the receipt." : cause.length === 1 ? "One step made it fail." : `${cause.length} steps made it fail.`;
  const why = cafe
    ? "The new price list uses dots for decimals. The German setting reads them as thousands separators. Coffee at 1.250 becomes 1,250. Cake at 3.500 becomes 3,500."
    : cause.map((i) => used[i].says).join(" → ");
  const again = without
    ? rest.length ? `The other ${rest.length} together passed in a separate trial.` : "There were no other steps."
    : "The remaining steps also failed. Try a search with just those steps.";
  return [title, why, `5/5 failures with just the selected cause. 5/5 passes from clean. ${again}`, cause];
}
