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

// Next step panel: "Discard draft" clears the note on screen and asks the desk to note, in the
// audit log, that the adjuster turned it down (T22). The draft text is never sent.
document.querySelectorAll("[data-discard-draft]").forEach((button) => {
  button.addEventListener("click", async () => {
    const id = button.getAttribute("data-discard-draft");
    const box = document.getElementById(id);
    const done = document.getElementById(`${id}-discarded`);
    if (box) box.value = "";
    button.disabled = true;
    let recorded = false;
    try {
      const response = await fetch(button.getAttribute("data-discard-url"), {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ csrf: button.getAttribute("data-csrf") }),
        credentials: "same-origin",
      });
      recorded = response.ok;
    } catch (error) {
      recorded = false;
    }
    if (done) {
      done.textContent = recorded
        ? "Draft discarded. Nothing was sent. The desk noted that you turned it down."
        : "Draft discarded on screen, but the desk couldn't note it. Tell your supervisor.";
      done.hidden = false;
    }
  });
});
