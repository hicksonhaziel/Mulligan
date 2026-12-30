/**
 * Change a file in a running machine, then take the machine back.
 *
 *     sudo node rewind.mts MACHINE
 *
 * Runs on the server that holds the machine. docs/install.md sets one up,
 * selected as `manual`. `vx` must be signed in for the user who runs this.
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { Machine } from "../../sdk/typescript/src/index.ts";

const machine = new Machine(process.argv[2] ?? "", { control: "/usr/local/bin/virtax-rewind" });
const guest = (script: string): string =>
  execFileSync("vx", ["machine", "exec", machine.id, "--", "sh", "-c", script], { encoding: "utf8" });

guest("echo before > /root/note; sync");
await machine.marked(async (mark) => {
  guest("echo after > /root/note; rm -rf /etc /usr; sync");
  const pages = await mark.rewind();
  console.log(`back at the mark, ${pages} pages thrown away`);
  assert.equal(guest("cat /root/note"), "before\n");
});
