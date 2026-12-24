# T22: Record a turned-down draft for the auditors

## User story

As Dana, I want a record each time an adjuster turns down a suggested note, so that I can show my
auditors that a suggestion was made and a person chose not to use it.

## Status

Built and approved by Luis (22 Dec). Dana confirmed the plan on 22 Dec: who, when, which claim
and which missing items, never the draft text, and the claim untouched. Code:
`app/services/next_step_audit.py`, route `POST /claims/{claim}/next-step/discard`, tests in
`tests/test_t22_discarded_draft_audit.py`. To show Dana on Monday: as Eli, click "Discard draft"
on JVM-CL-260015 and pick a reason (since T23, the click opens the reasons and the reason records
it), then switch to Theo and open System evidence: the audit log shows
"Draft turned down" (`next_step.draft_discarded`) for that claim, with Eli's name and the time.

## Done when

- [x] Turning the draft down records one audit entry: who (from the sign-in), when, the claim
      number and the codes of the missing items the draft named. (Since T23 the entry is recorded
      when a reason is picked, not on the "Discard draft" click itself.)
- [x] The draft text is never stored, and the claim, its evidence and its status don't change.
- [x] The entry is written through a service that checks the adjuster may view the claim before
      it writes. The audit row and any note are written in one transaction. (The permission
      check and the claim read happen just before that transaction, not inside it.)
      (app/services/next_step_audit.py)
- [x] People without `view_claim` and system accounts are refused, and the refusal reveals
      nothing. Since 22 Dec, anyone who isn't an adjuster is refused too, because only adjusters
      see the panel (`tests/test_t22_adjusters_only.py`).
- [x] A test for each box above, in a new test file.
- [x] Nadia gets the change to check before it ships, because the panel is no longer read-only. (Sent to her on 22 Dec. Nadia, 22 Dec: "T22 is the right shape", and the service is the right
      place for the permission rule. Her two questions, answered: turning a draft down writes no
      application log line of its own, only the audit row (`tests/test_t22_no_log_line.py`). The
      web server's request log records the URL, which holds the claim number but no name and no
      claim details. The adjuster's name and the item codes are kept only in the audit table,
      shown on the System evidence page to the technical lead. Nadia, 22 Dec: "That covers what I
      asked." The adjusters-only rule is a server check, and the test sends the request directly
      as each other role.)
