# T4: Find the right evidence notes

T3's summaries and answers are only as good as the notes it finds. Supervisors won't phrase
questions the way the notes are written, so plain word matching isn't enough.

## Done when

- [ ] It finds the right note even when the wording is different. For example, "what part of the
      detached structure needs repair?" should find the repair estimate about replacing roofing.
- [ ] It never returns a note from a different claim.
- [ ] It handles negatives. For example, "was the vehicle moving?" should find the driver's
      statement saying it was stationary.
- [ ] A test question counts as passed only if the right note comes first with a higher score than
      every other note (a tie doesn't count), and no note it should avoid comes back.
- [ ] Our test questions are the three in `training/evaluation/rag_cases.json` plus at least
      five more written from T3's sample claims, including reworded questions.
- [ ] One command runs every test question and prints pass or fail for each.
- [ ] We compare against today's word-matching search. Today it passes two of the three original
      questions; it ties the right note with an unrelated one on the first. The new search passes
      all of them.
- [ ] Notes without a fingerprint still turn up, flagged "no fingerprint". (Not "unverified":
      in the desk, verified means a reviewer has checked the note.)

## How you judge Friday

Friday is a live demo. You tick these off yourself:

- [ ] You pick a claim and ask your own questions, not ones we prepared.
- [ ] Every summary and answer shows links, and when you open one, it says what the answer says.
- [ ] On claim 250902, asking about the dwelling limit gets "Dwelling limit not found", not a
      number.
- [ ] Nothing sounds like a decision (approve, deny, pay).
- [ ] With the AI switched off, you see the full evidence notes and an "AI summary unavailable"
      message, and the desk keeps working.
- [ ] We show the reading-time check from T3: times with and without the summary, and any misses.
- [ ] We show the test questions where the right note is worded differently from the question.
      The new search finds the right note every time, and today's search misses at least one.

**What Friday depends on:** your answer to question 1 in the README by Wednesday, and T5 to T8
being done. Without the answer, Friday still shows the evidence search, the "not found" check,
the links and the "unavailable" message, but no written summaries or answers.

## Not in this ticket

Searching across all claims or the policy documents library.

## Pointers

Swap in a new retriever behind the `EvidenceRetriever` protocol and keep
`KeywordEvidenceRetriever` as the baseline. Under the pass rule above, the baseline fails rag-001
(it ties 260041 and 260042 at 0.143) and passes rag-002 and rag-003. Put new tests in new files.
`tests/test_handoff.py` checks fixed hashes of `tests/test_modernization_baseline.py` and a few
others, so editing those files breaks it.
