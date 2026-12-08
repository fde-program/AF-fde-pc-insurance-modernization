# The Loss Desk: an honest read

For Dana Whitfield, December 2026. Every risk below was checked in the code. Those marked
_(seen)_ were also reproduced by running the desk.

## The short version

The last contractor left a careful, well-tested system. The links to other systems (the partner
intake feed, the Polaris policy feed, payment instructions) are the strongest part. The weak
spots are in the everyday rules: how much can be approved, who can sign off evidence, and how
work gets handed out. Fix the two high risks before relying on it for real money. Separately, the
desk has no real sign-in and has built-in default keys. That's fine on a laptop, but both must be
replaced before it runs anywhere else.

## How a claim moves through the desk

1. **Opened** by a service rep or through the 2019 partner feed. The policy's coverage at that
   moment is copied onto the claim and never changes, even if Polaris updates the policy.
2. **Assigned** automatically, always to the same adjuster.
3. **Reviewed.** The adjuster can ask for more evidence, then resume once at least one note is
   verified.
4. **Evidence.** Anyone but the technical lead can add notes. Only an evidence reviewer can verify
   or reject them. Note text is never edited.
5. **Ready for decision** once two notes are verified.
6. **Decided** by an adjuster only, with a written reason. An approval needs an amount, checked
   against the coverage copied onto the claim.
7. **Paid.** The approval and its payment instruction are saved together. A separate job sends
   the instruction on. Today that means writing it to a local file standing in for the payments
   system, and after a crash it may send the same instruction twice, which payments must ignore.

For claims opened in the desk, the claim history and a never-rewritten audit log record the
opening, each status change, each evidence note and review, and the decision. They don't record
the automatic assignment or the sending of payment instructions.

## What's in good shape

| Area | Why we can trust it |
| --- | --- |
| Permissions | The server checks every action against the user's role, not just the screen. One test tries a forbidden action directly; other role combinations are enforced in code but not each tested. |
| Partner feed | The 2019 format is pinned by tests. Repeat sends don't create duplicate claims. |
| Polaris feed | Late, out-of-order or damaged files are refused whole. Bad rows are set aside. Reloading a file does nothing. |
| Payment instructions | Saved with the approval. A crash mid-send is recovered by re-running the job. |
| History | Evidence text and the audit log are never changed. A decided claim's status and decision are fixed. |
| Old data | Pre-migration coverage reads correctly, and limits that never came over show as "Not migrated", not $0. |

All 41 automated tests pass.

## Risks

**High**

- **Approvals are checked against the wrong limit.** The desk doesn't record which coverage a
  loss falls under, so it checks the amount against the policy's largest limit. _(seen)_ A
  $100,000 garage roof approval went through, although the limit for other structures, garages
  included, is $42,000. It was checked against the $420,000 dwelling limit.
- **One person can sign off all the evidence a decision needs.** _(seen)_ An evidence reviewer
  added two notes and verified both, and the claim qualified for a decision. The adjuster then
  decides on evidence nobody else has checked.

**Medium**

- **There's no way to hand out work.** _(seen)_ Every new claim goes to the same adjuster and
  can't be reassigned. The home screen's "Claims needing attention" is just the five newest
  claims, decided ones included. Your supervisors' morning job happens outside the desk.
- **New claims get made-up legacy case references that repeat.** They're built from the last
  three digits of the claim number. _(seen)_ After about 200 new claims, claim 260219 got the same
  reference as claim 260014, and two more clashes followed within 15 claims. After about 1,000,
  every new claim repeats an earlier one. These references go out on payment instructions, and
  downstream reconciliation relies on them.
- **A claim that's ready for decision can't go back.** If a gap turns up then, the only options
  are approve or deny.
- **Changed partner resends are thrown away.** If a partner resends a claim with different
  details (say, worse damage), the original stands and the partner gets a conflict reply. The
  desk keeps only a counter and an audit entry, not the new details, so nobody can see what
  changed. Who should follow these up is still undecided.
- **Built-in default keys.** The session secret and partner feed key have fallback values in the
  code, which is dangerous if the desk is deployed without real ones.

**Low**

- **Evidence can be added to a decided claim.** _(seen)_ A note was added to an approved claim and
  verified afterwards. The audit log shows when, but at a glance it can look like the decision
  relied on it.
- **The role picker isn't a sign-in.** _(seen)_ Anyone can pick any role, including adjuster,
  and a crafted request can pick the partner feed's system account. It's low risk only while the
  desk stays on a laptop. Anywhere else, anyone who can reach it could approve payments.
- **Old claims with unmigrated limits skip the limit check.** The audit log notes the gap. Only
  already-decided claims are affected today.
- **Payment instructions only go out when someone runs the send job.** Nothing schedules it.

## The data isn't as clean as we were told

Two claims were decided before the January migration. Both use the old coverage format, and each
has an evidence note with no checksum because the backfill job was paused. One (the denied water
claim) also has a limit that never came over and an "unknown" legacy reference. Neither has
audit-log entries or step-by-step history; only the opening and the decision came over. These
records can't be changed, so anything new has to handle them for good. Ticket T2 counts the full
extent.

## Where AI would plug in

The desk has placeholders ready: a stand-in "model" that just trims text, a read-only keyword
evidence search, and descriptions of read-only tools. Nothing calls the model yet. A
question-and-answer tool can sit there and only read.

It must not touch decisions, status changes, evidence reviews, payment instructions or either
feed. It must never see policyholder names, addresses, contact details or old case references.
Whether it may see claim descriptions and evidence text is an open question (ticket T6), since
answering questions depends on them. The placeholders return some of this data today, so it needs
filtering before a model is connected.

## Questions from Dana

_To fill in after we go through this together._
