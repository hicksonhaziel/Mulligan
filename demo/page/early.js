// Remember one press while the modules load. Never start a visit
// after someone navigates away or gives up waiting.
(() => {
  let pending, ready = false, expired = false;
  const byId = (id) => document.getElementById(id);

  // A direct link can land before the recordings above it are drawn.
  // Keep its heading in place only until the visitor takes control.
  const target = byId(location.hash.slice(1));
  if (target?.closest("main") && performance.getEntriesByType("navigation")[0]?.type === "navigate") {
    const controller = new AbortController();
    const align = () => target.scrollIntoView({ behavior: "instant" });
    const observer = new ResizeObserver(align);
    const timer = setTimeout(stop, 20000);
    function stop() {
      observer.disconnect();
      controller.abort();
      clearTimeout(timer);
    }
    for (const action of ["pointerdown", "wheel", "touchstart", "keydown", "hashchange", "pagehide"]) {
      addEventListener(action, stop, { signal: controller.signal, passive: true });
    }
    observer.observe(document.body);
  }

  // Each print is a few kilobytes and uses the same camera as the
  // photograph. The face and the price wheel stay on their glass.
  for (const photo of document.querySelectorAll("img[data-print], .printer img")) {
    const ink = photo.dataset.print;
    const missing = () => photo.classList.add("paper-only");
    const fallback = () => {
      if (!ink) return missing();
      photo.addEventListener("error", missing, { once: true });
      photo.removeAttribute("sizes");
      photo.removeAttribute("srcset");
      photo.src = ink;
    };
    if (photo.complete) {
      if (!photo.naturalWidth) fallback();
      continue;
    }
    photo.addEventListener("error", fallback, { once: true });
    if (!ink) continue;
    photo.style.backgroundImage = `url("${ink}")`;
    photo.classList.add("printing");
    photo.addEventListener("load", () => {
      photo.style.removeProperty("background-image");
      photo.classList.remove("printing");
    }, { once: true });
  }

  function timeout() {
    if (ready || !byId("notice")) return;
    expired = true;
    pending = null;
    byId("machine").dataset.phase = "off";
    byId("state").textContent = "Controls unavailable";
    byId("studio").classList.add("loading-failed");
    byId("message").textContent = "The controls couldn’t load. Check your connection and";
    byId("next").textContent = "reload the page.";
    byId("next").hidden = byId("notice").hidden = false;
    const cafe = byId("cafe-offline");
    cafe.hidden = false;
    cafe.querySelector("button").onclick = byId("next").onclick = () => location.reload();
  }
  const timer = setTimeout(timeout, 12000);
  function firstPress(event) {
    if (expired) return;
    pending = event.target.closest?.("[data-early]");
    if (pending) {
      byId("machine").dataset.phase = "working";
      byId("state").textContent = "Loading controls…";
    }
  }
  addEventListener("click", firstPress);
  addEventListener("pagehide", () => { pending = null; });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) pending = null;
  });
  // The main module finishes before this event. The optional views
  // load separately so a slow recording cannot block the yellow key.
  document.addEventListener("DOMContentLoaded", timeout, { once: true });
  addEventListener("load", () => {
    // Arrivals from the README can be several screens from the main
    // controls. Show the recovery action wherever the missing code is.
    const notes = [...document.querySelectorAll("[data-lab]")];
    let attempt = 0;
    for (const p of notes) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "inline";
      button.textContent = ready ? "Try again" : "Reload the page";
      button.onclick = async () => {
        if (!ready) return location.reload();
        for (const item of notes) item.querySelector("button").disabled = true;
        try {
          await import("./lab.js?retry=" + ++attempt);
        } catch {
          for (const item of notes) item.querySelector("button").disabled = false;
        }
      };
      p.replaceChildren("The controls couldn’t load. ", button);
      p.hidden = false;
    }
  }, { once: true });
  window.controlsReady = () => {
    clearTimeout(timer);
    ready = true;
    byId("cafe-offline").hidden = true;
    byId("studio").classList.remove("loading-failed");
    removeEventListener("click", firstPress);
    if (!document.hidden) pending?.click();
    pending = null;
  };
})();
