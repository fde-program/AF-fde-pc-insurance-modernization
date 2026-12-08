# T3: Ask questions about a claim

This is the "show me something quick" part. A supervisor picks a claim, asks a few questions in
plain English, and gets short answers that point back to the evidence. If it works, they can sort
the morning queue without reading every note end to end.

## Done when

- [ ] Anyone allowed to view a claim can pick one, open or decided, and type a question about it.
- [ ] Answers come only from that claim's evidence and the coverage frozen on the claim when it
      was opened, not the policy's current coverage, which can change. Nothing leaks in from other
      claims.
- [ ] Every answer shows links to the evidence notes it used. The links are always on screen,
      not hidden behind a click, and they're there on every answer, so the supervisor can open
      the note and check.
- [ ] If the evidence doesn't cover the question, it says so instead of making something up.
- [ ] If a coverage limit is missing, the answer says so plainly and never guesses. For claim
      250902 the dwelling limit never came over from the old system, so the answer says
      "Dwelling limit not found". It never shows `$0` or a made-up figure.
- [ ] Answers stick to facts. No "approve", "deny", "pay" or anything that sounds like a decision.
- [ ] Each answer shows which model answered and roughly what it cost.
- [ ] Asking questions never changes the claim, its evidence or its status.
- [ ] **Reading-time check:** we take five open claims. For each one, a supervisor decides who
      should get it using only the summary and its evidence links, without opening every note.
      We time that against reading all the notes, and the supervisor says whether the summary was
      enough to make the same call. The target is the same call on at least four of the five,
      in about half the time (to be agreed with Dana). We write down both times and every miss.
- [ ] We've shown it to Dana live on at least three claims: two open ones from the morning queue
      and claim 250902, which came over in the migration.

## Question for Dana

The desk has no "supervisor" role today, only service rep, adjuster, evidence reviewer and
technical lead. Which of these do her supervisors use, or do they need a role of their own?

## Not in this ticket

Questions across many claims at once, ranking the queue, or any buttons that take action
(assign, approve, change status).

## Pointers

Build on `ModelGateway` and `EvidenceRetriever` in `app/modernization/` instead of working around
them. Don't hook up the live model until T6 and T7 are done, including T6's question about
narratives; the deterministic gateway is fine for building until then. Read coverage from the
claim's `coverage_snapshot_json` through `coverage_view`; a limit with `amount_usd is None` is the
"not found" case.
