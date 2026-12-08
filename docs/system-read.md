# The Loss Desk: an honest read

For Dana Whitfield. Written December 2026 after reading the code, docs and tests and running the
system. Everything flagged as a risk below was checked by running it, not just by reading the docs.

## The short version

The last contractor left a careful, well-tested system. The parts that talk to other systems
(the partner intake feed, the Polaris policy feed, payment instructions) are the strongest. The
weak spots are in the everyday claim rules: how much can be approved, who can sign off evidence,
and how work gets handed out. Two of those are worth fixing before anyone relies on the desk for
real money.

## How a claim moves through the desk

1. **Opened.** A service rep records the first notice, or a partner sends it in through the 2019
   intake feed. The policy's coverage at that moment is copied onto the claim and never changes
   after that, even if Polaris updates the policy later.
2. **Assigned.** Every new claim goes to the same adjuster automatically (see risks).
3. **Reviewed.** The adjuster moves it to "under review", and can ask for more evidence and come
   back to it.
4. **Evidence added and checked.** Anyone except the technical lead can add evidence notes. Only
   an evidence reviewer can mark a note verified or rejected. Notes are never edited afterwards.
5. **Ready for decision.** Needs at least two verified evidence notes.
6. **Decided.** Only an adjuster can approve or deny, with a written reason. An approval needs a
   dollar amount, which is checked against the coverage copied onto the claim.
7. **Paid.** An approval creates a payment instruction in the same step, so you can't get one
   without the other. A separate job sends it to payments. It may send the same instruction twice
   after a crash, and payments is expected to ignore the repeat.

Every step is recorded in the claim history and an audit log that is never rewritten.

## What's in good shape

| Area | Why we can trust it |
| --- | --- |
| Permissions | The server checks every action, not just the screen. Tests try forbidden actions directly and they're refused. |
| Partner intake (2019 feed) | The old format is pinned by tests. Repeat sends don't create duplicate claims, and changed resends are caught and logged. |
| Polaris policy feed | Late, out-of-order or damaged files are refused whole. Bad rows are set aside without blocking good ones. Loading the same file twice does nothing. |
| Payment instructions | Created in the same step as the approval. A crash mid-send is recovered by re-running the job. |
| History | Claims, evidence and the audit log are append-only. Decided claims are locked. |
| Old migrated data | Coverage from before the migration is read correctly, and limits that never came over show as "Not migrated", not $0. |

There are 41 automated tests across these areas, and all of them pass.

## Risks

**High**

- **Approvals are checked against the wrong limit.** The amount is compared to the largest limit
  on the policy, not the one that applies to the loss, and the deductible isn't taken off. In a
  test run, a $100,000 approval for a garage roof went through even though the policy's limit for
  other structures, garages included, is $42,000; it was checked against the $420,000 dwelling
  limit instead.
- **One person can sign off all the evidence a decision needs.** An evidence reviewer can add two
  notes and verify both themselves, and the claim then qualifies for a decision. There's no
  second pair of eyes.

**Medium**

- **There's no way to hand out work.** Every new claim is assigned to the same adjuster, and
  nothing in the desk can reassign it. The home screen shows counts and the five newest claims,
  not a queue. This is the job your supervisors do every morning, and today it happens outside the
  desk.
- **New claims get made-up legacy case references that repeat.** They're built from the last
  three digits of the claim number, so claim 260017 and claim 261017 would get the same one. These
  references go out on payment instructions, and downstream reconciliation still relies on them.
- **A claim that's ready for decision can't go back.** If the adjuster finds a gap at that point,
  the only options are approve or deny.
- **Changed partner resends are logged, but nobody owns them.** When a partner resends a claim
  with different details (for example, worse damage), the original stands and the change is only
  written to the audit log. Who reviews it is still an open decision.
- **Built-in default passwords.** The session secret and the partner feed key have fallback values
  written into the code. That's fine on a laptop, but dangerous if the desk is ever deployed
  without setting real ones.

**Low**

- **The role picker isn't a sign-in.** Anyone can pick any role, and a hand-crafted request can
  even pick the partner feed's system account. This is documented as a local-only convenience.
- **Old claims with unmigrated limits skip the limit check.** The approval goes through and the
  audit log notes it couldn't be checked. Today only already-decided claims are affected.
- **Payments only go out when someone runs the send job.** Nothing runs it on a schedule.

## The data isn't as clean as we were told

The two claims decided before the January migration still carry the old coverage format, an
unmigrated limit, an "unknown" legacy reference, and evidence notes whose checksums were never
filled in because the backfill job was paused. Because decided claims are locked, these never go
away, and anything new has to handle them. Ticket T2 counts exactly how much is affected.

## Where AI would plug in

The desk already has placeholders for this: a stand-in "model" that just trims text, a keyword
evidence search (available read-only at `/api/claims/<claim>/retrieval`), and descriptions of
read-only tools. Nothing calls the model placeholder yet. A question-and-answer tool can sit
there and only read.

It must not touch the claim decision, status change and evidence review steps, payment
instructions, the partner feed or the Polaris feed. It should never see policyholder names,
addresses or contact details.

## Questions from Dana

_To fill in after we go through this together._
