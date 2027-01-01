import { $, count, node, read, sound, time } from "./ui.js";
import { Plan } from "./map.js";
import { Print } from "./files.js";
import { bootResult } from "./visit.js";
import { caption, printSlip, shareable } from "./slip.js";

const tabs = [...document.querySelectorAll("[data-view]")];
const panel = $("inspector");

export class Inspector {
  constructor(visit, press, type) {
    this.visit = visit;
    this.type = type;
    this.plan = new Plan($("plan"), $("name"));
    this.print = new Print($("dots"));
    this.ticks = Array.from({ length: 22 }, () => node("i"));
    $("disk-open").querySelector(".meter").append(...this.ticks);
    this.clear();
    for (const tab of tabs) tab.onclick = () => this.open(tab.dataset.view);
    $("dismiss").onclick = () => panel.close();
    $("undo").onclick = press;
    $("copy-result").onclick = () => copyResult(this.receipt, this);
    $("release").onclick = () => {
      panel.close();
      visit.end("release");
    };

    panel.addEventListener("click", (event) => {
      const rect = panel.getBoundingClientRect();
      const { clientX: x, clientY: y } = event;
      if (event.target === panel && (x < rect.left || x > rect.right || y < rect.top || y > rect.bottom)) panel.close();
    });
    new ResizeObserver(() => this.fit()).observe($("terminal"));
  }

  open(view) {
    this.view = view;
    for (const tab of tabs) {
      const name = tab.dataset.view;
      tab.setAttribute("aria-pressed", name === view);
      $(name + "-view").hidden = name !== view;
    }
    if (!panel.open) panel.showModal();
    if (view === "map") this.plan.lay();
    if (view === "terminal") this.shell();
    if (view === "receipt") {
      $("receipt-view").scrollTop = 0;
      sound("paper");
      if (this.receipt && !$("save").href) prepareDownload(this.receipt, this);
    }
  }

  async shell() {
    if (this.loading) return;
    if (!this.terminal) {
      this.loading = true;
      $("terminal").textContent = "Opening terminal…";
      try {
        const [{ Terminal }, { FitAddon }] = await Promise.all([
          import("./vendor/xterm.mjs"), import("./vendor/addon-fit.mjs"), document.fonts.load("16px Commit"),
        ]);
        this.terminal = new Terminal({
          fontFamily: "Commit, monospace",
          fontSize: matchMedia("(max-width: 680px)").matches ? 15 : 18,
          lineHeight: 1.2,
          scrollback: 2000,
          cursorBlink: false,
          theme: { background: "#1b1e1d", foreground: "#f5f4ef", cursor: "#ffbd0a", brightRed: "#ff866e" },
        });
        this.fitter = new FitAddon();
        this.terminal.loadAddon(this.fitter);
        this.terminal.options.disableStdin = !this.visit.live;
        $("terminal").replaceChildren();
        this.terminal.open($("terminal"));
        this.terminal.onResize(({ cols, rows }) => this.visit.resize(cols, rows));
        this.terminal.onData((data) => {
          if (panel.open && this.view === "terminal" && this.visit.type(data)) this.type(data);
        });
        this.fit();
        this.buffer.forEach((data) => this.terminal.write(data));
        this.buffer = [];
      } catch {
        this.terminal?.dispose();
        this.terminal = this.fitter = null;
        $("terminal").textContent = "The terminal could not load. Close it and try again.";
      } finally {
        this.loading = false;
      }
    }
    this.focus();
  }

  fit() {
    if (this.fitter && $("terminal").clientWidth > 0) this.fitter.fit();
  }

  focus() {
    if (!this.visit.live || !panel.open || this.view !== "terminal" || !this.terminal) return;
    this.fit();
    this.terminal.focus();
  }

  write(data) {
    if (this.terminal) return this.terminal.write(data);
    // Do not download xterm until requested. Limit deferred output as well.
    this.buffer.push(data);
    this.size += data.length;
    while (this.size > 65536 || this.buffer.length > 500) {
      this.size -= this.buffer.shift().length;
      $("limited").textContent = "Showing the latest output.";
    }
  }

  clear() {
    this.terminal?.reset();
    this.size = 0;
    this.buffer = [];
    $("limited").textContent = "";
  }

  async load(path) {
    if (this.path === path && this.request) return;
    this.path = path;
    if (!this.plan.files.length) $("name").textContent = "Loading file names…";
    const request = (this.request = {});
    try {
      const files = await read(path);
      if (this.request !== request) return;
      if (!Array.isArray(files) || !files.length || files.length > 100000) throw new Error("File names unavailable");
      $("name").textContent = "";
      this.plan.show(files);
      this.meter();
    } catch {
      if (this.request !== request) return;
      $("name").textContent = "File names could not load.";
    } finally {
      if (this.request === request) this.request = null;
    }
  }

  meter() {
    const total = this.plan.state.length;
    const missing = this.plan.gone();
    const changed = this.plan.state.reduce((n, state) => n + (state === 2), 0);
    if (total) {
      $("file-count").textContent = `${count(total - missing + (this.fresh || 0))} files`;
      this.print.paint(this.plan.state);
      $("disk-open").title = `Open the file map. One dot per watched file. ${count(total)} at the mark.`;
      this.ticks.forEach((tick, i) => tick.classList.toggle("missing", i < Math.round(missing / total * this.ticks.length)));
    }
    $("there").textContent = `${count(total)} at mark`;
    $("missing").textContent = `${count(missing)} gone`;
    $("modified").textContent = `${count(changed)} changed`;
    $("fresh").textContent = `${count(this.fresh || 0)} new`;
    $("arrivals").hidden = !this.plan.fresh.length;
    $("paths").textContent = this.plan.fresh.join("\n");
    return { total, missing, changed };
  }

  mark() {
    if (!this.plan.files.length && this.path) this.load(this.path);
    this.fresh = 0;
    this.plan.back();
    $("name").textContent = this.request && !this.plan.files.length ? "Loading file names…" : "";
    $("system").textContent = "";
    this.meter();
  }

  report(event) {
    if (event.files) this.plan.expect(event.files);
    if (event.new != null) this.fresh = event.new;
    this.plan.report(event);
    if (event.up != null) $("system").textContent = `Up ${Math.floor(event.up)} s · ${count(event.processes || 0)} processes`;
    if (event.gone || event.changed || event.same || event.files || event.new != null) return this.meter();
  }

  status(label, message) {
    $("source").textContent = label;
    $("log").textContent = message;
    const recorded = this.visit.mode === "tape";
    const canRewind = this.visit.phase === "ready" && (!recorded || this.canPlay);
    $("undo").disabled = !canRewind;
    const queued = this.visit.phase === "queued";
    $("terminal-queue").hidden = !queued;
    $("release").textContent = recorded ? "Leave recording" : queued ? "Leave line" : "End visit";
    $("release").hidden = ["ended", "idle"].includes(this.visit.phase);
    $("shell-info").textContent = recorded ? "Recorded output. This shell is read-only."
      : "Disposable Linux guest. No network. Never paste secrets.";
    // A shell cannot accept input until its guest has replied.
    if (this.terminal) this.terminal.options.disableStdin = !this.visit.live;
  }

  forgetReceipt() {
    if (!this.receipt) return;
    this.receipt = null;
    $("boot").textContent = "";
    clearPrint();
    tabs.find((tab) => tab.dataset.view === "receipt").disabled = true;
    if (panel.open && this.view === "receipt") this.open("terminal");
  }

  stamp(back, title, date, before) {
    const { boot } = back;
    const stamp = bootResult(before, back, date);
    const verified = stamp === "Same boot";
    this.receipt = {
      issue: date ? `Recording · ${date}` : "Live session · One rewind",
      incident: title, same: stamp,
      order: time(back.order), answer: time(back.answer), pages: count(back.pages),
    };
    for (const [key, value] of Object.entries(this.receipt)) $(key).textContent = value;
    // Never put shell output or boot identifiers on the downloadable copy.
    $("same").classList.toggle("unverified", !verified);
    $("boot").textContent = verified && boot ? `Boot ID · ${boot}` : "";
    tabs.find((tab) => tab.dataset.view === "receipt").disabled = false;
    clearPrint();
    if (panel.open && this.view === "receipt") prepareDownload(this.receipt, this);
    return stamp;
  }
}

const privacy = $("privacy").textContent;
let copyTimer;

function clearPrint() {
  clearTimeout(copyTimer);
  $("copy-result").querySelector("span").textContent = "Copy result";
  $("copy-result").hidden = false;
  $("share-file").hidden = $("save").hidden = $("copy-by-hand").hidden = true;
  $("copy-by-hand").textContent = "";
  $("privacy").textContent = privacy;
  $("share-file").onclick = null;
  const link = $("save");
  if (link.href) URL.revokeObjectURL(link.href);
  link.removeAttribute("href");
}

async function copyResult(receipt, owner) {
  const text = caption(receipt);
  const label = $("copy-result").querySelector("span");
  clearTimeout(copyTimer);
  try {
    await navigator.clipboard.writeText(text);
    if (receipt !== owner.receipt) return;
    $("copy-by-hand").hidden = true;
    $("privacy").textContent = privacy;
    label.textContent = "Copied";
    copyTimer = setTimeout(() => { label.textContent = "Copy result"; }, 2200);
  } catch {
    if (receipt !== owner.receipt) return;
    const manual = $("copy-by-hand");
    manual.textContent = text;
    manual.hidden = false;
    $("privacy").textContent = "Copy the text below.";
    if (panel.open && owner.view === "receipt") {
      manual.focus();
      window.getSelection()?.selectAllChildren(manual);
    }
  }
}

// Render only when someone opens the receipt. A slow encoder must
// never attach an earlier print to a new visit.
function prepareDownload(receipt, owner) {
  const link = $("save");
  link.hidden = true;
  try {
    const paper = printSlip(receipt, $("whole"));
    paper?.toBlob((blob) => {
      if (!blob || receipt !== owner.receipt || link.href) return;
      link.download = "mulligan-receipt.png";
      link.href = URL.createObjectURL(blob);
      link.hidden = false;

      const data = shareable(receipt, blob);
      // Keep the text action if the visitor has reached it during encoding.
      const copy = $("copy-result");
      if (!data || copy.matches(":focus, :active") || !$("copy-by-hand").hidden) return;
      const share = $("share-file");
      copy.hidden = true;
      share.hidden = false;
      // The native sheet must open directly from an explicit press.
      share.onclick = async () => {
        try {
          await navigator.share(data);
        } catch (error) {
          if (error.name === "AbortError" || receipt !== owner.receipt) return;
          share.hidden = true;
          copy.hidden = false;
          $("privacy").textContent = "Sharing unavailable. Save the image or copy the result.";
          if (panel.open && owner.view === "receipt") copy.focus();
        }
      };
    });
  } catch {
    // A browser can disable canvas readback. The receipt stays readable.
  }
}
