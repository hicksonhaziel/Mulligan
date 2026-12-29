import { expect, test } from "bun:test";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { Client } from "virtax";
import { copies, inventory, removeUnused, usage } from "./pool.js";

test("cleanup checks ownership twice and keeps point disks", async () => {
  const disk = (id: string) => ({ id, ready: true });
  const original = [1, 2, 3].map(i => ({
    name: "phase0-" + i, phase: "stopped", wanted: "stopped", id: String(i),
    devices: [{ kind: "block", boot: true, disk: String(i) }],
  }));
  const free = [disk("dsk_snapshot"), disk("old"), { ...disk("base"), frozen: true }];
  const taken: string[] = [];
  let moved = false;
  const client = {
    machine: { list: (args?: { disk: string }) => args ? (moved ? original : []) : original },
    point: { list: () => [{ id: "point", disks: { boot: "dsk_snapshot" } }] },
    disk: {
      list: (args?: { unused: boolean }) => [
        ...args?.unused ? [] : original.map(vm => disk(vm.id)), ...free,
      ].filter(d => !taken.includes(d.id)),
      remove: (id: string) => taken.push(id),
    },
    cluster: { pool: () => ({
      volumes: [{ size: 256 * 2**26, by: [{}], used: (143 - 2 * taken.length) * 2**26 }],
      reserve: 64 * 2**26,
    }) },
  } as unknown as Client;
  const lab = await mkdtemp(join(tmpdir(), "pool-"));
  const prior = process.env.LAB_DIR;
  try {
    process.env.LAB_DIR = lab;
    await inventory(client, "list");
    await expect(usage(client, "low", 72)).rejects.toThrow("insufficient room");
    await expect(removeUnused(client, "dsk_snapshot")).rejects.toThrow("point disk");
    moved = true;
    await expect(inventory(client, "clean")).rejects.toThrow("attached disk");
    expect(taken).toEqual([]);
    moved = false;
    await inventory(client, "clean");
    expect(taken).toEqual(["old"]);
    await inventory(client, "verify");
  } finally {
    if (prior === undefined) delete process.env.LAB_DIR;
    else process.env.LAB_DIR = prior;
    await rm(lab, { recursive: true });
  }
});

test("each fork needs its own writable boot disk", async () => {
  let calls = 0;
  const disks = [];
  for await (const from of copies(8, async () => ({ disk: "copy-" + ++calls }))) {
    disks.push(from.disk);
  }
  expect(new Set(disks).size).toBe(8);
  expect(calls).toBe(8);
  const reused = copies(2, async () => ({ disk: "same" }));
  await reused.next();
  await expect(reused.next()).rejects.toThrow("reused boot disk");
});
