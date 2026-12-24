# T13: What's really missing on today's claims?

## User story

As Dana, I want to know which items are actually missing on open claims today, and how often,
so that the assistant is built for the gaps adjusters really hit, not the ones we imagine.

## Status

Done (21 Dec): the check is in
[next-request-data-check.md](../next-request-data-check.md). The three questions went to Kwame (chat)
and Dana (email) on 21 Dec. Answers (23 Dec): Kwame agreed every missing item is named, blocking
item first; Luis kept "two verified records" as the only evidence rule, and the 14-day stuck figure
stays a written, unconfirmed assumption out of the build (T14). Nothing is built on a guess.

## Background

Adjusters compare coverage, evidence and claim status by hand to find the one item that's
still missing. Before building anything we check the seeded claims for what "missing" means in
this system. The known rules today: a decision review needs two verified evidence records, and
coverage is read only from the claim's frozen snapshot (`coverage_view`).

## Done when

- [x] Every open claim in the seed is checked, and the result is a table: claim, status, what's
      missing (or "nothing missing").
- [x] The kinds of missing item are named, for example: too few verified evidence records,
      evidence still pending verification, a limit that never came over from the old system,
      or a status that hasn't moved.
- [x] Legacy cases are listed separately: gen-1 limits of 0 (not migrated), empty backfill
      checksums, and claims whose case reference is `AS400-000000` (unknown, not matched).
- [x] Anything we can't decide from the data becomes a question to Dana or Kwame, sent the same
      day.
