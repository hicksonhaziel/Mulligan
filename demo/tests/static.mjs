import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("../static.sh", import.meta.url));

test("a static export tells the truth before JavaScript runs, even over a previous copy", (t) => {
  const root = mkdtempSync(join(tmpdir(), "mulligan site "));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const build = (...args) => {
    execFileSync(script, [root, ...args]);
    return readFileSync(join(root, "index.html"), "utf8");
  };

  const live = build("https://example.org");
  assert.match(live, /<meta name="live" content="https:\/\/example\.org">/);
  assert.doesNotMatch(live, /name="recordings"/);
  assert.match(live, />Five minutes on a real Linux machine/);
  assert.match(live, />Open terminal</);

  const tape = build();
  assert.match(tape, /<meta name="recordings" content="only">/);
  assert.doesNotMatch(tape, /name="live"|>Five minutes on a real Linux machine|>Open terminal<|>Edit changes</);
  assert.match(tape, />Recorded demo · Linux</);
  assert.match(tape, />Watch shell</);
  assert.match(tape, />This copy plays a recorded search/);
  for (const [, label, text] of tape.matchAll(/data-recorded="([^"]+)"[^>]*>([^<]*)</g)) {
    assert.equal(text, label);
  }
  for (const name of ["changes.json", "files.json", "recorded/why.json"]) {
    JSON.parse(readFileSync(join(root, name), "utf8"));
  }
});
