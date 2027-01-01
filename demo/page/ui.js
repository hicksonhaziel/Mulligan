export const $ = (id) => document.getElementById(id);
export const still = matchMedia("(prefers-reduced-motion: reduce)");
export const count = (n) => n.toLocaleString("en-US");
export const time = (ms) => `${ms.toFixed(1).replace(/\.0$/, "")} ms`;
export const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export { read } from "./replay.js";

export function node(tag, text, name) {
  const item = document.createElement(tag);
  if (tag === "button") item.type = "button";
  if (text != null) item.textContent = text;
  if (name) item.className = name;
  return item;
}

// Four mechanical sounds share one audio file.
// Fetch and create the audio context inside an explicit opt-in.
const cues = { key: [0, 0.3], scatter: [0.5, 0.8], wind: [1.5, 0.34], paper: [2, 0.82] };
let context, samples, on = false;

export function sound(name) {
  if (!on || !samples) return;
  const source = context.createBufferSource();
  source.buffer = samples;
  source.connect(context.destination);
  source.start(0, ...cues[name]);
}

export function setupSound() {
  const button = $("sound");
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      if (!context) context = new AudioContext();
      if (!on) {
        await context.resume();
        if (!samples) {
          const response = await fetch("studio/mechanism.mp3", { signal: AbortSignal.timeout(8000) });
          samples = await context.decodeAudioData(await response.arrayBuffer());
        }
      } else await context.suspend();
      on = !on;
      button.setAttribute("aria-pressed", on);
      $("sound-label").textContent = on ? "Sound on" : "Sound off";
      button.removeAttribute("title");
      sound("key");
    } catch {
      $("sound-label").textContent = "No audio";
      button.title = "Audio unavailable. Press to try again.";
      button.setAttribute("aria-label", "Sound unavailable. Try again");
    } finally {
      if (on) button.setAttribute("aria-label", "Sound");
      button.disabled = false;
    }
  });
}
