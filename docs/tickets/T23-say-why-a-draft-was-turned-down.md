# T23: Say why a draft was turned down, in one click

## User story

As Luis, I want the adjuster to give a reason when they turn down a suggested note, so that a
person's choice is visible and the auditors can see why suggestions aren't used. As Dana, I want
that to cost my adjusters no more than a click, even on a surge morning.

## Status

Approved by Luis (22 Dec; changes re-approved 23 Dec). Built 23 Dec. Done: Nadia accepted the
note field on 23 Dec. Code:
`app/services/next_step_audit.py` (reasons, note limit, counts), table `discard_notes` (the note,
kept out of the audit log so the System evidence page never shows it), route
`POST /claims/{claim}/next-step/discard`, `app/templates/claim_detail.html`, `app/static/js/app.js`.
Tests: `tests/test_t23_discard_reason.py` (34 test functions). The T22 tests now send a reason, because one is
required. Checked in a browser on the running desk: closing the list leaves the draft and shows
the "Nothing was recorded" line; picking a reason records it; the note shows on the claim page
only; the System evidence page shows the counts and never the note.

## How it works

"Discard draft" becomes a short list. The adjuster picks one reason, and that single click records
the turn-down:

- The customer already sent it
- It asks for the wrong item
- Not needed yet
- Other

Typing a note is optional and never required, so a busy adjuster is done in one click. Nothing is
recorded until they pick a reason. If they close the list without picking one, the draft stays on
the page as it was, still editable, with the "Discard draft" button back where it was. A line just
under the draft says "Nothing was recorded. This draft is still yours to use. To turn it down, pick a
reason." The line is plain text next to the draft, not a pop-up, so it never covers what they're
reading on a call.

To show Dana on Monday: as Eli, open JVM-CL-260015, turn the draft down with "Not needed yet". Then
switch to Theo and open System evidence: the audit entry shows Eli, the time, the claim, the missing
items and the reason, and the count for "Not needed yet" has gone up by one.

## Done when

- [x] Turning a draft down takes one click: picking a reason from the four above records it.
      A double click is saved once: the same reason from the same person on the same claim
      within 10 seconds counts as one turn-down, with or without a note, and keeps at most one
      note: a note on the resend is kept only if the first send had none (added 23 Dec, sent to
      Luis; made consistent after Codex's review the same day).
- [x] The reason code is stored in the same T22 audit entry (who, when, claim, missing items).
      It never stores the draft text, and the claim, its evidence and its status don't change.
- [x] The optional note is limited to 200 characters, checked on the server, not just in the
      browser. It is never required. A note that's too long gets the same refusal as a bad reason.
- [x] The note stays out of every place it could leak (Nadia, 22 Dec): request logs, application
      log lines, error messages and exception traces. A test sends a note with a fake name and
      checks the log lines and every reply (saved, too long, bad reason) don't contain it. A note
      with a phone number never gets saved at all (box below). Request logs hold only the URL, and the note is never in the URL (box below).
      A note refused for a phone number or email is never repeated back either: a test checks
      the refusal reply and the log lines hold none of it (Nadia, 23 Dec).
- [x] The note is never shown on the System evidence page. That page shows the reason and the
      counts per reason only. The note shows only on the claim's own page, and only to adjusters
      who may view that claim.
- [x] The assistant never reads the note: it isn't used by the next-step rules, the AI summary or
      any prompt, so a note like "approve this claim" can't steer anything.
- [x] The note and the reason travel in the form body of a POST, never in the URL or query
      string, so the request log (which holds the claim number) never holds them (Nadia, 22 Dec).
- [x] Only adjusters can turn a draft down, checked on the server against the signed-in person,
      not just by hiding the button. A test sends the request directly as each other role (as
      T22 does in `tests/test_t22_adjusters_only.py`). Since the client review (23 Dec), a person
      who can view the claim but isn't an adjuster is told "Only adjusters can turn down a draft.
      Nothing was recorded." instead of "That claim isn't available to you", which was untrue for
      them. Someone not signed in, or a system account, is stopped at sign-in ("Choose a local
      role.", 401) and nothing is recorded. An adjuster asking about a claim they can't see or that
      doesn't exist gets the plain refusal. Anyone signed in who isn't an adjuster gets
      "Only adjusters…" for any claim number, so it says nothing about whether a claim exists.
- [x] The form says, next to the note box: "Don't enter names, phone numbers, emails or
      addresses." After the client review (23 Dec) the server also refuses a note with a phone
      number (555-1234, (313) 555 0199, 3135550199, or spelled out) or an email (any address,
      e.g. jane@mail.example.ca, also written out: "at … dot com", "[at]"), with "Nothing was recorded. Take out the phone number or email, then pick a reason
      again." Dates, policy numbers and amounts pass. Names, and a bare 7-digit run like 5551234
      (it looks like an amount), can't be caught by a rule; they stay with the hint and Nadia's
      check.
- [x] Closing the list without picking a reason records nothing and leaves the draft as it was,
      still editable, with the line "Nothing was recorded. This draft is still yours to use. To
      turn it down, pick a reason." shown under the draft, not as a pop-up. The test checks the
      line is in the page's script and that nothing is recorded without a reason; closing the list was
      checked by hand in the browser.
- [x] An unknown reason is refused with the same wording as any other refusal, and the refusal
      reveals nothing.
- [x] The System evidence page shows a count of turn-downs per reason, so the auditors see a
      pattern instead of reading entries one by one.
- [x] The same access rules as T22: only people who may view the claim, never system accounts.
- [x] A test for each box above, in a new test file.
- [x] Nadia checks the optional note field before it ships, because it is free text. (Her 22 Dec
      points are the boxes above.) Nadia, 23 Dec (4:34 PM): "That covers it from my side." She
      can't check the build herself, so the tests named above are the proof she accepted.

## What the auditors do with the reasons

They see that a person chose not to use each suggestion, and why. The counts also show where the
assistant is wrong: if "The customer already sent it" comes up often, the assistant is missing
evidence that arrived another way. That is the first thing to fix, and the same numbers tell us
whether sending requests by itself could ever be safe ([our answer](../next-request-auto-send.md)).

## Not in this ticket

Changing what the assistant suggests based on the reasons. That comes after a few weeks of counts.
