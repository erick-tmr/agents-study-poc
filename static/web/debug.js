document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-toggle-all]");
  if (!button) {
    return;
  }
  const scope = button.closest("[data-toggle-scope]") ?? document;
  const open = button.dataset.toggleAll === "open";
  for (const details of scope.querySelectorAll("details")) {
    details.open = open;
  }
});
