# T25: Record who opened which claim

## User story

As Dana, I want a record of who opened which claim and when, so that my auditors can tell if
people are looking at claims that aren't theirs.

## Status

Approved 23 Dec; changed 24 Dec; approved again by Luis on 24 Dec.

Approved by Luis (23 Dec, 6:03 PM). Asked by Dana by email on 23 Dec, after T24. Dana's answers
(23 Dec, 6:05 PM) are below; Nadia answered her two questions on 23 Dec (7:15 PM). To build after
Week 3: Dana asked to keep it off this week's pull request and out of the must-haves, so this
ticket stays on its own branch until the Week 3 pull request is merged. Nadia checks it before it
ships.
Changed on 24 Dec from Nadia's answers: what happens if the record can't be written, and the
1 year kept as one setting, with where records live and how old ones are removed (below). This
changes what the ticket says, so it went back to Luis for a fresh look on 24 Dec. Luis approved
this version on 24 Dec.

## What changes

Each time a signed-in person opens a claim's page, one record is written:

- **who**: the signed-in person, from the sign-in, never from the request;
- **when**: the server's time;
- **claim**: the claim number, only for a claim that exists. An unknown number still gets the
  plain refusal and writes nothing.

Nothing else is stored: not what was on the page, not search words, notes or coverage. Opening a
claim still changes nothing on the claim.

The same person opening the same claim again within 5 minutes is the same look and is recorded
once, so reloads don't fill the record.

The records live in their own table, not in the audit log. The audit log is never rewritten, so
old records can't be removed from it. How long records are kept is one setting, 1 year for now.
A cleanup script removes records older than the setting; the desk team runs it once a day, like
the other scripts in `docs/operations.md`. It removes only claim-open records and nothing else.

If the record can't be written, the claim page doesn't open. The person sees only the plain
refusal "Can't open this claim right now." and nothing else. The same goes if the 5-minute check
(has this person opened this claim just now?) can't be read: the page is refused, because then
we can't tell whether a record is needed. The claim is never opened unrecorded, and the failure
writes no log line holding the person's name or the claim (Nadia, 23 Dec).

Auditors see it on the System evidence page, in a new section "Who opened which claim": newest
first, with the person, their role, the claim and the time. They can pick one person to see every
claim that person opened, or one claim to see everyone who opened it. Today's count per person is
shown at the top.

On a normal busy morning, say four adjusters each open about 30 claims, the section has about 120
rows, and reloads don't add any. An auditor can pick one person and scan their list, or pick a
sensitive claim and see who looked at it.

Today every role may open every claim, so this shows who looked, not who was refused. Saying
whether a claim was "theirs" needs a rule for which claims belong to whom. There is no assigned
adjuster in the data yet (see Open).

## Done when

- [ ] Opening a claim page writes one record with who, when and the claim number (test).
- [ ] Who and when come from the sign-in and the server, never from the request (test sends a
      different name in the request and checks it is ignored).
- [ ] Reopening the same claim within 5 minutes adds nothing; after 5 minutes it adds a new record
      (test with a fixed clock).
- [ ] An unknown claim number, someone not signed in, or a system account (cannot open the page)
      writes no record (test).
- [ ] Nothing from the page is stored: the record has only who, when and the claim (test checks the
      stored columns).
- [ ] System evidence shows "Who opened which claim": newest first, filter by person and by claim,
      and today's count per person (test).
- [ ] Opening a claim still changes nothing on the claim, its evidence or its status (existing
      tests pass).
- [ ] Opening a claim writes no application log line of its own (test checks the logs).
- [ ] If the record can't be written, or the 5-minute check can't be read, the page is refused
      with only "Can't open this claim right now.", nothing about the claim is shown, and no log
      line holds the person's name or the claim number (test breaks the write, then the read, and
      checks the reply and the logs).
- [ ] How long records are kept is one setting, 1 year for now. After the cleanup script runs, a
      record older than the setting is gone and a newer one is still there; the audit log is
      unchanged (test with a fixed clock).
- [ ] A demo for Dana: four people open claims, some twice within 5 minutes; System evidence then
      shows each look once, by person and by claim.
- [ ] Nadia checks it before it ships, because it records what people look at.

## Answers so far and working assumptions (23 Dec)

- **Whose claim is it?** Open. All four roles may open every claim today, there is no assigned
  adjuster in the data, and Luis has no rule for which claims belong to whom ("Don't invent one").
  Working assumption: no claim belongs to one person yet, so the record shows who looked and an
  auditor judges whether that was expected. Dana decides; Luis may know how work is handed out.
- **Who sees the record?** Dana's auditors need to. Today only the technical lead opens System
  evidence and the desk has no auditor sign-in. Working answer: the technical lead opens System
  evidence with the auditor. A read-only auditor sign-in would be its own ticket. Open for Dana.
- **How long is it kept?** 1 year, as one setting (Nadia, 23 Dec, 7:15 PM). Nobody has set a firm
  figure and it matters later, not this week. Even who, when and a claim number is personal data
  about staff, so it isn't kept longer than the auditors need.

## Open

- If the record can't be written: answered by Nadia (23 Dec, 7:15 PM). Refuse the claim page with
  the plain wording, never open it unrecorded. Now in "What changes".
- How long records are kept: answered by Nadia (23 Dec, 7:15 PM). 1 year as one setting until
  someone sets a firm figure.
- Both answers changed the ticket, so it went back to Luis for a fresh look on 24 Dec. He approved
  it again the same day.
- Is 5 minutes right for "the same look"? Placeholder until Dana says.
