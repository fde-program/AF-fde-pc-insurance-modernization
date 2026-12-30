# T26: Start from what works, and say what doesn't

## User story

As Bea, I want to know which parts of last week's assistant and the Week 2 policy search work on
the storm claims before anything new is built on them, so that nobody builds on a broken step.

## Status

**Approved by Bea, 28 Dec.**

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. First build item. Estimate: **0.5 hours** (the test fix is already in, 8164be4).

## What we found (27 Dec)

- **The test suite was not clean after the Week 4 pack. Fixed.** Nine tests in
  `tests/test_claims_set.py` errored with `sqlite3.OperationalError: table agent_drafts already
  exists`: the pack's test made its own `agent_drafts` table to stand for "a learner's own table",
  but Week 3 already owns that table. The stand-in is now `my_drafts` (8164be4).
- **Week 2 policy search can't see 70 of the 100 storm homes.** Their policy documents are only in
  `fixtures/claims_set/policy_documents/` (138 files). The search reads
  `fixtures/policy_documents/` only. The first 12 storm claims are all covered; claims 13 to 100
  are mostly not.
- **The Week 3 assistant works on claim numbers (`JVM-CL-` and six digits).** The storm files are
  matched on submission ids (`RB-7801`), and claim numbers differ from fork to fork. The storm
  pipeline must look the claim up by submission id through `fnol_submissions`.

## What changes

- Done: the pack's test uses a table name the app doesn't own (`my_drafts`), so it still proves
  "your own table is left alone".
- The policy search reads both folders. Week 2's evaluation results don't change, because the old
  folder's documents are the same.
- A lookup from submission id to claim number, read-only, for the storm pipeline.

## Done when

- [x] Given the Week 4 pack installed, when `uv run pytest` runs, then all tests pass, including
      the nine in `tests/test_claims_set.py`. *Built: full `uv run pytest` passes on 30 Dec, `tests/test_claims_set.py` included.*
- [x] Given a storm home whose document is only in the new folder (for example one from
      `practice_28.jsonl`), when the policy search runs for its policy number, then it returns a
      passage from that document. Test names the policy. *Built: `tests/test_policy_search_new_folder.py::test_a_storm_home_only_in_the_new_folder_is_found` (JVM-HO-70635).*
- [x] Given the Week 2 evaluation questions, when they run again, then the scores are the same as
      in [policy-search-evaluation.md](../policy-search-evaluation.md). *Built: `tests/test_storm_fix_round.py::test_week2_policy_search_scores_are_unchanged` (15, 26, 24, 24 of 29).*
- [x] Given submission id `RB-7801` loaded by `scripts.claims_set storm`, when the lookup runs, then
      it returns that fork's claim number, and a test counting queries shows it read
      `fnol_submissions` only. *Built: `tests/test_storm_lookup.py::test_rb7801_maps_to_its_claim_number_with_one_read`.*

## No case

- A submission id that was never loaded returns "not loaded", not a guess and not another claim.

## Failure case

- The database is locked or missing: the lookup says the desk can't read it now and the job is
  retried by the runner later. No claim is created by the lookup.

## Open

- None. This is a fix list, not a new feature.
