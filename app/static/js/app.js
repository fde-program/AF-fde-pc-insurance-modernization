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

// Next step panel: "Discard draft" opens a short list of reasons (T23). Picking one is the single
// click that turns the draft down: the desk notes it in the audit log (T22). The draft text is
// never sent; the reason and the optional note go in the form body, never the URL. Closing the
// list without a reason records nothing and leaves the draft as it was.
const KEPT = "Nothing was recorded. This draft is still yours to use. To turn it down, pick a reason.";
document.querySelectorAll("details[data-discard-draft]").forEach((list) => {
  const id = list.getAttribute("data-discard-draft");
  const box = document.getElementById(id);
  const done = document.getElementById(`${id}-discarded`);
  const noteBox = list.querySelector("input[name=note]");
  let recorded = false;
  list.addEventListener("toggle", () => {
    if (!list.open && !recorded && done) {
      done.textContent = KEPT;
      done.hidden = false;
    } else if (list.open && done && !recorded) {
      done.hidden = true;
    }
  });
  list.querySelectorAll("[data-reason]").forEach((button) => {
    button.addEventListener("click", async () => {
      list.querySelectorAll("[data-reason]").forEach((b) => { b.disabled = true; });
      let ok = false;
      try {
        const response = await fetch(list.getAttribute("data-discard-url"), {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: new URLSearchParams({
            csrf: list.getAttribute("data-csrf"),
            reason: button.getAttribute("data-reason"),
            note: noteBox ? noteBox.value : "",
          }),
          credentials: "same-origin",
        });
        ok = response.ok;
      } catch (error) {
        ok = false;
      }
      if (ok) {
        recorded = true;
        if (box) box.value = "";
        list.open = false;
        list.hidden = true;
      } else {
        list.querySelectorAll("[data-reason]").forEach((b) => { b.disabled = false; });
      }
      if (done) {
        done.textContent = ok
          ? "Draft discarded. Nothing was sent. The desk noted that you turned it down, and why."
          : "The desk couldn't note that. The draft is still here. Tell your supervisor.";
        done.hidden = false;
      }
    });
  });
});
