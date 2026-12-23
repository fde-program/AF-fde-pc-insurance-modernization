# T25: Record who opened which claim

## User story

As Dana, I want a record of who opened which claim and when, so that my auditors can tell if
people are looking at claims that aren't theirs.

## Status

Sent to Luis for approval (23 Dec). Asked by Dana by email on 23 Dec, after T24. To build after
Week 3: Dana asked to keep it off this week's pull request and out of the must-haves, so this
ticket stays on its own branch until the Week 3 pull request is merged. Nadia checks it before it
ships.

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
- [ ] An unknown claim number, someone not signed in, or a system account writes no record (test).
- [ ] Nothing from the page is stored: the record has only who, when and the claim (test checks the
      stored columns).
- [ ] System evidence shows "Who opened which claim": newest first, filter by person and by claim,
      and today's count per person (test).
- [ ] Opening a claim still changes nothing on the claim, its evidence or its status (existing
      tests pass).
- [ ] Opening a claim writes no application log line of its own (test checks the logs).
- [ ] A demo for Dana: four people open claims, some twice within 5 minutes; System evidence then
      shows each look once, by person and by claim.
- [ ] Nadia checks it before it ships, because it records what people look at.

## Open

- What makes a claim someone's (for example, the assigned adjuster)? There is none in the data
  today. Ask Dana and Luis.
- Who may see this record? Today only the technical lead opens System evidence. Ask Dana.
- How long are the records kept? Ask Dana and Nadia.
- If the record can't be written, should the claim page still open? Ask Nadia.
- Is 5 minutes right for "the same look"? Placeholder until Dana says.
