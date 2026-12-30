import { MachineLost } from "./errors.ts";
import { Tool, within } from "./tool.ts";

export { MachineLost, MulliganError } from "./errors.ts";

/** The most output that one reply keeps. */
const LIMIT = 262144;

export interface Paths {
  /** The directory of the VMMs' order sockets. */
  orders?: string;
  /** The private directory of the rewind settings and run sockets. */
  rewindDir?: string;
  /** The control tool, our virtax fork's `rewind` example. `install/worker.sh` installs it as `virtax-rewind`. */
  control?: string;
  /** The runner, `mulligan-host`. */
  host?: string;
}

/** One job's result. Only the outcome `pass` is a success. */
export interface Reply {
  /** `pass`, `exit-N`, `signal-N`, `io-N`, `timeout` or `crash`. */
  outcome: string;
  /** Leading bytes of output that were dropped. */
  omitted: number;
  output: Buffer;
  /** The job and the return after it. */
  elapsedUs: number;
}

/** A live mark. After an error the machine must be thrown away. */
export class Mark {
  readonly #tool: Tool;
  readonly #ms: number;
  #last: Promise<unknown> = Promise.resolve();
  #over = false;

  /** @internal */
  constructor(tool: Tool, ms: number) {
    this.#tool = tool;
    this.#ms = ms;
  }

  /** Return to the mark. Gives the number of pages thrown away. */
  rewind(): Promise<number> {
    return this.order("rewind");
  }

  /** @internal */
  get over(): boolean {
    return this.#over;
  }

  /** @internal */
  order(verb: "ready" | "mark" | "rewind" | "unmark"): Promise<number> {
    // One order at a time, also when a caller forgets to await.
    const next = this.#last.then(() => this.#order(verb));
    this.#last = next.catch(() => {});
    return next;
  }

  async #order(verb: string): Promise<number> {
    if (this.#over) throw new MachineLost("the mark is over or lost, throw the machine away");
    if (verb !== "ready") this.#tool.send(`${verb}\n`);
    const line = await within(this.#tool.line(4096), this.#ms, () => {
      this.close();
      return new MachineLost(`no answer to ${verb} in ${this.#ms} ms`);
    });
    const want = verb === "ready" ? /^ready .+\n$/ : new RegExp(`^${verb} ok released=(\\d+)\\n$`);
    const found = want.exec(line);
    if (!found) {
      this.close();
      const said = await this.#tool.reason();
      throw new MachineLost(said ? `${verb} failed: ${said}` : `${verb} failed`);
    }
    return Number(found[1] ?? 0);
  }

  /** @internal No order leaves after this. */
  close(kill = true): void {
    this.#over = true;
    if (kill) this.#tool.kill();
  }
}

/** A run of jobs, each from the mark. */
export class Jobs {
  readonly #tool: Tool;
  #last: Promise<unknown> = Promise.resolve();
  #seq = 0;
  #lost = false;
  #allPassed = true;

  /** @internal */
  constructor(tool: Tool) {
    this.#tool = tool;
  }

  /** Run one job. `text` replaces `{test}` in the command. */
  request(text: string): Promise<Reply> {
    if (!text || /[\r\n\0]/.test(text)) {
      return Promise.reject(new TypeError("expected one trial per line"));
    }
    // The next line must not leave before the whole reply is read.
    const next = this.#last.then(() => this.#request(text));
    this.#last = next.catch(() => {});
    return next;
  }

  async #request(text: string): Promise<Reply> {
    if (this.#lost) throw new MachineLost("the run is over or lost, throw the machine away");
    this.#tool.send(`${text}\n`);
    const header = await this.#tool.line(128);
    if (!header) {
      this.#lost = true;
      throw new MachineLost((await this.#tool.reason()) || "controller closed without a result");
    }
    const found = /^(\d{1,15}) (\S+) (\d{1,15}) (\d{1,15}) (\d{1,15})\n$/.exec(header);
    if (!found) throw this.#broken("malformed reply");
    const [, seq, outcome = "", omitted, length, elapsed] = found;
    this.#seq += 1;
    if (Number(seq) !== this.#seq || Number(length) > LIMIT) {
      throw this.#broken("misdirected reply");
    }
    const output = await this.#tool.bytes(Number(length));
    if (output.length !== Number(length)) throw this.#broken("truncated reply");
    this.#allPassed &&= outcome === "pass";
    return { outcome, omitted: Number(omitted), output, elapsedUs: Number(elapsed) };
  }

  #broken(reason: string): MachineLost {
    // Bytes of this reply may still be in the pipe. Reading on could
    // hand one job's output to the next.
    this.#lost = true;
    return new MachineLost(reason);
  }

  /** @internal The host also ends with 1 when some job did not pass. */
  async finish(check: boolean): Promise<void> {
    await this.#last;
    this.#lost = true;
    const code = await this.#tool.end(20_000);
    if (check && code !== (this.#allPassed ? 0 : 1)) {
      throw new MachineLost((await this.#tool.reason()) || "controller closed without a result");
    }
  }
}

/** One prepared machine, by its ID, from the worker that runs it. */
export class Machine {
  readonly id: string;
  readonly #paths: Required<Paths>;

  constructor(id: string, paths: Paths = {}) {
    if (!/^mch_[a-zA-Z0-9_-]+$/.test(id)) {
      throw new TypeError("expected a machine ID");
    }
    this.id = id;
    this.#paths = {
      orders: "/run/virtax/vmm",
      rewindDir: "/run/virtax/rewind",
      control: "virtax-rewind",
      host: "mulligan-host",
      ...paths,
    };
  }

  /**
   * Mark now, call `use` and unmark, for a machine set to `manual`.
   * Unmarking keeps whatever the machine did since the last rewind.
   */
  async marked<T>(use: (mark: Mark) => Promise<T>, options: { timeoutMs?: number } = {}): Promise<T> {
    const ms = options.timeoutMs ?? 60_000;
    const tool = new Tool(this.#paths.control, [this.#paths.orders, this.id]);
    const mark = new Mark(tool, ms);
    try {
      await mark.order("ready");
      await mark.order("mark");
      let result: T;
      try {
        result = await use(mark);
      } catch (error) {
        // Give the mark back, but report the first error.
        if (!mark.over) await mark.order("unmark").catch(() => {});
        throw error;
      }
      await mark.order("unmark");
      mark.close(false);
      if ((await tool.end(ms)) !== 0) {
        throw new MachineLost((await tool.reason()) || "the control tool failed after unmark");
      }
      return result;
    } finally {
      mark.close();
    }
  }

  /**
   * One job per request, each from the mark, for a machine set to
   * `commands`. `{test}` in the command becomes the text of the request.
   */
  async jobs<T>(
    command: readonly string[],
    use: (jobs: Jobs) => Promise<T>,
    options: { timeoutSeconds?: number } = {},
  ): Promise<T> {
    const socket = `${this.#paths.rewindDir}/${this.id}.run`;
    return runJobs(this.#paths.host, ["--socket", socket], command, use, options);
  }
}

/** @internal The tests use it with the runner's `--offline` transport. */
export async function runJobs<T>(
  host: string,
  transport: readonly string[],
  command: readonly string[],
  use: (jobs: Jobs) => Promise<T>,
  options: { timeoutSeconds?: number } = {},
): Promise<T> {
  const timeout = String(options.timeoutSeconds ?? 30);
  const tool = new Tool(host, ["run", ...transport, "--each", "-", "--timeout", timeout, "--", ...command]);
  const jobs = new Jobs(tool);
  let result: T;
  try {
    result = await use(jobs);
  } catch (error) {
    await jobs.finish(false).catch(() => {});
    throw error;
  }
  await jobs.finish(true);
  return result;
}
