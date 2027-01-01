// Remember one press while the modules load. Never start a visit
// after someone navigates away or gives up waiting.
(() => {
  let pending, ready = false, expired = false;
  const byId = (id) => document.getElementById(id);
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
    byId("next").onclick = () => location.reload();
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
  // The module finishes before this event unless a download or startup failed.
  document.addEventListener("DOMContentLoaded", timeout, { once: true });
  window.controlsReady = () => {
    clearTimeout(timer);
    ready = true;
    byId("studio").classList.remove("loading-failed");
    removeEventListener("click", firstPress);
    if (!document.hidden) pending?.click();
    pending = null;
  };
})();
