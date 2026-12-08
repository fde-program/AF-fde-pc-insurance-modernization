# The Loss Desk: an honest read

For Dana Whitfield. Written December 2026 after reading the code, docs and tests and running the
system. Every risk below was checked in the code, and the two high risks plus the assignment,
reference, late-evidence and role-picker ones were also reproduced by running the desk.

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
   without the other. A separate job sends it on. Today that means writing it to a local file
   that stands in for the payments system; there's no live connection yet. It may send the same
   instruction twice after a crash, and payments is expected to ignore the repeat.

Opening the claim, every status change, every evidence note and review, and the decision are
recorded in the claim history and in an audit log that is never rewritten. The automatic
assignment and the sending of payment instructions are not; they're only stored on the claim and
the instruction themselves.

## What's in good shape

| Area | Why we can trust it |
| --- | --- |
| Permissions | The server checks every action, not just the screen. Tests try forbidden actions directly and they're refused. |
| Partner intake (2019 feed) | The old format is pinned by tests. Repeat sends don't create duplicate claims, and changed resends are caught and logged. |
| Polaris policy feed | Late, out-of-order or damaged files are refused whole. Bad rows are set aside without blocking good ones. Loading the same file twice does nothing. |
| Payment instructions | Created in the same step as the approval. A crash mid-send is recovered by re-running the job. |
| History | Evidence text is never edited and the audit log is never rewritten. A decided claim's status and decision can't be changed. |
| Old migrated data | Coverage from before the migration is read correctly, and limits that never came over show as "Not migrated", not $0. |

There are 41 automated tests across these areas, and all of them pass.

## Risks

**High**

- **Approvals are checked against the wrong limit.** The desk doesn't record which coverage a
  loss falls under, so it can only compare the amount to the largest limit on the policy. In a
  test run, a $100,000 approval for a garage roof went through even though the policy's limit for
  other structures, garages included, is $42,000; it was checked against the $420,000 dwelling
  limit instead.
- **One person can sign off all the evidence a decision needs.** An evidence reviewer can add two
  notes and verify both themselves, and the claim then qualifies for a decision. There's no
  second pair of eyes.

**Medium**

- **There's no way to hand out work.** Every new claim is assigned to the same adjuster, and
  nothing in the desk can reassign it. The home screen's "Claims needing attention" list is just
  the five newest claims, including ones already decided, not a queue. This is the job your
  supervisors do every morning, and today it happens outside the desk.
- **New claims get made-up legacy case references that repeat.** They're built from the last
  three digits of the claim number, and they can clash with the references existing claims
  already have. In a test run the first repeat came after about 200 new claims: claim 260219 got
  the same reference as claim 260014. After that, they repeat every 1,000 claims. These references
  go out on payment instructions, and downstream reconciliation still relies on them.
- **A claim that's ready for decision can't go back.** If the adjuster finds a gap at that point,
  the only options are approve or deny.
- **Changed partner resends are logged, but nobody owns them.** When a partner resends a claim
  with different details (for example, worse damage), the original stands and the change is only
  written to the audit log. Who reviews it is still an open decision.
- **Built-in default passwords.** The session secret and the partner feed key have fallback values
  written into the code. That's fine on a laptop, but dangerous if the desk is ever deployed
  without setting real ones.

**Low**

- **Evidence can still be added to a decided claim.** In a test run, a new note was added to an
  approved claim and verified afterwards, and the page still offers the button. The audit log
  shows when it happened, but at a glance it can look like the decision relied on it.
- **The role picker isn't a sign-in.** Anyone can pick any role, and a hand-crafted request can
  even pick the partner feed's system account. This is documented as a local-only convenience.
- **Old claims with unmigrated limits skip the limit check.** The approval goes through and the
  audit log notes it couldn't be checked. Today only already-decided claims are affected.
- **Payments only go out when someone runs the send job.** Nothing runs it on a schedule.

## The data isn't as clean as we were told

The two claims decided before the January migration still carry the old coverage format, an
unmigrated limit, an "unknown" legacy reference, and evidence notes whose checksums were never
filled in because the backfill job was paused. Decided claims and their history can't be
changed, so these never go away, and anything new has to handle them. Ticket T2 counts exactly
how much is affected.

## Where AI would plug in

The desk already has placeholders for this: a stand-in "model" that just trims text, a keyword
evidence search (available read-only at `/api/claims/<claim>/retrieval`), and descriptions of
read-only tools. Nothing calls the model placeholder yet. A question-and-answer tool can sit
there and only read.

It must not touch the claim decision, status change and evidence review steps, payment
instructions, the partner feed or the Polaris feed. It should never see policyholder names,
addresses, contact details or old case references.

## Questions from Dana

_To fill in after we go through this together._
