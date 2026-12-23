# T24: Trace a refused attempt to turn a draft down

## User story

As Dana, I want a record each time someone is refused when they try to turn a draft down, so that
my auditors can trace who tried, without the record holding anything about the claim.

## Status

To build. Kwame asked for it in chat on 23 Dec: today a refusal leaves no trace, because the web
server's request log has the address and the result but no person, and the audit log only records
things that happened. Not part of the Week 3 pull request: it changes what we record after T22 was
approved, so it waits for Luis.

## What changes

When `POST /claims/{claim}/next-step/discard` is refused (T22), one audit entry is written:

- **who**: the signed-in person, from the sign-in, never from the request;
- **when**: the server's time;
- **action**: `next_step.discard_refused`, fixed by the route;
- **claim**: the claim number exactly as sent, but only if it has the claim number shape
  (`JVM-CL-` and six digits, the same check the claim agent already uses). Anything else is stored
  as the words `not a claim number`, never the text itself.

Nothing else in the entry comes from what the person typed. The entry doesn't say whether the claim
exists or why the request was refused, and nothing about the claim is read to write it: the access
check still runs first. The person refused still only sees "That claim isn't available to you."
Auditors see the entry on the System evidence page, next to the turned-down drafts.

## Done when

- [ ] A refused discard writes exactly one audit entry with who, when, the action and the claim
      field as described above.
- [ ] The claim field holds the number as sent when it matches `JVM-CL-` and six digits, and
      `not a claim number` otherwise. Three tests: a normal claim number, a pasted sentence with a
      name in it, and a very long string. Only the first is stored as sent.
- [ ] Who and when come from the sign-in and the server, never from the request (test sends a
      different name in the form and checks it is ignored).
- [ ] The claim, its evidence and its status are not read or changed by a refusal (test counts
      reads, like `test_model_cannot_ask_as_someone_else`).
- [ ] The person refused sees the same words as today, and an adjuster's normal discard is
      unchanged (T22 tests still pass).
- [ ] Nadia gets the change to check before it ships, because it writes on a refusal.

## Open

- Should refusals on the claim page itself (opening a claim you can't see) be traced the same way?
  Left out here to keep this ticket small; ask Dana.
