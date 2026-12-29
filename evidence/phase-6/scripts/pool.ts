// Measure allocations on the private, disposable single-worker install.
import { appendFile, readFile, writeFile } from "node:fs/promises";
import { setTimeout as delay } from "node:timers/promises";
import type { Client, DiskId, Machine } from "virtax";

const segment = 64 * 1024 ** 2;
function root() {
  const path = process.env.LAB_DIR;
  requireLab(path?.startsWith("/"), "set an absolute LAB_DIR");
  return path;
}

function requireLab(ok: unknown, reason: string): asserts ok {
  if (!ok) throw new Error(reason);
}

export function boot(vm: Machine): DiskId {
  const disks = vm.devices.filter(d => d.kind === "block");
  requireLab(disks.length === 1 && disks[0]?.boot, "expected one boot disk");
  return disks[0].disk;
}

export async function usage(client: Client, stage: string, need = 0) {
  const { volumes, reserve } = await client.cluster.pool();
  const [v] = volumes;
  requireLab(volumes.length === 1 && v && v.by.length === 1, "expected one pool and worker");
  const size = v.size / segment, used = v.used / segment, kept = reserve / segment;
  requireLab(size === 256 && kept === 64 && Number.isInteger(used), "unexpected pool geometry");
  const available = size - used - kept;
  const line = JSON.stringify({ stage, size, used, kept, available });
  await appendFile(root() + "/usage.log", line + "\n");
  console.error(line);
  requireLab(available >= need, "insufficient room above reserve");
  return used;
}

async function selection(client: Client) {
  const machines = await client.machine.list();
  requireLab(machines.length === 3 && machines.every(vm =>
    vm.name?.startsWith("phase0-") && vm.phase === "stopped" && vm.wanted === "stopped"),
    "expected the three stopped original machines");
  const points = await client.point.list();
  const protectedIds = new Set([...machines.map(boot), ...points.flatMap(p => Object.values(p.disks))]);
  const all = await client.disk.list();
  const unused = new Set((await client.disk.list({ unused: true })).map(d => d.id));
  const candidates = all.filter(d => unused.has(d.id) && !protectedIds.has(d.id) &&
    !d.frozen && !d.pinned && !d.doubtful && !d.lost && d.ready);
  const keep = all.filter(d => !candidates.includes(d)).map(d => d.id).sort();
  requireLab([...protectedIds].every(id => keep.includes(id)), "missing protected disk");
  return {
    original: machines.map(vm => [vm.id, boot(vm)]).sort(),
    points: points.map(p => p.id).sort(), keep, candidates: candidates.map(d => d.id).sort(),
  };
}

export async function inventory(client: Client, mode: string) {
  const used = await usage(client, mode);
  const manifest = root() + "/selection.json";
  const current = await selection(client);
  const { candidates, ...protectedSet } = current;
  if (mode === "list") {
    console.log("original", current.original.length, "points", current.points.length,
      "protected", current.keep.length, "unused writable", candidates.length);
    const disks = await client.disk.list();
    for (const [index, id] of candidates.entries()) {
      const disk = disks.find(d => d.id === id);
      requireLab(disk, "unused disk disappeared");
      const source = Object.keys(disk.from ?? {})[0] ?? "unknown";
      console.log("unused disk", index + 1, "from", source, "bytes", disk.size);
    }
    await writeFile(manifest, JSON.stringify(current), { mode: 0o600, flag: "wx" });
    return;
  }
  const saved = JSON.parse(await readFile(manifest, "utf8"));
  if (mode === "clean") {
    requireLab(JSON.stringify(current) === JSON.stringify(saved) && candidates.length,
      "missing candidates or changed inventory");
    for (const id of candidates) {
      await removeUnused(client, id);
    }
    console.log("removed", candidates.length);
  } else {
    requireLab(mode === "verify", "expected list, clean or verify");
  }
  const after = await selection(client);
  requireLab(JSON.stringify(after) === JSON.stringify({ ...saved, candidates: [] }),
    "inventory differs after cleanup");
  console.log("preserved", protectedSet.original.length, "machines and", after.keep.length, "disks");
  if (mode === "clean") {
    const end = performance.now() + 60_000;
    while (await usage(client, "reclaimed") >= used) {
      requireLab(performance.now() < end, "pool usage did not fall");
      await delay(1000);
    }
  }
}

export async function removeUnused(client: Client, id: DiskId) {
  const unused = (await client.disk.list({ unused: true })).find(d => d.id === id);
  requireLab(unused?.ready && !unused.frozen && !unused.pinned && !unused.doubtful && !unused.lost,
    "disk no longer eligible");
  requireLab(!(await client.machine.list({ disk: id })).length, "attached disk");
  requireLab(!(await client.point.list()).some(p => Object.values(p.disks).includes(id)), "point disk");
  await client.disk.remove(id);
}

// Each resume holds a writable disk. Never reuse one for another worker.
export async function* copies<T extends { readonly disk: string }>(count: number, copy: () => Promise<T>) {
  const used = new Set<string>();
  for (let i = 0; i < count; i++) {
    const from = await copy();
    requireLab(!used.has(from.disk), "reused boot disk");
    used.add(from.disk);
    yield from;
  }
}
