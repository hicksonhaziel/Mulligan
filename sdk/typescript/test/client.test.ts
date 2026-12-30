import assert from "node:assert/strict";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { Machine, MachineLost, MulliganError } from "../src/index.ts";
import { control, folder, host, program } from "./stand-in.ts";

const sent = (dir: string): string[] => {
  const log = join(dir, "log");
  return existsSync(log) ? readFileSync(log, "utf8").trim().split("\n") : [];
};

test("marks, returns and unmarks", async () => {
  const dir = folder();
  const machine = new Machine("mch_a", { control: control(dir) });
  const kept = await machine.marked(async (mark) => {
    // Orders keep their turn without an await in between.
    assert.deepEqual(await Promise.all([mark.rewind(), mark.rewind()]), [7, 7]);
    return mark;
  });
  assert.deepEqual(sent(dir), ["mark", "rewind", "rewind", "unmark"]);
  await assert.rejects(kept.rewind(), /throw the machine away/);
});

for (const [fault, reason] of [
  ["absent", /no VMM holds that machine/],
  ["hang-ready", /no answer to ready in 1000 ms/],
  ["refuse-mark", /mark refused/],
  ["refuse-rewind", /rewind refused/],
  ["wrong-rewind", /rewind failed/],
  ["hang-rewind", /no answer to rewind in 1000 ms/],
  ["refuse-unmark", /unmark refused/],
  ["late", /late failure/],
  ["stays", /did not end/],
] as const) {
  test(`${fault} is never a return`, async () => {
    const dir = folder();
    const machine = new Machine("mch_a", { control: control(dir, fault) });
    let returned = false;
    const run = machine.marked(
      async (mark) => {
        await mark.rewind();
        returned = true;
      },
      { timeoutMs: 1000 },
    );
    await assert.rejects(run, (error: Error) => {
      assert.ok(error instanceof MachineLost && error instanceof MulliganError);
      assert.match(error.message, reason);
      return true;
    });
    assert.equal(returned, ["refuse-unmark", "late", "stays"].includes(fault));
    // A lost mark gets no further orders.
    assert.equal(sent(dir).includes("unmark"), returned);
    if (fault === "hang-ready") assert.deepEqual(sent(dir), []);
    if (fault === "hang-rewind") assert.deepEqual(sent(dir), ["mark", "rewind"]);
  });
}

test("the caller's own error still unmarks", async () => {
  const dir = folder();
  const machine = new Machine("mch_a", { control: control(dir) });
  await assert.rejects(
    machine.marked(async () => {
      throw new RangeError("mine");
    }),
    RangeError,
  );
  assert.deepEqual(sent(dir), ["mark", "unmark"]);
});

test("a control tool that is not there is a lost machine", async () => {
  const machine = new Machine("mch_a", { control: "/nowhere/rewind" });
  await assert.rejects(
    machine.marked(async () => {}),
    /ENOENT/,
  );
});

test("the stand-in runner also starts in a module project", async () => {
  const dir = folder();
  writeFileSync(join(dir, "package.json"), '{"type":"module"}');
  const machine = new Machine("mch_b", { host: host(dir, ["1 pass 0 0 5\n"]) });
  const reply = await machine.jobs(["/bin/true"], (jobs) => jobs.request("one"));
  assert.equal(reply.outcome, "pass");
});

test("jobs use the socket of this machine", async () => {
  const path = program(
    folder(),
    "host",
    `const text = process.argv.slice(2).join(" ");
process.stdin.once("data", () => process.stdout.write("1 pass 0 " + text.length + " 5\\n" + text));`,
  );
  const machine = new Machine("mch_b", { host: path, rewindDir: "/x" });
  const reply = await machine.jobs(["/bin/true", "{test}"], (jobs) => jobs.request("one"));
  assert.equal(reply.output.toString(), "run --socket /x/mch_b.run --each - --timeout 30 -- /bin/true {test}");
  assert.equal(reply.elapsedUs, 5);
});

for (const [said, code, lost] of [
  ["exit-1", 1, false],
  ["crash", 1, false],
  ["pass", 0, false],
  ["pass", 1, true],
  ["crash", 0, true],
  ["crash", 2, true],
] as const) {
  test(`${said} with exit code ${code} is ${lost ? "a lost run" : "a result"}`, async () => {
    const machine = new Machine("mch_b", { host: host(folder(), [`1 ${said} 0 0 5\n`], code) });
    const run = machine.jobs(["/bin/true"], (jobs) => jobs.request("one"));
    if (lost) await assert.rejects(run, MachineLost);
    else assert.equal((await run).outcome, said);
  });
}

for (const [line, reason] of [
  ["2 pass 0 0 5\n", /misdirected/],
  ["1 pass 0 262145 5\n", /misdirected/],
  ["1 pass 0 -1 5\n", /malformed/],
  ["1 pass 0 9 5\nshort", /truncated/],
  ["hello\n", /malformed/],
  ["", /without a result/],
] as const) {
  test(`the reply ${JSON.stringify(line)} ends the run`, async () => {
    // The second line would be a right answer to a second job.
    const lines = line.endsWith("\n") ? [line, "2 pass 0 0 5\n"] : [line];
    const machine = new Machine("mch_b", { host: host(folder(), lines) });
    await machine
      .jobs(["/bin/true"], async (jobs) => {
        await assert.rejects(jobs.request("one"), reason);
        await assert.rejects(jobs.request("two"), /throw the machine away/);
      })
      .catch((error: unknown) => assert.ok(error instanceof MachineLost));
  });
}

test("refuses a path as an ID and a request of two lines", async () => {
  for (const id of ["../other", "mch_a/b", "mch_", "mch_a\n"]) {
    assert.throws(() => new Machine(id), TypeError);
  }
  const machine = new Machine("mch_b", { host: host(folder(), []) });
  await machine.jobs(["/bin/true"], (jobs) => assert.rejects(jobs.request("a\nb"), TypeError));
});
