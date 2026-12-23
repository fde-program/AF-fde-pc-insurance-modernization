# Next-request assistant: demo on real claims

The Week 3 demo for Dana: the assistant on a few claims from the desk, including an overnight
partner claim. It also answers the four questions from the client page. Everything here runs on the
local desk with AI wording switched off, so it needs no network.

## Set up (2 minutes)

```bash
uv run python -m scripts.reset_db         # the five sample claims
uv run python -m scripts.pressure surge   # replays the overnight partner traffic (adds 260017 to 260019)
uv run python run.py                      # http://127.0.0.1:8765
```

Choose **Eli Brooks, Claims adjuster** under "Switch role (demo)".

## The claims

| Claim | What it shows | What the assistant says |
| --- | --- | --- |
| JVM-CL-260016 | New, no evidence yet | Do this next: request the first evidence. Then two verified records are needed. |
| JVM-CL-260015 | One record waiting for a reviewer | Ask an evidence reviewer to verify the waiting record. |
| JVM-CL-260014 | Two verified records | Nothing missing; ready for a decision review. The decision stays with the adjuster. |
| JVM-CL-250902 | Decided before the January migration | Already decided, so no suggestion. The coverage shows the dwelling limit as not migrated, never as $0. |
| JVM-CL-260017 | Came in overnight through the partner connection | Request the first evidence, sent to the policyholder on the policy, not to the partner connection. |

For each one, point at **"What it looked at"**: the claim status and coverage lines it read, each a
link. Then show the draft note: the adjuster can edit it, copy it, or click **Discard draft** and
pick a reason, which records who turned it down, when and why, never the draft text (T22, T23).
Closing the list without a reason records nothing and keeps the draft.

## The four questions

**1. Pick a claim that came in overnight through the partner connection. Who does the app say
reported it, and who would the request go to?**
Open JVM-CL-260017. Under "Came in through" the page says it came through the partner connection, and
that the desk records only the system account (FNOL Partner Bridge), not the person who reported it.
The partner's message does name its sender ("reportedBy"), but the desk doesn't keep that field
today. The Next step panel says to send requests to the policyholder on the policy, because the
partner connection is a system and can't answer. Keeping the partner's sender is a possible ticket
for Luis. It needs a new column and no change to the 2019 partner format.

**2. Try your idea on a claim decided before the January migration. What does its coverage show,
and what must a draft never guess?**
Open JVM-CL-250902. Its coverage is the old format. The dwelling limit and the deductible never came
over, so the page says "The dwelling limit never came over from the old system, so it can't be
shown." A draft must never guess an amount or show $0. The claim is decided, so the assistant makes
no suggestion. Its legacy reference is the unknown placeholder, shown as "Unknown (pre-migration)"
and never matched to anything (see [the data report](data-reality-check.md)).

**3. What should happen when a tool returns nothing at all, or the model asks for something the
adjuster isn't allowed to do?**
- *Nothing found:* the assistant says what's missing in plain words ("No usable evidence has been
  added yet") and never invents a record.
- *The desk can't read the claim:* it says it can't read it right now and suggests nothing.
- *An unknown claim, or one the person may not see:* the same refusal, "That claim isn't available
  to you.", so a refusal gives nothing away.
- *Not allowed:* only adjusters see the panel. Service reps, reviewers and the technical lead don't.
  The claim agent can only *propose* a status change. It waits on the Approvals page until an
  adjuster approves it, and a proposal the claim's rules don't allow is shown as not applied.
  Details: [access rules](next-request-access.md) and the [workflow](next-request-workflow.md).

**4. Dana would like the assistant to send requests on its own. What would that change for the
customer, the audit trail and who is accountable?**
Our answer is not yet. It drafts, and the adjuster sends. The reasons, and what would have to be true
first, are in [Should the assistant send requests by itself?](next-request-auto-send.md).

## The spec, stories and tickets

- Tickets T13 to T23, each with its user story and "Done when" checklist: [docs/tickets](tickets/README.md).
- How it works, its failure paths and cost: [workflow](next-request-workflow.md).
- Who can use it: [access rules](next-request-access.md).
- How we know it finds the gap: [evaluation](next-request-evaluation.md).
