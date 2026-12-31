// A recording of one real visit, played through the same code as a live one.
// demo/record.py makes them: every message of the server with its time.

export class Tape {
  constructor(tell) {
    this.tell = tell;
    this.on = false;
  }

  /** Play from the start, after `pause` ms. */
  async play(name, pause = 0) {
    this.stop();
    this.on = true;
    const turn = (this.turn = {});
    const { date, events } = await (await fetch(`recorded/${name}.json`)).json();
    if (this.turn !== turn) return;
    this.date = date;
    this.events = events;
    this.at = 0;
    this.timer = setTimeout(() => this.run(), pause);
  }

  /** Up to the moment where the visitor pressed Mulligan. It waits there. */
  run() {
    const { at, events } = this;
    if (at >= events.length) return;
    const [wait, event] = events[at];
    this.timer = setTimeout(() => {
      this.at += 1;
      if (event.kind === "press") return (this.held = true);
      this.tell(event);
      this.run();
    }, wait);
  }

  /** Mulligan. Whoever presses early does not see the rest of the disaster. */
  next() {
    const press = this.events?.findIndex(([, event], n) => n >= this.at - this.held && event.kind === "press");
    if (!(press >= 0)) return;
    clearTimeout(this.timer);
    this.held = false;
    this.at = press + 1;
    this.run();
  }

  stop() {
    clearTimeout(this.timer);
    this.on = this.held = false;
    this.turn = this.events = null;
  }
}
