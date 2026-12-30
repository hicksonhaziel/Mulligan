// Run beside the SDK examples in an isolated, single-node install.
import { ready, trace } from "./ready.js";
import { boot as bootDisk, copies, removeUnused, usage } from "./pool.js";
import { spawn } from "node:child_process";
import { readFile, rm, writeFile } from "node:fs/promises";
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

async function exec(vm: OciMachine, command: string, signal?: AbortSignal, timeout = 20) {
  trace("exec", command);
  const answer = await machine.exec(vm, ["sh", "-ec", command], { timeout, ...(signal ? { signal } : {}) });
  trace("exec returned", answer.code);
  const output = new TextDecoder().decode(answer.output);
  if (answer.code !== 0) trace("guest said", output.slice(-400));
  check(answer.code === 0, "guest command failed");
  return output;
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

function ssh(id: MachineId, op: string, more: MachineId[] = []) {
  check(more.every(name => /^mch_[a-zA-Z0-9_-]+$/.test(name)), "unexpected fork ID");
  check(/^mch_[a-zA-Z0-9_-]+$/.test(id), "unexpected machine ID");
  return spawn("ssh", ["-o", "BatchMode=yes", "phase0-lab", "sudo", "-n", "~/p6/ops", op, id, ...more],
    { stdio: ["pipe", "pipe", "inherit"] });
}

async function action(vm: OciMachine, op: string, more: MachineId[] = []) {
  const label = op.split("-pnt_")[0]!;
  trace("action", label);
  const child = ssh(vm.id, op, more);
  child.stdin.end();
  child.stdout.pipe(process.stdout, { end: false });
  const code = await new Promise(resolve => child.on("close", resolve));
  trace("action complete", label, code);
  check(code === 0, label + " failed");
}

async function create(role: string, commands = false, app = "/mulligan-agent serve") {
  trace("image", role);
  const from = await client.image.oci("docker.io/library/alpine:3.24");
  const boot = `if grep -q 'mulligan.commands=3' /proc/cmdline; then ${app.includes("exec ") ? app : "exec " + app}; fi; exec /bin/sleep 3600`;
  trace("create", role);
  const vm = await machine.create({
    name: "return-" + role, from, cpus: 1, memory: GiB(1),
    most: { cpus: 1, memory: GiB(1) }, devices: [],
    command: commands ? ["/bin/sh"] : ["/bin/sleep"],
    args: commands ? ["-ec", boot] : ["21600"],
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

// A machine that takes one command batch, with these files inside.
async function jobs(role: string, files: Record<string, string>, app?: string) {
  const vm = await create(role, true, app);
  for (const [name, dest] of Object.entries(files)) {
    trace("install", name);
    await machine.fs.write(vm, dest, await readFile(root + "/" + name), { mode: 0o755 });
  }
  await exec(vm, "test -x /mulligan-agent && test -r /job && test -c /dev/mem && sync");
  await selected(vm, "commands");
  return vm;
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

async function compare(trial: "continuity" | "refusal" | "rewind" | "client") {
  const continuity = trial === "continuity";
  const short = trial !== "rewind";
  const initial = await usage(client, trial + "-before", short ? 12 : 72);
  const vm = await create(short ? trial : "manual");
  await selected(vm, "manual");
  await exec(vm, "echo marked > /tmp/mulligan && sync");
  const bootId = "cat /proc/sys/kernel/random/boot_id";
  const original = short ? await exec(vm, bootId) : "";
  const child = ssh(vm.id, trial === "client" ? "client" : "orders");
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

async function preparePoint(app: string, count: number) {
  const first = await usage(client, "point-before", 96);
  await writeFile(root + "/baseline", String(first), { flag: "wx" });
  await witnessed();
  const vm = await create("source", true, "/bin/sh /opt/work/" + app);
  trace("upload ORM payload");
  await machine.fs.write(vm, "/jobs.tgz", await readFile(root + "/orm.tgz"));
  await exec(vm, "cd / && tar -xzf /jobs.tgz && sync && test -x /mulligan-agent && test -f /opt/work/" + app, undefined, 120);
  await selected(vm, "source");
  await exec(vm, 'timeout 110 sh -c "until test -s /tmp/session.ready; do sleep 0.05; done" && sync', undefined, 120);
  const list = await exec(vm, "cat /tmp/session.ready");
  check(JSON.parse(list).length === count, "unexpected pytest collection");
  const boot = await exec(vm, "cat /proc/sys/kernel/random/boot_id");
  await writeFile(root + "/source.status", JSON.stringify([list, boot]), { flag: "wx" });
  await kernel(vm);
  trace("capture prepared source");
  const point = await machine.capture(vm, {}, waiting());
  check(point.ready && point.of === vm.id, "expected the prepared point");
  await writeFile(root + "/source.point", point.id, { flag: "wx" });
  await stop(vm);
  await action(vm, "release");
  await neighbour();
  console.log("prepared point ready, source stopped");
  await usage(client, "point-held");
}

// A neighbour sleeps for a limited time. Replace it before a long run.
async function renew() {
  await neighbour();
  await remove(await find("neighbour"));
  await rm(root + "/neighbour.id");
  await rm(root + "/witness");
  await witnessed();
}

async function witnessed() {
  const witness = await create("neighbour");
  const token = await exec(witness, "echo present > /tmp/witness; cat /proc/sys/kernel/random/boot_id");
  await writeFile(root + "/witness", token, { mode: 0o600, flag: "wx" });
}

async function disconnect(vm: OciMachine) {
  const host = ssh(vm.id, "disconnect");
  const end = new Promise(resolve => host.on("close", resolve));
  const lines = createInterface({ input: host.stdout })[Symbol.asyncIterator]();
  try {
    check((await lines.next()).value === "waiting for witness", "controller failed to start");
    await exec(vm, 'timeout 10 sh -c "until test -f /tmp/running; do sleep 0.05; done"');
    trace("guest started item 505");
    host.stdin.end("running\n");
    for (const expected of ["controller ended before result", "abandoned run", "probe refused"]) {
      const line = (await lines.next()).value as string;
      check(line === expected, "missing " + expected);
      console.log(line);
    }
    check(await end === 0, "disconnect control failed");
  } finally {
    host.stdin.end();
  }
}

async function prepared() {
  const source = await find("source");
  const id = await readFile(root + "/source.point", "utf8");
  const point = (await client.point.list({ of: source })).find(p => p.id === id);
  if (!point?.ready || point.kind !== "oci" || !/^pnt_[a-zA-Z0-9_-]+$/.test(id))
    throw new Error("missing prepared point");
  return { source, id, point };
}

// The whole suite, one fork per order. A plain fork has no mark and no
// scratch disk and runs its order in one process. Orders in one call run
// side by side, so only a call with a single order gives a fair time.
// In the spread arm all forks share the tests of one order.
async function suite(arm: string, orders: string[], extra: string) {
  const { source, id, point } = await prepared();
  const initial = await usage(client, arm + "-before", orders.length * 24);
  const [nodes, boot] = JSON.parse(await readFile(root + "/source.status", "utf8"));
  const plain = arm === "plain";
  if (!plain) await action(source, "large-" + id);
  const machines: [string, OciMachine][] = [];
  for await (const from of copies(orders.length, () => client.image.point(point, bounded()))) {
    const order = orders[machines.length]!;
    const fork = await machine.create({ name: "return-" + arm + "-" + order, from, devices: [] });
    check(fork.id !== source.id && bootDisk(fork) === from.disk, "different machine or disk");
    machines.push([order, fork]);
    await machine.until(fork, "running", bounded());
    check(await exec(fork, "cat /proc/sys/kernel/random/boot_id") === boot, "fresh boot instead of resume");
    check(await exec(fork, "cat /tmp/session.ready") === nodes, "different collection on fork");
  }
  if (!plain) await action(source, "forget-" + id);
  await neighbour();
  const finished = 'test -s /tmp/finished && cat /tmp/finished || echo waiting';
  if (arm === "spread") {
    for (const [, vm] of machines) await exec(vm, "touch /tmp/begin");
    await action(machines[0]![1], "spread-" + extra, machines.slice(1).map(([, vm]) => vm.id));
  }
  const results = await Promise.allSettled(machines.map(async ([order, vm]) => {
    const began = performance.now();
    if (plain) {
      await machine.fs.write(vm, "/tmp/order", await readFile(root + "/order-" + order + ".json"));
      await exec(vm, "mv /tmp/order /tmp/plain");
    } else if (arm !== "spread") {
      await exec(vm, "touch /tmp/begin");
      await action(vm, [arm, order, extra].join("-"));
    }
    while ((await exec(vm, finished)).trim() !== "done") {
      check(performance.now() - began < 5_400_000, "order did not finish");
      await new Promise(resolve => setTimeout(resolve, plain ? 5000 : 200));
    }
    if (plain) {
      const [start, end] = (await exec(vm, "cat /opt/work/started /opt/work/ended")).trim().split("\n").map(Number);
      await writeFile(root + "/plain-" + order + ".json", await machine.fs.read(vm, "/opt/work/result"), { flag: "wx" });
      console.log("plain order", order, "guest seconds", (end! - start!).toFixed(2));
    }
    await kernel(vm);
  }));
  for (const result of results) if (result.status === "rejected") throw result.reason;
  for (const [, vm] of machines) {
    await remove(vm);
    if (!plain) await action(vm, "release");
  }
  await neighbour();
  check(await usage(client, arm + "-after") === initial, "pool did not return to prepared baseline");
}

// Ordinary machines with no mark and no rewind setting. Every guest
// stores to 20,000 new pages from the same second on.
async function pages(count: number) {
  const initial = await usage(client, "pages-before", count * 2);
  const machines: OciMachine[] = [];
  for (let i = 1; i <= count; i++) {
    const vm = await create("pages-" + count + "-" + i + "-" + Date.now());
    await machine.fs.write(vm, "/pages", await readFile(root + "/pages"), { mode: 0o755 });
    machines.push(vm);
  }
  await action(machines[0]!, "faults");
  const at = Math.floor(Date.now() / 1000) + 5;
  const lines = await Promise.all(machines.map(vm => exec(vm, "/pages " + at, undefined, 100)));
  await action(machines[0]!, "faults");
  const rows = lines.map(text => text.trim().split("\n").map(line => line.split(" ").map(BigInt)));
  for (const pass of [0, 1]) {
    const starts = rows.map(row => row[pass]![1]!), ends = rows.map(row => row[pass]![2]!);
    const first = starts.reduce((a, b) => a < b ? a : b), last = ends.reduce((a, b) => a > b ? a : b);
    const each = rows.map(row => Number(row[pass]![2]! - row[pass]![1]!) / 1e6);
    console.log(JSON.stringify({ machines: count, pass: pass + 1, pages: 20000 * count,
      together_ms: Number(last - first) / 1e6, each_ms: each }));
  }
  for (const vm of machines) { await kernel(vm); await remove(vm); }
  check(await usage(client, "pages-after") === initial, "pool did not return to baseline");
}

async function forks(trial: string, count: number) {
  const { source, id, point } = await prepared();
  const initial = await usage(client, trial + "-before", count * 6);
  const [nodes, boot] = JSON.parse(await readFile(root + "/source.status", "utf8"));
  const machines: OciMachine[] = [];
  const begin = performance.now();
  await action(source, (trial === "space" ? "small-" : "follow-") + id);
  for await (const from of copies(count, () => client.image.point(point, bounded()))) {
    const i = machines.length;
    trace("restore", i + 1);
    const fork = await machine.create({ name: "return-" + trial + "-" + (i + 1), from, devices: [] });
    check(!machines.some(vm => vm.id === fork.id) && fork.id !== source.id, "reused machine");
    check(bootDisk(fork) === from.disk, "different boot disk");
    machines.push(fork);
    await machine.until(fork, "running", bounded());
    check(await exec(fork, "cat /proc/sys/kernel/random/boot_id") === boot, "fresh boot instead of resume");
    check(await exec(fork, "cat /tmp/session.ready") === nodes, "different collection on fork");
    await kernel(fork);
  }
  await action(source, "forget-" + id);
  console.log("restored", count, "forks with same boot and collection in ms", (performance.now()-begin).toFixed(1));
  await neighbour();
  if (trial === "orphan") {
    const fork = machines[0]!;
    const disk = bootDisk(fork);
    await exec(fork, 'echo disposable > /opt/work/orphan && sync && test "$(cat /opt/work/orphan)" = disposable');
    await stop(fork);
    const removed = await machine.remove(fork);
    check(removed.removed === fork.id, "wrong fork deleted");
    await action(fork,"release");
    check(await usage(client, "orphan-retained") > initial, "retained disk not detected");
    console.log("pool caught retained boot disk");
    await removeUnused(client,disk);
  } else {
    if (trial.startsWith("page")) for (const vm of machines)
      await machine.fs.write(vm, "/opt/work/pages", await readFile(root + "/pages"), { mode: 0o755 });
    for (const vm of machines) await exec(vm, "touch /tmp/begin");
    if (trial === "disconnect") await disconnect(machines[0]!);
    else await action(machines[0]!, trial, machines.slice(1).map(vm => vm.id));
    console.log("through controller exit ms", (performance.now()-begin).toFixed(1));
    for (const vm of machines) {
      if (trial !== "disconnect") {
        await exec(vm, 'timeout 60 sh -c "until test -s /tmp/finished; do sleep 0.05; done" && test "$(cat /tmp/finished)" = done', undefined, 70);
        await kernel(vm);
      }
      await remove(vm);
      await action(vm,"release");
    }
  }
  await neighbour();
  check(await usage(client, trial + "-after") === initial, "pool did not return to prepared baseline");
}

async function retire() {
  const source = await find("source");
  const id = await readFile(root + "/source.point", "utf8");
  const point = (await client.point.list({ of: source })).find(p => p.id === id);
  if (!point) throw new Error("missing source point");
  trace("delete prepared point");
  await client.point.remove(point);
  check(source.phase === "stopped", "expected stopped source");
  const removed = await machine.remove(source, { disks: "boot" });
  check(removed.removed === source.id,"unexpected deletion");
  await neighbour();
  const witness = await find("neighbour");
  await kernel(witness);
  await remove(witness);
  const first = Number(await readFile(root + "/baseline", "utf8"));
  check(await usage(client, "point-after") === first, "pool did not return to initial baseline");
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
  if (mode === "seed") {
    await preparePoint("orm.sh", 577);
  } else if (mode === "suiteseed") {
    await preparePoint("suite.sh", 2579);
  } else if (mode === "plain" || mode === "rewound" || mode === "explain" || mode === "triage" || mode === "command") {
    const [orders, extra] = process.argv.slice(3);
    check(/^(file|\d+)(,(file|\d+))*$/.test(orders ?? "") && /^\d*$/.test(extra ?? ""), "expected orders");
    await suite(mode, orders!.split(","), extra ?? "");
  } else if (mode === "spread") {
    const [width, extra] = process.argv.slice(3);
    check(/^[1-8]$/.test(width ?? "") && /^(file|\d+)-\d+-\d+$/.test(extra ?? ""), "expected width and order");
    await suite(mode, Array.from({ length: Number(width) }, (_, i) => String(i + 1)), extra!);
  } else if (mode === "renew") {
    await renew();
  } else if (mode === "pages") {
    await pages(Number(process.argv[3]));
  } else if (mode && ["hunt", "one", "eight", "longone", "longeight", "waitone", "waiteight", "pageone", "pageeight", "space", "shared", "disconnect", "orphan"].includes(mode)) {
    await forks(mode, mode === "hunt" || mode === "shared" ? 2 : mode.endsWith("eight") ? 8 : 1);
  } else if (mode === "retire") {
    await retire();
  } else if (mode === "loop") {
    await session();
  } else if (mode === "prepare") {
    const witness = await create("neighbour");
    const token = await exec(witness, "echo present > /tmp/witness; cat /proc/sys/kernel/random/boot_id");
    await writeFile(root + "/witness", token, { mode: 0o600, flag: "wx" });
    await jobs("commands", { "mulligan-agent": "/mulligan-agent", "job.sh": "/job" });
    await neighbour();
  } else if (mode === "commands") {
    await action(await find("commands"), "run");
    await neighbour();
  } else if (mode === "clientrun") {
    const vm = await find("commands");
    await action(vm, mode);
    await kernel(vm);
    await remove(vm);
    await action(vm, "release");
    await neighbour();
  } else if (mode === "limit") {
    const trial = process.argv[3];
    check(trial === "tiny" || trial === "prove", "expected tiny or prove");
    const initial = await usage(client, "limit-before", 12);
    const machines: OciMachine[] = [];
    for (let n = 1; n <= (trial === "tiny" ? 1 : 4); n++)
      machines.push(await jobs(`limit-${trial}-${n}`, { "mulligan-agent": "/mulligan-agent", "job.sh": "/job", pages: "/pages" }));
    await action(machines[0]!, "limit-" + trial, machines.slice(1).map(vm => vm.id));
    for (const vm of machines) {
      await kernel(vm);
      await remove(vm);
      await action(vm, "release");
    }
    check(await usage(client, "limit-after") === initial, "pool did not return to baseline");
  } else if (mode === "faults") {
    // One machine for each planted mistake. A refused return leaves its
    // machine parked, so no command can run in it afterwards.
    const group = process.argv[3]!;
    const count = { prove: 10, plain: 10, scratch: 1, other: 3, flush: 2 }[group];
    if (!count) throw new Error("expected prove, plain, scratch, other or flush");
    const initial = await usage(client, "faults-before", count * 3);
    const files: Record<string, string> = { "mulligan-agent": "/mulligan-agent", "look.sh": "/look", "job.sh": "/job" };
    // Both disk trials come first in their group.
    const quiet = group === "scratch" || group === "other" ? "mount -o remount,ro / && exec /mulligan-agent serve" : undefined;
    // A session that moves its pages is already waiting at the mark.
    const moving = "/remap /tmp/remap.sock & until test -S /tmp/remap.sock; do sleep 0.1; done; exec /mulligan-agent serve";
    if (group === "flush") files.remap = "/remap";
    const all = group === "flush" ? moving : undefined;
    const machines = [await jobs(`fault-${group}-1`, files, quiet ?? all)];
    machines.push(...await Promise.all(Array.from({ length: count - 1 }, (_, i) => jobs(`fault-${group}-${i + 2}`, files, all))));
    await action(machines[0]!, "faults-" + group, machines.slice(1).map(vm => vm.id));
    for (const vm of machines) {
      await remove(vm);
      await action(vm, "release");
    }
    check(await usage(client, "faults-after") === initial, "pool did not return to baseline");
  } else if (mode === "long") {
    const trial = process.argv[3]!;
    const vm = await jobs("long-" + trial, { "mulligan-agent": "/mulligan-agent", "job.sh": "/job", pages: "/pages" });
    await action(vm, "long-" + trial);
    await kernel(vm);
    await remove(vm);
    await action(vm, "release");
  } else if (mode === "load") {
    // The same page writes for 300 s, on the original build without marks
    // and on ours with a return after each job.
    const ours = process.argv[3] === "ours";
    check(ours || process.argv[3] === "stock", "expected ours or stock");
    const machines = await Promise.all(Array.from({ length: 6 }, async (_, i) => {
      const role = `load-${process.argv[3]}-${i + 1}`;
      if (ours) return jobs(role, { "mulligan-agent": "/mulligan-agent", "job.sh": "/job", pages: "/pages" });
      const vm = await create(role);
      await machine.fs.write(vm, "/pages", await readFile(root + "/pages"), { mode: 0o755 });
      return vm;
    }));
    await action(machines[0]!, "timer");
    if (ours) await action(machines[0]!, "load", machines.slice(1).map(vm => vm.id));
    else {
      const loop = "end=$(($(date +%s)+300)); n=0; while test $(date +%s) -lt $end; do /pages 0 >/dev/null; n=$((n+1)); done; echo $n";
      const counts = await Promise.all(machines.map(vm => exec(vm, loop, undefined, 330)));
      console.log("jobs", counts.map(n => n.trim()).join(" "));
    }
    await action(machines[0]!, "timer");
    for (const vm of machines) {
      await kernel(vm);
      await remove(vm);
      if (ours) await action(vm, "release");
    }
  } else if (mode === "scenes") {
    const vm = await create("scenes", true, "/bin/sh /opt/work/heavy.sh");
    await machine.fs.write(vm, "/jobs.tgz", await readFile(root + "/orm.tgz"));
    await exec(vm, "cd / && tar -xzf /jobs.tgz && rm /jobs.tgz && rm -rf /opt/orm", undefined, 120);
    for (const [name, dest] of [["heavy.sh", "/opt/work/heavy.sh"], ["scene.sh", "/scene"], ["mulligan-agent", "/mulligan-agent"]] as const)
      await machine.fs.write(vm, dest, await readFile(root + "/" + name), { mode: 0o755 });
    await exec(vm, "sync");
    await selected(vm, "commands");
    await exec(vm, 'timeout 60 sh -c "until test -s /tmp/heavy-ready; do sleep 0.1; done"', undefined, 70);
    await action(vm, "scenes");
    await kernel(vm);
    await remove(vm);
    await action(vm, "release");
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
  } else if (mode === "continuity" || mode === "refusal" || mode === "rewind" || mode === "client") {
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
