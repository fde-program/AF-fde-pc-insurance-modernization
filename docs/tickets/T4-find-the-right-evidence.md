# T4: Find the right evidence notes

## User story

As a claim supervisor, I want the right note found even when I word things differently, so that answers are based on the right evidence.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- Question 1 (notes to the AI service): taken as no, so no note text goes to any AI service. The
  search runs locally and shows links.
- Questions 3 and 4: the same targets as T3, untimed until a supervisor's hour is given. The
  Friday checklist stays Dana's to tick.

## Status

Update 23 Dec: the new note search is on the claim page, with its evaluation
([evidence-search-evaluation.md](../evidence-search-evaluation.md)). 9 of 16 done. It passes
all three original questions but misses 7 of our 14 storm questions; the misses are listed
first in that page. The seven open boxes are Dana's Friday checklist, which she ticks herself.

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 3 of 16 done; the open boxes say why.

Status on 9 Dec: Not started

Pull requests:

- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

T3's summaries and answers are only as good as the notes it finds. Supervisors won't phrase
questions the way the notes are written, so plain word matching isn't enough.

## Done when

- [x] It finds the right note even when the wording is different. For example, "what part of the
      detached structure needs repair?" should find the repair estimate about replacing roofing.
      (app/modernization/evidence_search.py, now the claim page's search via app/main.py; the
      example passes, tests/test_t4_evidence_search.py. Not every rewording works yet: 7 of 14
      storm questions miss, see [evidence-search-evaluation.md](../evidence-search-evaluation.md))
- [x] It never returns a note from a different claim. (app/modernization/local_baseline.py
      searches one claim's notes; tests/test_modernization_baseline.py. The new search reads
      only the claim's own notes too: tests/test_t4_evidence_search.py)
- [x] It handles negatives. For example, "was the vehicle moving?" should find the driver's
      statement saying it was stationary. (Opposite states share a word group and "not" never
      drops a note, app/modernization/evidence_search.py; the example passes. Of the nine storm
      negatives, six pass: see [evidence-search-evaluation.md](../evidence-search-evaluation.md))
- [x] The search sends no note text to any outside AI service unless Dana has said yes (question 1
      for the made-up claims, waiting on Dana; question 9 for real ones), and then only with names, addresses and
      contact details removed. Without a yes, it runs entirely on the desk's own machine.
      (the new note search runs on the desk's own machine, with no network and no AI service,
      app/modernization/evidence_search.py; tests/test_t4_evidence_search.py checks its imports)
- [x] A test question counts as passed only if the right note comes first with a higher score than
      every other note (a tie doesn't count), and no note it should avoid comes back.
      (scripts/evaluate_evidence_search.py `judge`; tests/test_t4_evidence_search.py)
- [x] Our test questions are the three the last contractor left, plus at least five more written
      from T3's storm claims, including reworded questions. (the three in
      training/evaluation/rag_cases.json, unchanged, plus 14 in
      training/evaluation/storm_evidence_cases.json from fixtures/storm_claims/storm_claims.json)
- [x] One command runs every test question and prints pass or fail for each.
      (`uv run python -m scripts.evaluate_evidence_search`, for both searches;
      tests/test_t4_evidence_search.py)
- [x] We compare against today's word-matching search. Today it passes two of the three original
      questions; on the first it gives the right note and the claim's loss statement equal
      scores. The new search passes all of them. (Confirmed: word search 2 of 3 with the rag-001
      tie, new search 3 of 3. On all 17 questions: 4 against 10. See
      [evidence-search-evaluation.md](../evidence-search-evaluation.md))
- [x] Notes without a fingerprint still turn up, with the same "Awaiting backfill" label the claim
      page already uses. (Not "unverified": in the desk, verified means a reviewer has checked the
      note.) (app/templates/claim_detail.html note search results; tests/test_carry_forward_week1.py,
      still passing with the new search)

## Your Friday checklist

Friday is a live demo. You tick these off yourself:

- [ ] You pick a claim and ask your own questions, not ones we prepared. (Not done: Dana ticks this herself; no record in the repo; carried forward)
- [ ] Every summary and answer shows links, and when you open one, it says what the answer says. (Not done: Dana ticks this herself; no record in the repo; carried forward)
- [ ] On claim 250902, the summary and any answer about coverage say "The dwelling limit never
      came over from the old system, so it can't be shown." and "The deductible never came over
      from the old system, so it can't be shown." They show no amount, and nothing suggests
      whether the loss is or isn't covered. (Not done: Dana ticks this herself; no record in the repo; carried forward)
- [ ] Nothing the summaries or answers say sounds like a decision (approve, deny, pay). (Not done: Dana ticks this herself; no record in the repo; carried forward)
- [ ] With the AI switched off, you see the full evidence notes and the message "AI summaries
      are switched off. The full evidence record is below.", and the desk keeps working. (Not done: Dana ticks this herself; no record in the repo; carried forward)
- [ ] We show the reading-time check from T3: times with and without the summary, and any misses,
      if Dana confirms the targets and a supervisor's hour; otherwise it moves to next week. (Waiting
      on Dana: question 3 / a supervisor's hour; the kit is ready in
      [reading-time-check.md](../reading-time-check.md). Dana ticks this herself)
- [ ] We show how often the new search finds the right note on our prepared test questions,
      compared with today's search, including any it misses. (Ready to show:
      [evidence-search-evaluation.md](../evidence-search-evaluation.md). Dana ticks this herself)

If the answer to question 1 or 2 was no, skip "Nothing the summaries or answers say sounds like
a decision", and the reading-time box covers the search-and-links version described below. If
the reading-time check or the new search wasn't ready, mark that box "next week".

Also available if you'd like to see them: a demonstration that a save containing a test key is
blocked, and that the code history has been scanned and is clean (T7); and our tests passing with
no internet connection (T8).

**Friday works either way** (Dana, 9 December: "Plan Friday so it works either way"). Questions
1, 3 and 4 are waiting on Dana, and nothing is built on them. If question 1 is still open or the
answer is no, Friday shows the evidence search with its links, claim 250902 showing "The dwelling
limit never came over from the old system, so it can't be shown." with no amount, and the "AI
summary unavailable" message. There are no AI-written summaries or answers. You can still ask your
own questions: you get links to the notes that match, not a written answer. The reading-time check
then times a supervisor using the search and its links against reading every note, with the same
targets.

## Not in this ticket

Searching across all claims or the policy documents library.

## Pointers

The original three questions are in `training/evaluation/rag_cases.json`. Swap in a new retriever
behind the `EvidenceRetriever` protocol and keep `KeywordEvidenceRetriever` as the baseline. Under
the pass rule above, the baseline fails rag-001 (it ties 260041 and the loss statement 260042 at
0.143) and passes rag-002 and rag-003. A hosted embedding service counts as an outside AI service.
Put new tests in new files. `tests/test_handoff.py` checks fixed hashes of
`tests/test_modernization_baseline.py` and a few others, so editing those files breaks it.
