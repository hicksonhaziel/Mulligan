import { chmodSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const folder = (): string => mkdtempSync(join(tmpdir(), "mulligan-"));

/** Write an executable Node program and give its path. */
export function program(dir: string, name: string, body: string): string {
  const path = join(dir, name);
  writeFileSync(path, `#!${process.execPath}\n${body}`);
  chmodSync(path, 0o755);
  return path;
}

/** The control tool, with one of its faults. It logs every order. */
export const control = (dir: string, fault = ""): string =>
  program(
    dir,
    "rewind",
    `const fs = require("node:fs");
const fault = ${JSON.stringify(fault)};
const die = (text) => { fs.writeSync(2, text + "\\n"); process.exit(1); };
if (fault === "absent") die("no VMM holds that machine");
fs.writeSync(1, "ready cpus=1 bytes=1 nets=0 boots=1\\n");
let marked = false;
const lines = require("node:readline").createInterface({ input: process.stdin });
lines.on("line", (verb) => {
  fs.appendFileSync(${JSON.stringify(join(dir, "log"))}, verb + "\\n");
  if (fault === "refuse-" + verb) die(verb + " refused: Lost");
  if (fault === "hang-" + verb) return;
  marked = verb !== "unmark";
  const said = fault === "wrong-" + verb ? "mark" : verb;
  fs.writeSync(1, said + " ok released=7\\n");
});
lines.on("close", () => {
  if (marked) die("controller closed with a live mark");
  if (fault === "stays") setTimeout(() => {}, 8000);
  if (fault === "late") die("late failure");
});
`,
  );

/** The runner. It answers each job with the next line, then ends. */
export const host = (dir: string, lines: string[], code = 0): string =>
  program(
    dir,
    "host",
    `const fs = require("node:fs");
const lines = ${JSON.stringify(lines)};
const end = () => { process.exitCode = ${code}; process.stdin.destroy(); };
if (!lines.length) end();
require("node:readline").createInterface({ input: process.stdin }).on("line", () => {
  if (lines.length) fs.writeSync(1, lines.shift());
  if (!lines.length) end();
});
process.stdin.on("end", end);
`,
  );
