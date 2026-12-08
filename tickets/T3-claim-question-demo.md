# T3: Ask questions about a claim

This is the "show me something quick" part. A supervisor picks a claim, asks a few questions in
plain English, and gets short answers that point back to the evidence. If it works, they can sort
the morning queue without reading every note end to end.

## Done when

- [ ] Anyone allowed to view a claim can pick one, open or decided, and type a question about it.
- [ ] Answers come only from that claim's evidence and the coverage frozen on the claim when it
      was opened, not the policy's current coverage, which can change. Nothing leaks in from other
      claims.
- [ ] Each answer lists the evidence notes it used, so the supervisor can check.
- [ ] If the evidence doesn't cover the question, it says so instead of making something up.
- [ ] Unmigrated coverage shows as "not migrated", not `$0`.
- [ ] Answers stick to facts. No "approve", "deny", "pay" or anything that sounds like a decision.
- [ ] Each answer shows which model answered and roughly what it cost, including when it fell
      back to the free local version.
- [ ] Asking questions never changes the claim, its evidence or its status.
- [ ] We've shown it to Dana live on at least three claims: two open ones from the morning queue
      and one older claim that came over in the migration.

## Question for Dana

The desk has no "supervisor" role today, only service rep, adjuster, evidence reviewer and
technical lead. Which of these do her supervisors use, or do they need a role of their own?

## Not in this ticket

Questions across many claims at once, ranking the queue, or any buttons that take action
(assign, approve, change status).

## Pointers

Build on `ModelGateway` and `EvidenceRetriever` in `app/modernization/` instead of working around
them. Don't hook up the live model until T6 is done, including its question about narratives; the
deterministic gateway is fine for demos until then. Read coverage from the claim's
`coverage_snapshot_json` through `coverage_view`.
