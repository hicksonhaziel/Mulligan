import { type ChildProcessWithoutNullStreams, spawn } from "node:child_process";
import { MachineLost } from "./errors.ts";

/** One local tool on three pipes. Its bytes are read in order, once. */
export class Tool {
  readonly #child: ChildProcessWithoutNullStreams;
  readonly #ended: Promise<number | null>;
  #held: Buffer = Buffer.alloc(0);
  #said = "";
  #closed = false;
  #wake: () => void = () => {};

  constructor(program: string, args: readonly string[]) {
    this.#child = spawn(program, args, { stdio: "pipe" });
    this.#child.stdout.on("data", (bytes: Buffer) => {
      this.#held = Buffer.concat([this.#held, bytes]);
      // Nobody asked for more than one reply. Stop a tool that floods.
      this.#child.stdout.pause();
      this.#wake();
    });
    this.#child.stderr.setEncoding("utf8").on("data", (text: string) => {
      this.#said = (this.#said + text).slice(-65536);
    });
    // A write to a tool that has ended shows as a missing reply.
    this.#child.stdin.on("error", () => {});
    this.#ended = new Promise((resolve) => {
      const done = (code: number | null) => {
        this.#closed = true;
        this.#wake();
        resolve(code);
      };
      this.#child.once("error", (error) => {
        this.#said ||= error.message;
        done(null);
      });
      this.#child.once("close", done);
    });
  }

  send(text: string): void {
    this.#child.stdin.write(text);
  }

  /** Bytes up to and with a newline, at most `limit`. Empty at the end. */
  async line(limit: number): Promise<string> {
    for (;;) {
      const at = this.#held.subarray(0, limit).indexOf(10);
      if (at >= 0) return this.#take(at + 1).toString("latin1");
      if (this.#held.length >= limit) return this.#take(limit).toString("latin1");
      if (!(await this.#more())) return this.#take(this.#held.length).toString("latin1");
    }
  }

  /** Exactly `count` bytes, or fewer if the tool ended first. */
  async bytes(count: number): Promise<Buffer> {
    while (this.#held.length < count && (await this.#more()));
    return this.#take(Math.min(count, this.#held.length));
  }

  /** Close the input and wait. A tool that stays is killed and lost. */
  async end(ms: number): Promise<number | null> {
    this.#child.stdin.end();
    this.#discard();
    return await within(this.#ended, ms, () => {
      this.kill();
      return new MachineLost("the tool did not end");
    });
  }

  kill(): void {
    this.#child.kill("SIGKILL");
  }

  /** What the tool wrote to its error output, once it has ended. */
  async reason(): Promise<string> {
    this.#discard();
    await this.#ended;
    return this.#said.trim();
  }

  /** Unread output would keep the pipe, and so the tool, open. */
  #discard(): void {
    this.#child.stdout.removeAllListeners("data").resume();
  }

  #take(count: number): Buffer {
    const bytes = this.#held.subarray(0, count);
    this.#held = this.#held.subarray(count);
    return bytes;
  }

  async #more(): Promise<boolean> {
    if (this.#closed) return false;
    const before = this.#held.length;
    await new Promise<void>((resolve) => {
      this.#wake = resolve;
      this.#child.stdout.resume();
    });
    return this.#held.length > before;
  }
}

export async function within<T>(work: Promise<T>, ms: number, late: () => Error): Promise<T> {
  let timer: NodeJS.Timeout | undefined;
  const limit = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(late()), ms);
  });
  try {
    return await Promise.race([work, limit]);
  } finally {
    clearTimeout(timer);
  }
}
