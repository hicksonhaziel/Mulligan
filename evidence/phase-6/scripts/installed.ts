// Run beside the SDK examples in an isolated, single-node install.
import { ready, trace } from "./ready.js";
import { usage } from "./pool.js";
import { spawn } from "node:child_process";
import { readFile, writeFile } from "node:fs/promises";
import { createInterface } from "node:readline";
import { connect, GiB, VirtaxError, type OciMachine, type MachineId } from "virtax";

function failed(error: unknown): never {
  trace("error", error instanceof VirtaxError ? error.failure.code : String(error));
  throw error;
}

trace("connecting");
const client = await connect().catch(failed);
const { machine } = client;
const root = process.env.LAB_DIR!;
const mode = process.argv[2];
const bounded = () => ({ signal: AbortSignal.timeout(120_000) });
const waiting = () => ({ ...bounded(), wait: true as const });
const check = (ok: boolean, why: string) => { if (!ok) throw new Error(why); };

async function exec(vm: OciMachine, command: string, signal?: AbortSignal) {
  trace("exec", command);
  const answer = await machine.exec(vm, ["sh", "-ec", command], { timeout: 20, ...(signal ? { signal } : {}) });
  trace("exec returned", answer.code);
  check(answer.code === 0, "guest command failed");
  return new TextDecoder().decode(answer.output);
}

async function kernel(vm: OciMachine) {
  const lines = await exec(vm, "dmesg");
  check(lines.length > 0, "guest log missing");
  check(!/WARNING:|BUG:|detected stalls|kernel panic|soft lockup/i.test(lines), "check guest kernel log");
  console.log("guest kernel checked");
}

async function stop(vm: OciMachine) {
  trace("stop");
  const result = await machine.stop(vm, { force: true, wait: true, signal: AbortSignal.timeout(120_000) });
  check("arrived" in result && result.arrived.phase === "stopped", "stop did not settle");
}

function ssh(id: MachineId, op: string) {
  check(/^mch_[a-zA-Z0-9_-]+$/.test(id), "unexpected machine ID");
  return spawn("ssh", ["-o", "BatchMode=yes", "phase0-lab", "sudo", "-n", "~/p6/ops", op, id],
    { stdio: ["pipe", "pipe", "inherit"] });
}

async function action(vm: OciMachine, op: string) {
  const label = op.startsWith("refusal-") ? "refusal" : op;
  trace("action", label);
  const child = ssh(vm.id, op);
  child.stdin.end();
  child.stdout.pipe(process.stdout, { end: false });
  const code = await new Promise(resolve => child.on("close", resolve));
  trace("action complete", label, code);
  check(code === 0, label + " failed");
}

async function create(role: string, commands = false, app = "/mulligan-agent serve") {
  trace("image", role);
  const from = await client.image.oci("docker.io/library/alpine:3.24");
  const boot = `if grep -q 'mulligan.commands=3' /proc/cmdline; then exec ${app}; fi; exec /bin/sleep 3600`;
  trace("create", role);
  const vm = await machine.create({
    name: "return-" + role, from, cpus: 1, memory: GiB(1),
    most: { cpus: 1, memory: GiB(1) }, devices: [],
    command: commands ? ["/bin/sh"] : ["/bin/sleep"],
    args: commands ? ["-ec", boot] : ["3600"],
  });
  await writeFile(root + "/" + role + ".id", vm.id, { mode: 0o600, flag: "wx" });
  await machine.until(vm, "running", bounded());
  console.log("created", role, from.reference, "1 CPU 1 GiB");
  return vm;
}

async function find(role: string) {
  trace("find", role);
  const id = await readFile(root + "/" + role + ".id", "utf8");
  const vm = (await machine.list()).find(v => v.id === id && v.name === "return-" + role);
  if (!vm || vm.kind !== "oci") throw new Error("missing lab machine " + role);
  return vm;
}

async function selected(vm: OciMachine, profile: string) {
  await stop(vm);
  await action(vm, profile);
  trace("start", profile);
  await machine.start(vm, waiting());
  await machine.until(vm, "running", bounded());
  console.log("profile", profile, "running");
}

async function neighbour() {
  const vm = await find("neighbour");
  const token = await exec(vm, 'test "$(cat /tmp/witness)" = present && cat /proc/sys/kernel/random/boot_id');
  check(token === await readFile(root + "/witness", "utf8"), "neighbour changed");
  console.log("neighbour same boot and marker");
}

async function remove(vm: OciMachine) {
  await stop(vm);
  trace("delete machine and boot disk");
  const removed = await machine.remove(vm, { disks: "boot" });
  check(removed.removed === vm.id, "wrong machine removed");
}

// Capture first creates a pending point. Check the refusal for this
// exact point in the worker journal and cancel it before unmark.
async function refusedCapture(vm: OciMachine) {
  trace("capture while marked");
  const point = await machine.capture(vm);
  check(point.of === vm.id && !point.ready && /^pnt_[a-zA-Z0-9_-]+$/.test(point.id),
    "unexpected marked point");
  await action(vm, "refusal-" + point.id);
  trace("check pending point");
  const pending = await client.point.get(point);
  check(!pending.ready && pending.of === vm.id, "marked capture completed");
  check((await machine.get(vm)).phase === "running", "marked guest stopped");
  trace("cancel pending point");
  await client.point.remove(point);
  check(!(await client.point.list()).some(p => p.id === point.id), "point still present");
  console.log("pending point removed after worker refusal");
}

async function compare(trial: "continuity" | "refusal" | "rewind") {
  const continuity = trial === "continuity";
  const short = trial !== "rewind";
  const initial = await usage(client, trial + "-before", short ? 12 : 72);
  const vm = await create(short ? trial : "manual");
  await selected(vm, "manual");
  await exec(vm, "echo marked > /tmp/mulligan && sync");
  const bootId = "cat /proc/sys/kernel/random/boot_id";
  const original = short ? await exec(vm, bootId) : "";
  const child = ssh(vm.id, "orders");
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  async function order(verb: string) {
    trace("order", verb);
    if (verb !== "ready") child.stdin.write(verb + "\n");
    const line = await lines.next();
    check(!line.done && line.value.startsWith(verb === "ready" ? "ready " : verb + " ok "), verb + " failed");
    trace("reply", line.value);
    return line.value;
  }
  console.log(await order("ready"));
  console.log(await order("mark"));
  const us = (start: bigint) => Number((process.hrtime.bigint() - start) / 1000n);
  for (let run = 1; run <= (short ? 2 : 30); run++) {
    await exec(vm, `echo dirty-${run} > /tmp/mulligan && sync && test "$(cat /tmp/mulligan)" = dirty-${run}`);
    if (continuity && run === 1) {
      await action(vm, "probe");
      await action(vm, "restart");
      await ready(signal => exec(vm, bootId, signal), original);
      await exec(vm, 'test "$(cat /tmp/mulligan)" = dirty-1');
      console.log("same boot and dirty value after worker restart");
    }
    if (trial === "refusal" && run === 1) {
      await refusedCapture(vm);
      check(await exec(vm, bootId) === original, "capture changed boot ID");
      await exec(vm, 'test "$(cat /tmp/mulligan)" = dirty-1');
      console.log("same boot and dirty value after refused capture");
    }
    const start = process.hrtime.bigint();
    const response = await order("rewind");
    const returned_us = us(start);
    await exec(vm, 'test "$(cat /tmp/mulligan)" = marked');
    const checked_us = us(start);
    console.log(JSON.stringify({ run, returned_us, checked_us, response }));
    if (run % 10 === 0) await usage(client, "rewind-" + run);
  }
  console.log(await order("unmark"));
  child.stdin.end();
  check((await lines.next()).done === true, "trailing response");
  await kernel(vm);
  if (continuity) {
    trace("capture");
    const point = await machine.capture(vm, {}, waiting());
    trace("wait for point");
    await client.waitForReady(point);
    console.log("capture ready after unmark");
    trace("restore point");
    const from = await client.image.point(point);
    const fork = await machine.create({ name: "return-restored", from, devices: [] });
    trace("wait for restored guest");
    await machine.until(fork, "running", bounded());
    check(fork.id !== vm.id && await exec(fork, bootId) === original, "point did not carry the boot");
    await exec(fork, 'test "$(cat /tmp/mulligan)" = marked');
    console.log("fork restored boot and synced pre-mark file");
    await kernel(fork);
    await remove(fork);
    trace("delete point");
    await client.point.remove(point);
  }
  await remove(vm);
  await action(vm, "release");
  if (short) {
    check(await usage(client, trial + "-after") === initial, "pool did not return to baseline");
  } else await usage(client, "rewind-after");
}

async function session() {
  const initial = await usage(client, "loop-before", 32);
  const witness = await create("neighbour");
  const token = await exec(witness, "echo present > /tmp/witness; cat /proc/sys/kernel/random/boot_id");
  await writeFile(root + "/witness", token, { mode: 0o600, flag: "wx" });
  const vm = await create("loop", true, "/bin/sh /opt/work/boot.sh");
  trace("upload pytest");
  await machine.fs.write(vm, "/jobs.tgz", await readFile(root + "/jobs.tgz"));
  await exec(vm, "cd / && tar -xzf /jobs.tgz && sync && test -x /mulligan-agent && test -f /opt/work/boot.sh");
  await selected(vm, "commands");
  await neighbour();
  await action(vm, "loop");
  await exec(vm, 'timeout 15 sh -c "until test -s /tmp/finished; do sleep 0.05; done" && test "$(cat /tmp/finished)" = done');
  console.log("session teardown verified");
  await kernel(vm);
  await neighbour();
  await remove(vm);
  await action(vm, "release");
  await neighbour();
  await kernel(witness);
  await remove(witness);
  check(await usage(client, "loop-after") === initial, "pool did not return to baseline");
}

try {
  trace("begin", mode);
  if (mode === "loop") {
    await session();
  } else if (mode === "prepare") {
    const witness = await create("neighbour");
    const token = await exec(witness, "echo present > /tmp/witness; cat /proc/sys/kernel/random/boot_id");
    await writeFile(root + "/witness", token, { mode: 0o600, flag: "wx" });
    const vm = await create("commands", true);
    for (const [name, dest] of [["mulligan-agent", "/mulligan-agent"], ["job.sh", "/job"]] as const) {
      trace("install", name);
      await machine.fs.write(vm, dest, await readFile(root + "/" + name), { mode: 0o755 });
    }
    await exec(vm, "test -x /mulligan-agent && test -r /job && test -c /dev/mem && sync");
    await selected(vm, "commands");
    await neighbour();
  } else if (mode === "commands") {
    await action(await find("commands"), "run");
    await neighbour();
  } else if (mode === "capture") {
    const vm = await find("commands");
    await kernel(vm);
    trace("capture");
    const point = await machine.capture(vm, {}, waiting());
    trace("wait for point");
    await client.waitForReady(point);
    console.log("capture ready after unmark");
    trace("delete point");
    await client.point.remove(point);
    await remove(vm);
    await action(vm, "release");
    await neighbour();
  } else if (mode === "finish") {
    await neighbour();
    await kernel(await find("neighbour"));
    await remove(await find("neighbour"));
  } else if (mode === "continuity" || mode === "refusal" || mode === "rewind") {
    await compare(mode);
  } else {
    throw new Error("unknown case");
  }
  trace("complete", mode);
} catch (error) {
  failed(error);
} finally {
  trace("close");
  await client.close().catch(failed);
}
process.exit(0);
