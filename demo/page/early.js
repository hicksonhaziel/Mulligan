// A visitor on a slow line may click before the rest of the page is here.
window.early = [];
addEventListener("click", ({ target }) => {
  const button = target.closest?.("[data-type], #find");
  if (button && window.early) window.early.push(button);
});
