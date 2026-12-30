/**
 * Run a few jobs, each from the same marked instant. The third one panics
 * the guest's kernel, and the fourth must not notice.
 *
 *     sudo node examples/typescript/jobs.mts MACHINE
 *
 * The machine is selected as `commands` and runs `mulligan-agent serve`.
 * docs/notebook.md prepares one. It takes one run each time it starts.
 */
import { Machine } from "../../sdk/typescript/src/index.ts";

const script = `test ! -e /root/seen && touch /root/seen || exit 1
test "$1" != 3 || echo c > /proc/sysrq-trigger
echo "job $1 sees a clean disk"`;

const machine = new Machine(process.argv[2] ?? "");
await machine.jobs(["/bin/sh", "-c", script, "job", "{test}"], async (jobs) => {
  for (let number = 1; number <= 5; number += 1) {
    const reply = await jobs.request(String(number));
    const said = reply.outcome === "pass" ? reply.output.toString().trim() : "";
    console.log(`${reply.outcome} ${said} ${reply.elapsedUs} us`);
  }
});
