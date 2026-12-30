# TypeScript client

[The package](../sdk/typescript) marks, rewinds and runs jobs on one prepared
machine, like the [Python client](python.md). It starts the same two local
tools, so it runs on the machine's own server with their rights. It needs Node
22.18 or later and has no dependencies. It is not on npm.

```sh
cd sdk/typescript && npm ci && npm run build
npm install /path/to/mulligan/sdk/typescript     # in your own project
```

## Mark and rewind

For a machine selected as `manual`. The mark lives as long as the callback.

```ts
import { Machine } from "mulligan";

const machine = new Machine("mch_...", {
  control: "/usr/local/bin/virtax-rewind",
});

await machine.marked(async (mark) => {
  // change the guest, look at it
  const pages = await mark.rewind();
});
```

The end of the callback unmarks. The machine keeps what it did since the last
rewind, so rewind first to leave it clean. A machine takes one mark or one run
each time it starts. Stop and start it before the next.

## Jobs

For a machine selected as `commands`. Every request starts from the mark, and
its text replaces `{test}` in the command.

```ts
const outcomes = await machine.jobs(
  ["/bin/sh", "/job", "{test}"],
  async (jobs) => {
    const first = await jobs.request("1");
    const second = await jobs.request("2");
    return [first.outcome, second.outcome];
  },
  { timeoutSeconds: 60 },
);
```

A reply has the `outcome`, the last 256 KiB of `output`, how many bytes were
`omitted` before them, and `elapsedUs` for the job with its return. Only `pass`
is a success. `exit-1`, `timeout` and `crash` are results too, and the next job
runs. One machine runs one job at a time, so requests wait for each other.

## Errors

Every failed, missing or misdirected answer is a `MachineLost`. Throw that
machine away. After one, every further call on the same mark or run fails too.
A wrong argument is a `TypeError`, and your own errors pass through unchanged.

## What it leaves out

`Suite`, `why` and the pytest plugin are Python only, because they sort pytest
results.

## How it is tested

[Stand-ins](../sdk/typescript/test/client.test.ts) for both tools plant each
fault. [Another set](../sdk/typescript/test/runner.test.ts) drives the real
`mulligan-host` and `mulligan-agent` with a process fork in place of the
machine. On a real one, both [examples](../examples/typescript)
[gave the right answers](../evidence/clean-install/README.md), also after a job
that panicked the guest. Longer runs so far used the
[Python client](../evidence/phase-6/README.md#plain-once-then-only-the-failures),
with the same tools and the same orders.
