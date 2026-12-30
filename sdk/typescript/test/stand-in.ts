import { chmodSync, copyFileSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const folder = (): string => mkdtempSync(join(tmpdir(), "mulligan-"));

/** Write an executable Node program and give its path. */
export function program(dir: string, name: string, body: string): string {
  const path = join(dir, name + ".cjs");
  writeFileSync(path, `#!${process.execPath}\n${body}`);
  chmodSync(path, 0o755);
  return path;
}

/** Use shell builtins so the control deadline does not time another Node startup. */
export function control(dir: string, fault = ""): string {
  const path = join(dir, "rewind");
  writeFileSync(join(dir, "fault"), fault + "\n");
  copyFileSync(new URL("./control.sh", import.meta.url), path);
  chmodSync(path, 0o755);
  return path;
}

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
