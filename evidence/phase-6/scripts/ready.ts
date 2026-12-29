import { setTimeout as delay } from "node:timers/promises";
import { VirtaxError } from "virtax";

export function trace(...args: unknown[]) {
  console.error(new Date().toISOString(), ...args);
}

// The worker can have a PID before it listens. Use one monotonic budget
// for every attempt, including an in-flight exec and time between calls.
export async function ready(
  ask: (signal: AbortSignal) => Promise<string>,
  original: string,
  budgetMs = 30_000,
) {
  if (!original.trim()) throw new Error("empty original boot ID");
  const controller = new AbortController();
  const start = performance.now();
  const timeout = new Error("worker readiness deadline expired");
  let tries = 0;
  let timer: ReturnType<typeof setTimeout>;
  const deadline = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      reject(timeout);
      controller.abort(timeout);
    }, budgetMs);
  });
  const elapsed = () => performance.now() - start;
  try {
    while (elapsed() < budgetMs) {
      trace("restart exec", ++tries);
      try {
        const answer = await Promise.race([ask(controller.signal), deadline]);
        if (elapsed() >= budgetMs) throw timeout;
        if (answer !== original) throw new Error("restart changed guest boot ID");
        return;
      } catch (error) {
        if (!(error instanceof VirtaxError && error.failure.code === "unreachable")) throw error;
        trace("restart exec unreachable", tries);
        await Promise.race([delay(100), deadline]);
      }
    }
    throw timeout;
  } finally {
    clearTimeout(timer!);
    trace("restart exec finished", "tries=" + tries, "elapsed_ms=" + elapsed().toFixed(3));
  }
}
