document.addEventListener("click", async (event) => {
  const toggle = event.target.closest("[data-toggle-all]");
  if (toggle) {
    const scope = toggle.closest("[data-toggle-scope]") ?? document;
    const open = toggle.dataset.toggleAll === "open";
    for (const details of scope.querySelectorAll("details")) {
      details.open = open;
    }
    return;
  }
  const copy = event.target.closest("[data-copy]");
  if (copy) {
    const source = document.getElementById(copy.dataset.copy);
    await navigator.clipboard.writeText(source.content.textContent);
    const label = copy.textContent;
    copy.textContent = "Copied";
    setTimeout(() => {
      copy.textContent = label;
    }, 1200);
  }
});
