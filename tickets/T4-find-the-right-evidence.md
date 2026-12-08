# T4: Pull up the right evidence notes

T3's answers are only as good as the notes it finds. Supervisors won't phrase questions the way
the notes are written, so plain keyword matching isn't going to cut it.

## Done when

- [ ] It finds the right note even when the wording is different. For example, "what part of the
      detached structure needs repair?" should find the repair estimate about replacing roofing.
- [ ] It never returns a note from a different claim.
- [ ] It handles negatives. For example, "was the vehicle moving?" should find the driver's
      statement saying it was stationary, and answer correctly.
- [ ] All three cases in `training/evaluation/rag_cases.json` pass: the expected notes come back
      and none of the forbidden ones do.
- [ ] One command runs the evaluation and prints pass or fail for each case.
- [ ] We compare the results against today's keyword search, so we can show it's better, not just
      say it.
- [ ] Notes without a checksum still turn up in results, flagged as "no checksum". (Don't call them
      "unverified"; in the desk, verified means a reviewer has checked the evidence.)

## How Dana judges Friday

Friday is a live demo. Dana ticks these off herself:

- [ ] She picks a claim and asks her own questions, not ones we prepared.
- [ ] Every answer shows evidence links, and when she opens one, the note says what the answer
      says.
- [ ] On claim 250902, asking about the dwelling limit gets "Dwelling limit not found", not a
      number.
- [ ] No answer sounds like a decision (approve, deny, pay).
- [ ] With the model switched off, she sees the evidence notes and an "AI summary unavailable"
      message, and the desk keeps working.
- [ ] We show the reading-time check from T3: times with and without the summary, and any misses.
- [ ] We show the three evaluation cases passing on screen.

## Not in this ticket

Searching across all claims or the policy documents library.

## Pointers

Swap in a new retriever behind the `EvidenceRetriever` protocol and keep
`KeywordEvidenceRetriever` around as the baseline. rag-001 is expected to fail on the keyword
version today, which is the point.

Put new tests in new files. `tests/test_handoff.py` checks fixed hashes of
`tests/test_modernization_baseline.py` and a few others, so editing those files breaks it.
