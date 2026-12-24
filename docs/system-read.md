# The Loss Desk: an honest read

For Dana Whitfield, December 2026. Every risk below was checked in the code. Those marked
_(seen)_ were also reproduced by running the desk.

## The short version

- **Where it stands:** we only examined a copy of the desk, on one machine with five sample
  claims, so nothing we did touched real data or money. If your live desk runs the same code, every
  risk below may apply to it today; the first three are the most urgent.
- **What's good:** the last contractor left a careful, well-tested system. The links to other
  systems (the partner intake feed, the Polaris policy feed, payment instructions) are the
  strongest part.
- **What needs fixing:** three things are most urgent, starting with the lack of a real sign-in.
  If your live desk runs this code, they may apply today; two of them depend on how it was set
  up. Two more (approval limits and evidence sign-off) come next.
- **What happens next:** please tell us today, if you can, who runs the live desk. We'll check
  before Friday and, if the urgent three apply, raise them with whoever runs it straight away.
  None of this blocks Friday's demo, which only reads. After Friday we'll propose fixes for all
  five, plus the work hand-out gap, since that's the morning job you described, each with rough
  effort so you can prioritise.

Update 23 December: our proposed fixes, with effort and an order, are in the
[risk-fix proposal](risk-fix-proposal.md).

## How a claim moves through the desk

1. **Opened** by a service rep or through the 2019 partner feed. The policy's coverage at that
   moment is copied onto the claim and never changes, even if Polaris updates the policy.
2. **Assigned** automatically, always to the same adjuster.
3. **Reviewed.** The adjuster can ask for more evidence, then resume review as long as at least
   one note on the claim, old or new, has been verified.
4. **Evidence.** Anyone but the technical lead can add notes. Only an evidence reviewer can verify
   or reject them. Note text is never edited.
5. **Ready for decision.** The adjuster can move the claim here once any two of its notes are
   verified.
6. **Decided** by an adjuster only, with a written reason. An approval needs an amount, checked
   against the coverage copied onto the claim.
7. **Payment instruction sent.** The approval and its payment instruction are saved together. A
   separate job sends the instruction to a local file standing in for payments; nothing is
   actually paid yet. After a crash it may send the same instruction twice, so your payments
   team needs to make sure a repeat isn't paid twice. We'd like to confirm that with them: who
   should we talk to?

The claim history and audit log record the opening, each status change, each evidence note and
review, and the decision, but not the assignment or the sending of payment instructions.

## What's in good shape

| Area | Why we can trust it |
| --- | --- |
| Partner feed | The 2019 format is pinned by tests. Repeat sends don't create duplicate claims. |
| Polaris feed | Late, out-of-order or damaged files are refused whole. Bad rows are set aside. Reloading a file does nothing. |
| Payment instructions | Saved with the approval. A crash mid-send is recovered by re-running the job. |
| History | No screen edits evidence text or the audit log, and a decided claim's status and decision are fixed. (Start-up can still erase them; see below.) |
| Older claims | Coverage from before the migration reads correctly. A figure that never came over shows as "Not migrated", never $0. |

All 41 automated tests pass. They show the desk does what it was built to do. They don't flag
the gaps below, and a few even lock in today's behaviour (the largest-limit check, skipping
claims with no limit, the built-in partner key), so fixing those means changing tests too.

**What we can't break.** Whatever we build keeps these as they are: the 2019 partner format,
exactly as partners send it; the Polaris feed's file rules; payment instructions that can be sent
more than once, which payments must handle; and history that's never rewritten.

## Risks

**Most urgent**

- **There's no real sign-in.** _(seen)_ Anyone can pick any role, including adjuster, and approve
  payments, with no password. Someone who knows the system can even pretend to be the partner
  feed. The groundwork is there: the desk checks every action against the chosen role. What's
  missing is proving who the person is.
- **Built-in default keys.** The desk uses secret keys to block forged form submissions and to
  recognise the partner feed. If none are set, it falls back to ones written in the code, which
  anyone with a copy of the code can read.
- **Start-up can wipe every record.** The desk reloads its sample data when it starts. If that
  sample data is ever updated, the reload erases every claim, note and audit entry.

**High**

- **Approvals are checked against the wrong limit.** The desk doesn't record which coverage a
  loss falls under, so it checks the amount against the policy's largest limit. _(seen)_ A
  $100,000 approval for a detached garage roof went through, although the limit for other
  structures, which covers detached garages, is $42,000. It was checked against the $420,000
  dwelling limit.
- **One person can sign off all the evidence a decision needs.** _(seen)_ An evidence reviewer
  added two notes and verified both, and the claim could then go for a decision. The adjuster
  decides on evidence nobody else has checked.

**Medium**

- **There's no way to hand out work.** _(seen)_ Every new claim goes to the same adjuster and
  can't be reassigned. The home screen's "Claims needing attention" is just the five newest
  claims, decided ones included. So the morning hand-out you described happens outside the desk.
- **New claims get made-up legacy case references that repeat.** _(seen)_ After about 200 new
  claims, claim 260219 got the same reference as claim 260014, and two more clashes followed
  soon after. After about 1,000, every new claim repeats an earlier one. These references go out
  on payment instructions, and the systems that match payments back to claims rely on them.
- **Claims with no usable limit skip the limit check.** Today that's only one older, decided
  claim. But the Polaris feed accepts a policy with no limits listed, and any new claim on it
  could be approved for any amount; the audit log just notes it wasn't checked.
- **A claim that's ready for decision can't go back.** If a gap turns up then, the only options
  are approve or deny.
- **Changed partner resends are thrown away.** If a partner resends a claim with different
  details (say, worse damage), the original stands. The desk keeps a counter and an audit entry
  but not the new details, and nobody owns following these up.

**Low**

- **Evidence can be added to a decided claim.** _(seen)_ A note was added to an approved claim and
  verified afterwards. The audit log shows when, but at a glance it can look like the decision
  relied on it.
- **Payment instructions only go out when someone runs the send job.** Nothing schedules it.

## What the January migration left behind

Two of the sample claims were decided before the migration. Both keep the old coverage format.
Each has one evidence note without a fingerprint (checksum), the tamper check newer notes get,
because the job adding fingerprints was paused. One of them, the water claim (250902),
also has a dwelling limit and a deductible that never came over, and an "unknown" placeholder
for its legacy case reference.

None of the five sample claims in our copy has audit-log entries, and their histories show only
the opening (plus the decision, for the older two). Notes still name who added them and, if
reviewed, who verified them, but no history backs that up. These gaps can't be filled in, so
anything new has to handle them for good. Ticket T2 looks at what this means for your real
claims.

## Where AI would plug in

The last contractor left four starting points for AI: a placeholder where a summary would go
(it only shortens text, and nothing uses it yet), a simple word search of a claim's evidence
notes, a list of which claims belong to which policyholder, and a written list of read-only
actions an AI could be allowed to take. No AI is connected to any of them. A question-and-answer
tool can be built on these and would only read claims, never change them.

It must not touch decisions, status changes, evidence reviews, payment instructions or either
feed. To be safe, we started from a strict rule: no policyholder names, addresses, contact
details, claim descriptions or old case references go to the AI. Evidence notes read like
descriptions, so we need your decision on them: by Wednesday 9 December for the made-up demo
claims, and later, perhaps with your compliance team, for real ones (questions 1 and 9 under
"What we need from you" in our plan for Friday's demo). If an AI were connected as things
stand, the search would pass it the first 180 characters of each matching note, and the list
would pass policyholder names, so we'll filter both first.

## Questions from Dana

_To fill in after we go through this together._
