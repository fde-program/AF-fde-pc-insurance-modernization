# What's missing on today's claims (T13)

Checked on 21 December 2026 against the deterministic seed (`scripts.reset_db`). Coverage is read
through `coverage_view` only. Ticket: [T13](tickets/T13-what-is-missing-today.md).

## Every claim

| Claim | Status | Evidence | What's missing |
| --- | --- | --- | --- |
| JVM-CL-260016 | SUBMITTED | none | Any evidence at all; nobody has started the review |
| JVM-CL-260015 | EVIDENCE_REQUIRED | 1 received, 0 verified | The received record needs verifying, and one more verified record is needed for a decision review |
| JVM-CL-260014 | UNDER_REVIEW | 2 verified | Nothing for the evidence rule; ready to ask for a decision review |
| JVM-CL-250871 | APPROVED (decided) | 2 verified | Nothing: decided claims are shown as decided, never as missing something |
| JVM-CL-250902 | DENIED (decided) | 1 verified | Decided, so nothing is suggested. Its dwelling limit and deductible never came over from the old system |

## Kinds of missing item

1. **No evidence yet** (260016).
2. **Evidence received but not verified** (260015).
3. **Fewer than two verified records**, which a decision review needs (260015).
4. **A limit or deductible that never came over** from the old system: a generation-1 value of 0.
   Only 250902 has one today (dwelling limit and deductible). It is shown as not migrated, never
   as $0, and the adjuster is pointed to the original records (T18).
5. **A status that hasn't moved** (260016 is still SUBMITTED). How long counts as "stuck" is a
   question below.

## Legacy cases, listed separately

- **Generation-1 coverage:** 250871 and 250902. Only 250902 has not-migrated values.
- **Empty backfill checksums:** one evidence record each on 250871 and 250902. These are legacy
  records, not a missing item, and are not cleaned up.
- **Unknown case reference** (`AS400-000000`): 250902. It means "unknown, pre-migration" and is
  never matched to anything.

## Questions for Dana and Kwame

1. Does a claim need particular kinds of evidence (photos, an estimate, a police report) by loss
   type, or is "two verified records" the only rule?
2. After how many days should a SUBMITTED or EVIDENCE_REQUIRED claim count as stuck?
3. When two items are missing, should the assistant name both, or only the first one to fix?
