# What the AI help can and can't do

A short note for Dana, Claims Operations. Plain English, no technical detail.

## What it does

- **Writes a morning summary of one claim.** It reads only that claim's evidence notes and the
  coverage copied onto the claim when it was opened. Every fact links to the note it came from.
- **Searches one claim's notes.** You type a word or phrase and get links to the notes that
  match, not a written answer. If your question is about coverage, it also links to the claim's
  coverage section.
- **Says when something is missing.** If the notes don't answer a standard question, the
  summary lists it under "Not in the evidence" instead of guessing.
- **Shows old-system gaps honestly.** A limit or deductible that never came over from the old
  system is shown as exactly that, never as $0.

## What it never does

- **It never makes a decision.** It does not approve, deny, pay or settle anything, and a summary
  that sounds like a decision is held back. Ask "will we pay this?" and you get a fixed reply
  saying an adjuster decides.
- **It never changes a record.** Notes, decided claims and the audit history stay as they are.
- **It never looks at other claims** or at the policy's current coverage, which can change.
- **It never matches the "unknown" old-system case number** (AS400-000000) to anything. It shows
  as "Unknown (pre-migration)".

## What is held back from the AI

- Policyholder names, addresses, the claim's loss location, phone numbers and emails are removed
  before anything is sent, including when they turn up inside a note.
- The claim description and old-system case numbers are never sent and never logged.
- Logs record only the claim number, model, cost and time taken.

## When it isn't available

If the AI service is down, slow, or the daily spending cap is reached, the claim page says
"AI summary unavailable" and everything else on the desk keeps working.
