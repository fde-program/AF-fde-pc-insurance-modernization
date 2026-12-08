# The Loss Desk: an honest read

For Dana Whitfield, December 2026. Every risk below was checked in the code. Those marked
_(seen)_ were also reproduced by running the desk.

## The short version

- **Where it stands:** the copy of the desk we were handed runs on one machine with sample claims.
  No real policyholder data or money goes through it, so none of the risks below is hurting
  anyone today.
- **What's good:** the last contractor left a careful, well-tested system. The links to other
  systems (the partner intake feed, the Polaris policy feed, payment instructions) are the
  strongest part.
- **What needs fixing:** three things must be fixed before real claims go in, starting with the
  lack of a real sign-in. Two more (approval limits and evidence sign-off) should be fixed before
  relying on it for real money.
- **What happens next:** none of this blocks Friday's demo, which only reads. After Friday we'll
  propose fixes for these five, with rough effort, for you to prioritise.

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
   actually paid yet. After a crash it may send an instruction twice, which payments must ignore.

The claim history and audit log record the opening, each status change, each evidence note and
review, and the decision, but not the assignment or the sending of payment instructions.

## What's in good shape

| Area | Why we can trust it |
| --- | --- |
| Partner feed | The 2019 format is pinned by tests. Repeat sends don't create duplicate claims. |
| Polaris feed | Late, out-of-order or damaged files are refused whole. Bad rows are set aside. Reloading a file does nothing. |
| Payment instructions | Saved with the approval. A crash mid-send is recovered by re-running the job. |
| History | No screen edits evidence text or the audit log, and a decided claim's status and decision are fixed. (Start-up can still erase them; see below.) |
| Older claims | Coverage from before the migration reads correctly. A limit that never came over shows as "Not migrated", never $0. |

All 41 automated tests pass.

## Risks

**Must fix before real claims go in**

- **There's no real sign-in.** _(seen)_ Anyone can pick any role, including adjuster, and approve
  payments, with no password. A crafted request can even pick the partner feed's system account.
  The groundwork is there: the server checks every action against the chosen role. What's
  missing is proving who the person is.
- **Built-in default passwords.** The passwords the desk uses to protect its forms and to recognise
  the partner feed have fallback values written into the code.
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
  on payment instructions, and downstream reconciliation relies on them.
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

Two claims were decided before the migration. Both keep the old coverage format. Each has one
evidence note without a fingerprint (checksum), the tamper check newer notes get, because the job
adding fingerprints was paused. One of them, the denied water claim (250902), also has a dwelling
limit that never came over and an "unknown" placeholder for its legacy case reference.

None of the five claims in the desk has audit-log entries, and their histories show only the
opening (plus the decision, for the older two). Notes still name who added them and, if
reviewed, who verified them, but no history backs that up. These gaps can't be filled in, so
anything new has to handle them for good. Ticket T2 will count the full extent.

## Where AI would plug in

The desk has placeholders ready: a stand-in "model" that just trims text, a keyword evidence
search, a claim-relationship export, and descriptions of read-only tools. Nothing calls the
model yet. A question-and-answer tool can sit there and only read.

It must not touch decisions, status changes, evidence reviews, payment instructions or either
feed. It must never see policyholder names, addresses, contact details or old case references,
and today's project rules also forbid sending claim descriptions (narratives) to a model. Whether
evidence notes may go, with personal details removed, is the one question we need you to answer
before Friday (ticket T6), since answering questions depends on them. The placeholders already
hand out evidence text, and the relationship export lists policyholder names, so they need
filtering first.

## Questions from Dana

_To fill in after we go through this together._
