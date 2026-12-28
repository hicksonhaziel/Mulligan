// Run from sdk/typescript/try in a disposable, single-node test cluster.
// Measure the upstream example and check the guest separately from API acceptance.
import { connect, GiB, VirtaxError, type OciMachine } from "virtax";
import { rollback } from "../examples/rollback.js";

const mode = process.argv[2] ?? "live";
if (mode !== "live" && mode !== "settled") throw new Error("Expected live or settled");
const client = await connect();
const { machine } = client;
const now = () => process.hrtime.bigint();
const us = (start: bigint) => Number((now() - start) / 1000n);

async function check(vm: OciMachine, command: string) {
  const result = await machine.exec(vm, ["sh", "-ec", command], { timeout: 20 });
  if (result.code !== 0) throw new Error(`Guest check failed with status ${result.code}`);
}

async function stop(vm: OciMachine) {
  const result = await machine.stop(vm, { wait: true, signal: AbortSignal.timeout(60_000) });
  if (!("arrived" in result) || result.arrived.phase !== "stopped") throw new Error("Stop did not settle");
}

let step = "get image";
let run = 0;
try {
  const from = await client.image.oci("docker.io/library/alpine:3.24");
  console.log(JSON.stringify({ mode, image: from.reference, digest: from.digest, runs: 30 }));
  step = "create";
  let current = await machine.create({
    name: `phase0-${mode}`, cpus: 1, memory: GiB(1),
    from, command: ["/bin/sleep"], args: ["3600"], devices: [],
  });
  step = "start";
  await machine.until(current, "running", { signal: AbortSignal.timeout(120_000) });
  step = "mark";
  await check(current, "echo marked > /tmp/mulligan && sync");
  step = "capture";
  const point = await machine.capture(current, {}, { wait: true, signal: AbortSignal.timeout(120_000) });
  for (run = 1; run <= 30; run++) {
    step = "dirty";
    await check(current, `echo dirty-${run} > /tmp/mulligan && sync && test "$(cat /tmp/mulligan)" = dirty-${run}`);
    const before = current.id;
    const start = now();
    // Optional control if remove races stop. Include this time in every end-to-end result.
    let stopped_us = 0;
    if (mode === "settled") {
      step = "stop and wait";
      await stop(current);
      stopped_us = us(start);
    }
    step = "upstream rollback";
    current = await rollback(client, current, point);
    const returned_us = us(start);
    if (current.id === before) throw new Error("Expected a replacement machine");
    step = "running";
    await machine.until(current, "running", { signal: AbortSignal.timeout(60_000) });
    const running_us = us(start);
    step = "read back";
    await check(current, 'test "$(cat /tmp/mulligan)" = marked');
    const checked_us = us(start);
    console.log(JSON.stringify({ run, stopped_us, returned_us, running_us, checked_us }));
  }
  step = "final stop";
  await stop(current);
} catch (error) {
  const code = error instanceof VirtaxError ? error.failure.code : "local-error";
  console.log(JSON.stringify({ run, step, code }));
  throw error;
} finally {
  await client.close();
}
