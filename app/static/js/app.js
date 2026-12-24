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
  const hintBox = document.getElementById("next-step-discard-hint");
  const hintText = hintBox ? hintBox.textContent : "";
  if (noteBox) noteBox.addEventListener("input", () => {
    // Once the note is being fixed, the old refusal no longer applies: put the usual hint back.
    noteBox.removeAttribute("aria-invalid");
    if (hintBox && hintBox.hasAttribute("role")) { hintBox.textContent = hintText; hintBox.removeAttribute("role"); }
  });
  let recorded = false;
  let failed = false; // keep a failure message visible; closing the list must not hide it
  const say = (text) => {
    if (!done) return;
    done.textContent = text;
    done.hidden = false;
  };
  list.addEventListener("toggle", () => {
    if (recorded) return;
    if (list.open) {
      failed = false; // trying again: the old failure message goes
      if (done) done.hidden = true;
    } else if (!failed) say(KEPT);
  });
  list.querySelectorAll("[data-reason]").forEach((button) => {
    button.addEventListener("click", async () => {
      list.querySelectorAll("[data-reason]").forEach((b) => { b.disabled = true; });
      let ok = false;
      let message = "";
      let noteProblem = false;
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
        noteProblem = response.status === 422; // the note has a phone number or email
        if (!ok) {
          const body = await response.json().catch(() => ({}));
          message = typeof body.message === "string" ? body.message : "";
        }
      } catch (error) {
        ok = false;
      }
      if (ok) {
        recorded = true;
        if (box) {
          // The draft is gone: don't leave an empty box (or its label) that looks editable.
          box.value = "";
          box.hidden = true;
          const label = document.querySelector(`label[for="${id}"]`);
          if (label) label.hidden = true;
        }
        list.open = false;
        list.hidden = true;
        say("Draft discarded. Nothing was sent. The desk noted that you turned it down, and why.");
      } else {
        list.querySelectorAll("[data-reason]").forEach((b) => { b.disabled = false; });
        // A note problem is shown at the note box; closing the list still says nothing was recorded.
        failed = !noteProblem;
        if (noteProblem && noteBox) {
          // Show the problem right at the note box, keep what was typed, and put the cursor there.
          if (hintBox) { hintBox.textContent = message; hintBox.setAttribute("role", "alert"); }
          noteBox.setAttribute("aria-invalid", "true");
          noteBox.focus();
          return;
        }
        say(`${message || "The desk couldn't note that."} The draft is still here. If it keeps happening, tell your supervisor.`);
      }
      // keep keyboard and screen-reader users in place: move focus to the message
      if (done) done.focus();
    });
  });
});
