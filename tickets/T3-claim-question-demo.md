# T3: Summarise a claim and answer questions about it

This is the "show me something quick" part. A supervisor opens a claim and sees a short summary
of its evidence, then asks questions in plain English and gets short answers. Everything points
back to the evidence. If it works, they can sort the morning queue without reading every note end
to end.

## Done when

- [ ] Anyone allowed to view a claim can open one, open or decided, see its summary and type a
      question about it.
- [ ] The summary and answers come only from that claim's evidence notes and the coverage copied
      onto the claim when it was opened, not the policy's current coverage, which can change.
      Nothing leaks in from other claims.
- [ ] Every summary and answer shows links to what it was based on, always on screen:
  - [ ] links to the evidence notes it used
  - [ ] a link to the claim's coverage section when the answer is about coverage
  - [ ] a list of the notes it searched when it found nothing
- [ ] If the evidence doesn't cover the question, it says so instead of making something up.
- [ ] If a limit or deductible is missing, the answer says so plainly and never guesses. For
      claim 250902 it says "Dwelling limit not found: it was not migrated from the old system."
      (The claim page already labels the same figure "Not migrated".) It never shows $0 or a
      made-up figure.
- [ ] It doesn't summarise or explain the claim's status or decision. Asked about them, it says
      "Decisions are recorded on the claim page by the adjuster." Answers never say approve, deny,
      pay or anything that sounds like a decision.
- [ ] Each summary and answer shows which AI model wrote it and roughly what it cost.
- [ ] Using it never changes the claim, its evidence or its status.
- [ ] **Reading-time check.** We add five sample open claims that look like a typical
      post-storm claim, each with eight to twelve evidence notes. For each, a supervisor decides
      what the claim needs next and how urgent it is, once from the summary and its links alone
      and once by reading every note. We time both.
  - [ ] Same call on at least four of the five claims.
  - [ ] Summary route takes no more than 50% of the read-everything time in total.
  - [ ] Dana has confirmed both targets before the test, and we write down both times and every
        miss.
- [ ] We've shown it to Dana live on at least three claims: two of the open claims and claim
      250902.

## Not in this ticket

Summaries across many claims at once, ranking the queue, or any buttons that take action
(assign, approve, change status).

## Pointers

Build on `ModelGateway` and `EvidenceRetriever` in `app/modernization/` instead of working around
them. Don't connect the live model until T6 and T7 are done and Dana has answered question 1 in
the README. Read coverage from the claim's `coverage_snapshot_json` through `coverage_view`; a line
with `amount_usd is None` is the "not found" case (250902's deductible is also missing). The
sample claims go in a new fixture file, are fictional, and don't change the existing seed.
