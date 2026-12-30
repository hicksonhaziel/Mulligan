/**
 * The client against the real runner and agent. `--offline` puts a process
 * fork where the machine would be, so no return of a machine is tested.
 */
import assert from "node:assert/strict";
import { join } from "node:path";
import { test } from "node:test";
import { type Jobs, runJobs } from "../src/index.ts";

const bin = process.env["MULLIGAN_BIN"];
const skip = bin ? false : "set MULLIGAN_BIN to the built runner and agent";
const offline = <T>(script: string, use: (jobs: Jobs) => Promise<T>, timeoutSeconds = 10) =>
  runJobs(
    join(bin ?? "", "mulligan-host"),
    ["--offline", join(bin ?? "", "mulligan-agent")],
    ["/bin/sh", "-c", script, "job", "{test}"],
    use,
    { timeoutSeconds },
  );

test("answers in order, with exact bytes", { skip }, async () => {
  await offline('printf "%s" "$1"; exit "${#1}"', async (jobs) => {
    const texts = ["a", "héé", "three words here", "' \" $x `"];
    const replies = await Promise.all(texts.map((text) => jobs.request(text)));
    assert.deepEqual(
      replies.map((reply) => reply.output.toString()),
      texts,
    );
    assert.equal(replies[0]?.outcome, "exit-1");
  });
});

test("keeps the tail of a long output", { skip }, async () => {
  const script = 'head -c 300000 /dev/zero | tr "\\0" x; printf end';
  const reply = await offline(script, (jobs) => jobs.request("1"));
  assert.equal(reply.outcome, "pass");
  assert.equal(reply.output.length, 262144);
  assert.equal(reply.omitted, 300003 - 262144);
  assert.ok(reply.output.toString().endsWith("xend"));
});

test("a signal and a timeout are results, and the next job runs", { skip }, async () => {
  const script = 'case $1 in kill) kill -9 $$;; hang) echo half; sleep 60;; esac; echo done';
  const run = (jobs: Jobs) => Promise.all(["kill", "hang", "fine"].map((text) => jobs.request(text)));
  const replies = await offline(script, run, 1);
  assert.deepEqual(
    replies.map((reply) => reply.outcome),
    ["signal-9", "timeout", "pass"],
  );
  assert.equal(replies[1]?.output.toString(), "half\n");
});

test("a runner that is refused says why", { skip }, async () => {
  const run = offline("true", (jobs) => jobs.request("1"), 9999);
  await assert.rejects(run, /timeout of 1\.\.3600 seconds/);
});
