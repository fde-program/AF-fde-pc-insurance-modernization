document.documentElement.classList.add("js");

for (const button of document.querySelectorAll("[data-disclosure-button]")) {
  const target = document.getElementById(button.dataset.disclosureButton);
  if (!target) continue;
  button.addEventListener("click", () => {
    const willOpen = !target.classList.contains("is-open");
    target.classList.toggle("is-open", willOpen);
    button.setAttribute("aria-expanded", String(willOpen));
    if (willOpen) target.querySelector('input:not([type="hidden"]), select, textarea')?.focus();
  });
}

for (const form of document.querySelectorAll("[data-progressive-form]")) {
  form.addEventListener("submit", () => {
    const submit = form.querySelector("button[type='submit']");
    if (!submit) return;
    submit.setAttribute("aria-busy", "true");
    submit.classList.add("is-loading");
    submit.disabled = true;
  });
}

// Next step panel: "Discard draft" only clears the text on this screen. Nothing is saved or sent.
document.querySelectorAll("[data-discard-draft]").forEach((button) => {
  button.addEventListener("click", () => {
    const id = button.getAttribute("data-discard-draft");
    const box = document.getElementById(id);
    const done = document.getElementById(`${id}-discarded`);
    if (box) box.value = "";
    if (done) done.hidden = false;
  });
});
