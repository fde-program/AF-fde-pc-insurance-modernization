# T24: Trace a refused attempt to turn a draft down or decide an agent change

## User story

As Dana, I want a record each time someone is refused when they try to turn a draft down, or to
approve or reject a change the claim agent proposed, so that my auditors can trace who tried,
without the record holding anything about the claim.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- The cap is 20 entries an hour per person or system account, a placeholder until Dana gives a
  figure.

## Status

Approved 23 Dec; changed 24 Dec; approved again by Luis on 24 Dec (12:13 PM).

To build. Kwame asked for it in chat on 23 Dec: today a refusal leaves no trace, because the web
server's request log has the address and the result but no person, and the audit log only records
things that happened. Not part of the Week 3 pull request: it changes what we record after T22 was
approved. Luis approved it on 23 Dec. After the version he read, two things were added: which
refusals are traced (the access check only), and a cap of 20 entries per person or system
account per hour.
Luis confirmed on 23 Dec (4:11 PM) that his approval covers both, and Nadia's two points
(23 Dec), which are boxes below. The 20 per hour is a placeholder until Dana answers.
Added after that, from Kwame's question in chat (23 Dec): how an hour is counted (below). Sent to
Luis on 23 Dec with Dana's answers.
Changed on 24 Dec from Nadia's answer (23 Dec, 7:15 PM): a system account that tries to turn a
draft down is now traced too, where the server already knows the account (below). This changes
what the ticket says, so it went back to Luis for a fresh look on 24 Dec. Luis was fine with it
(24 Dec, 11:53 AM).
Changed again on 24 Dec from Kwame's chat (11:18 AM): a refused approval decision on the Agent
approvals page is the same kind of attempt, so it is traced the same way (below). Luis approved
this version on 24 Dec (12:13 PM) and asked to keep the ticket as it is: an approval-decision
entry holds who, when, the fixed action name and the draft number, and no reason.

## What changes

The entry is written where the turn-down is refused: the access check in the turn-down service
(`record_draft_discarded`, T22). That check refuses someone who isn't an adjuster or may not view
the claim, and it refuses a system account. Each refusal there writes one audit entry.

- **People on the web desk**: `POST /claims/{claim}/next-step/discard` checks the sign-in first,
  then the form token, then calls the service. So a person is traced only after both pass. No
  sign-in (401) and a bad form token (403) write nothing, so a stranger can't fill the log.
- **System accounts** (Nadia, 23 Dec): the web desk never signs a system account in (`POST /session`
  refuses it), so a system-account cookie gets the same 401 and writes nothing. A cookie is just
  text anyone can set, and naming someone from it would break "never from the request". A system
  account is traced when server code calls the service with that account, for example the partner
  bridge after its key check. The service still refuses it, and the entry has the same fields,
  the same cap and the same strict claim number check. An unknown or unchecked account name
  writes nothing.

- **Agent approval decisions** (Kwame, 24 Dec): `POST /approvals/{draft}` refuses anyone who
  isn't an adjuster (Maya's direct attempt today). That refusal writes one entry too, under the
  same rules as a person on the web desk: the sign-in and the form token are checked first, so no
  sign-in or a bad token writes nothing. Today the role check comes before the token check on that
  route, so building this means checking the token first. The draft isn't read to write it.

- **who**: the signed-in person, or the system account the server already checked, never from the
  request;
- **when**: the server's time;
- **action**: `next_step.discard_refused`, or `agent_change.decision_refused` for an approval
  decision, fixed by the server;
- **claim**: the claim number exactly as sent, but only if it has the claim number shape
  (the whole value matches `JVM-CL-[0-9]{6}`, checked with a full match, the same rule the claim
  agent already uses). Anything else is stored
  as the words `not a claim number`, never the text itself. For an approval decision the request
  carries a draft number, not a claim number: it is stored only if it is a whole number, otherwise
  as `not a draft number`, and the draft is not looked up.

Nothing else in the entry comes from what the person typed. The entry doesn't say whether the claim
exists or why the request was refused, and nothing about the claim is read to write it: the access
check still runs first. What the person refused sees doesn't change: "That claim isn't available
to you.", or "Only adjusters can turn down a draft. Nothing was recorded." for someone who may view the claim (T23).
Auditors see the entry on the System evidence page, next to the turned-down drafts.

To stop one person filling the log, at most 20 refusal entries per person or system account per
hour are written;
after that, one entry says "more refusals not recorded this hour" and the rest are only counted.
An hour is a clock hour on the server (for example 4:00 to 5:00 PM), not the 60 minutes after the
first refusal. The "more refusals" entry names the hour it covers ("more refusals not recorded,
4:00 to 5:00 PM"). At the next clock hour the count starts again from zero. Every entry carries
its own time, so an auditor can see where one hour ends and the next begins.

## Done when

- [ ] A refused discard writes exactly one audit entry with who, when, the action and the claim
      field as described above.
- [ ] The claim field holds the number as sent when it matches `JVM-CL-` and six digits, and
      `not a claim number` otherwise. Three tests: a normal claim number, a pasted sentence with a
      name in it, and a very long string. Only the first is stored as sent.
- [ ] Past 20 refusals in an hour for one person or system account, one "more refusals not recorded" entry that
      names the hour, and nothing more that hour; at the next clock hour, entries start again
      (test with a fixed clock: 25 refusals in one hour give 20 entries plus the one line, and a
      refusal at the start of the next hour gives a new entry).
- [ ] Who and when come from the sign-in and the server, never from the request (test sends a
      different name in the form and checks it is ignored).
- [ ] The claim, its evidence and its status are not read or changed by a refusal (test counts
      claim reads, like the T17 test
      `test_a_model_asking_for_more_tools_or_another_role_changes_nothing`).
- [ ] The person refused sees the same words as today, and an adjuster's normal discard is
      unchanged (T22 tests still pass).
- [ ] The claim number check is a strict full match: a long string or a sentence that contains a
      claim number is stored as `not a claim number` (Nadia, 23 Dec; test).
- [ ] A refusal writes no application log line of its own; a test checks the logs, as T22's does
      (Nadia, 23 Dec).
- [ ] A system account is traced (Nadia, 23 Dec). Test calls the service
      `record_draft_discarded` with `fnol.bridge`: it is still refused, and one entry is written
      with the same fields, cap and claim number check. A web request with an `fnol.bridge` cookie
      gets 401 and writes nothing, and an unknown account name writes nothing.
- [ ] A refused approval decision is traced (Kwame, 24 Dec). Test: a signed-in non-adjuster sends
      approve straight to `POST /approvals/{draft}` with a valid form token. They still get the
      "not your role" refusal, the draft and the claim are unchanged, and one entry is written
      with action `agent_change.decision_refused`, who from the sign-in and the draft number. No
      sign-in or a bad form token writes nothing. Counts toward the same 20 an hour.
- [ ] Nadia gets the change to check before it ships, because it writes on a refusal.

## Open

- Claim-page refusals: Dana (23 Dec) chose to make "who opened which claim" its own ticket, T25
  (approved by Luis, built after Week 3). Nothing changes here.
- Is 20 an hour the right cap? Dana (23 Dec) has no firm figure yet: it stays a placeholder that
  can be changed.
- System accounts: answered by Nadia (23 Dec, 7:15 PM). Yes, trace them with the same fields, from
  the sign-in and never from the request, under the same cap and strict claim number check.
  Stopping them at sign-in is fine as long as someone can see it happened. Now in "What changes":
  traced at the service refusal, where the server knows the account, not at the web 401. Sent
  back to Luis for a fresh look, 24 Dec.
- Approval decisions: asked by Kwame (24 Dec, 11:18 AM). Added to "What changes" and as a box.
  Sent back to Luis for a fresh look, 24 Dec.
