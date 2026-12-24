# Counting the migration gaps on your live desk (T2)

For Dana Whitfield's team, December 2026. Our [data reality check](data-reality-check.md) found
the kinds of gaps the January migration left, but only on five made-up claims. These steps give
the real counts on your live desk. Each check is one question to the desk's database. Nothing is
changed, and the answers are counts, not names.

Who runs it: someone on your side with read-only access to the live desk's database (question 10
in our [Week 1 tickets](tickets/README.md)). It takes about 30 minutes. No engineering skill is
needed beyond copying and pasting.

## Before you start: nothing can change

1. **Work on a copy if you can.** Ask whoever runs the live desk for a copy of its database file
   (by default `.local/loss-desk.db`, or wherever `LOSS_DESK_DB` points). A copy taken with
   `sqlite3 loss-desk.db ".backup loss-desk-copy.db"` is safe to take while the desk is running.
2. **Open it read-only**, even if it's a copy:

   ```text
   sqlite3 -readonly loss-desk-copy.db
   ```

   With `-readonly`, the database refuses any change, so a mistyped line can't harm anything.
   Every check below only reads (`SELECT`).
3. **Paste each check** at the `sqlite>` prompt and write the answer in the table at the end.
   Type `.quit` when you're done.
4. **Keep the answers to counts and claim numbers.** No check prints a policyholder's name,
   address, contact details, claim description or old case reference, and please don't add one.

If your live desk keeps its records somewhere other than SQLite, the same questions apply; your
technical team can adapt the wording.

## The checks

Next to each check is the answer our made-up copy gives, so you can tell the check ran properly.
We ran every one against a freshly set-up copy of the sample desk on 23 December 2026.

### A. Coverage and figures that never came over

**A1. Claims whose coverage is still in the old format (cents).** Sample copy: **2**.

```sql
SELECT COUNT(*) AS old_format_claims
FROM claims c
WHERE json_extract(c.coverage_snapshot_json, '$.schemaVersion') = 1;
```

**A2. Policies still in the old format.** Sample copy: **0**. New claims copy their coverage
from the policy, so anything above 0 here means new claims will start in the old format too.

```sql
SELECT COUNT(*) AS old_format_policies
FROM policies p
WHERE json_extract(p.coverage_json, '$.schemaVersion') = 1;
```

**A3. Claims with a limit that never came over (stored as 0).** Sample copy: **1** (250902).

```sql
SELECT COUNT(*) AS claims_missing_a_limit
FROM claims c
WHERE json_extract(c.coverage_snapshot_json, '$.schemaVersion') = 1
  AND EXISTS (
    SELECT 1 FROM json_each(c.coverage_snapshot_json, '$.covLines') line
    WHERE json_extract(line.value, '$.lim') = 0
  );
```

**A4. Claims with a deductible that never came over (stored as 0).** Sample copy: **1**
(250902).

```sql
SELECT COUNT(*) AS claims_missing_a_deductible
FROM claims c
WHERE json_extract(c.coverage_snapshot_json, '$.schemaVersion') = 1
  AND (json_extract(c.coverage_snapshot_json, '$.dedAmt') = 0
       OR json_extract(c.coverage_snapshot_json, '$.cdedAmt') = 0);
```

**A5. Claims with no limit the desk can check an approval against.** Sample copy: **1**
(250902). This is A3 plus any claim whose coverage lists no limits at all. On these claims the
desk lets an approval through without a limit check (see risk 8 in the
[fix proposal](risk-fix-proposal.md)). Add `AND c.status NOT IN ('APPROVED', 'DENIED')` before the
final `;` to count only open ones; sample copy: **0**.

```sql
SELECT COUNT(*) AS claims_without_a_usable_limit
FROM claims c
WHERE (
  (
    json_extract(c.coverage_snapshot_json, '$.schemaVersion') = 1
    AND (
      NOT EXISTS (SELECT 1 FROM json_each(c.coverage_snapshot_json, '$.covLines'))
      OR EXISTS (
        SELECT 1 FROM json_each(c.coverage_snapshot_json, '$.covLines') line
        WHERE json_extract(line.value, '$.lim') = 0
      )
    )
  )
  OR (
    COALESCE(json_extract(c.coverage_snapshot_json, '$.schemaVersion'), 0) <> 1
    AND NOT EXISTS (
      SELECT 1 FROM json_each(c.coverage_snapshot_json) item
      WHERE item.key NOT IN ('schema_version', 'deductible', 'collision_deductible')
    )
  )
);
```

**A6. Active policies with no limits listed.** Sample copy: **0**. Any new claim on one of these
skips the limit check.

```sql
SELECT COUNT(*) AS active_policies_without_limits
FROM policies p
WHERE p.status = 'ACTIVE'
  AND COALESCE(json_extract(p.coverage_json, '$.schemaVersion'), 0) <> 1
  AND NOT EXISTS (
    SELECT 1 FROM json_each(p.coverage_json) item
    WHERE item.key NOT IN ('schema_version', 'deductible', 'collision_deductible')
  );
```

**A7. Claims whose frozen coverage differs from their policy's coverage today.** Sample copy:
**2** (the two older claims). Expected and correct: a claim keeps the coverage it was opened
with. The number shows how many claims are judged on coverage that has since changed. It compares
the stored text, so a policy re-sent with the same figures in a different order also counts.

```sql
SELECT COUNT(*) AS claims_with_changed_policy_coverage
FROM claims c JOIN policies p ON p.id = c.policy_id
WHERE c.coverage_snapshot_json <> p.coverage_json;
```

### B. Old case references

**B1. Claims with the "unknown" placeholder instead of a real legacy case reference.** Sample
copy: **1** (250902).

```sql
SELECT COUNT(*) AS unknown_reference_claims
FROM claims c
WHERE c.legacy_case_ref = 'AS400-000000';
```

**B2. Claims that share a legacy case reference with another claim** (the placeholder is left
out: it's not a real reference). Sample copy: **0**. Each new claim gets a made-up reference that
starts repeating after about 200 new claims (risk 7 in the [fix proposal](risk-fix-proposal.md)),
so on a busy live desk expect more than 0. When we added 203 test claims to a scratch copy, this
check gave **2** (260014 and 260219).

```sql
SELECT COUNT(*) AS claims_sharing_a_reference
FROM claims c
WHERE c.legacy_case_ref <> 'AS400-000000'
  AND c.legacy_case_ref IN (
    SELECT legacy_case_ref FROM claims GROUP BY legacy_case_ref HAVING COUNT(*) > 1
  );
```

**B3. Payment instructions that carry the placeholder or a shared reference.** Sample copy:
**0**. These are the ones your payments team may not be able to match back to a claim.

```sql
SELECT COUNT(*) AS instructions_with_unmatchable_reference
FROM payment_instructions pi
WHERE json_extract(pi.payload_json, '$.legacyCaseRef') = 'AS400-000000'
   OR json_extract(pi.payload_json, '$.legacyCaseRef') IN (
     SELECT legacy_case_ref FROM claims GROUP BY legacy_case_ref HAVING COUNT(*) > 1
   );
```

### C. Evidence notes without a fingerprint

**C1. Evidence notes without a fingerprint (checksum).** Sample copy: **2** of 6 notes.

```sql
SELECT COUNT(*) AS notes_without_fingerprint,
       (SELECT COUNT(*) FROM evidence) AS all_notes
FROM evidence e
WHERE e.sha256 = '';
```

**C2. Of those, notes already marked verified.** Sample copy: **2**. These were relied on without
the tamper check.

```sql
SELECT COUNT(*) AS verified_notes_without_fingerprint
FROM evidence e
WHERE e.sha256 = '' AND e.status = 'VERIFIED';
```

**C3. Where the fingerprint job stopped.** Sample copy: one row, `evidence-sha256-backfill`, 1
done, **2** remaining, not completed. If "remaining" here differs from C1, tell us: the job's
own count is out of step with the notes.

```sql
SELECT job_name, processed_count, remaining_count, completed_at
FROM backfill_jobs;
```

### D. History and audit gaps

**D1. Claims with no audit-log entry at all.** Sample copy: **5** (every claim).

```sql
SELECT COUNT(*) AS claims_without_audit
FROM claims c
WHERE NOT EXISTS (
  SELECT 1 FROM audit_log a
  WHERE a.entity_type = 'claim' AND a.entity_id = c.claim_number
);
```

**D2. Evidence notes with no audit-log entry.** Sample copy: **6** (every note).

```sql
SELECT COUNT(*) AS notes_without_audit
FROM evidence e
WHERE NOT EXISTS (
  SELECT 1 FROM audit_log a
  WHERE a.entity_type = 'evidence' AND a.entity_id = e.evidence_number
);
```

**D3. Reviewed notes whose review isn't in the claim's history.** Sample copy: **5** (every
reviewed note). The note names a reviewer, but nothing in the history backs it up.

```sql
SELECT COUNT(*) AS reviews_not_in_history
FROM evidence e
WHERE e.status IN ('VERIFIED', 'REJECTED')
  AND NOT EXISTS (
    SELECT 1 FROM claim_events ce
    WHERE ce.claim_id = e.claim_id
      AND ce.event_type = 'EVIDENCE_REVIEWED'
      AND ce.note LIKE e.evidence_number || ' %'
  );
```

**D4. Claims past first notice with no recorded status change.** Sample copy: **4** (250871,
250902, 260014, 260015). Their history jumps straight to where they are now.

```sql
SELECT COUNT(*) AS claims_with_missing_steps
FROM claims c
WHERE c.status <> 'SUBMITTED'
  AND NOT EXISTS (
    SELECT 1 FROM claim_events ce
    WHERE ce.claim_id = c.id AND ce.event_type = 'STATUS_CHANGED'
  );
```

### E. Which gaps sit on open claims

**E1. Open claims with any gap from A3, A4, B1 or C1.** Sample copy: **0**. In the sample every
gap sits on a decided claim, which can't be changed. On your live desk, any open claim counted
here is one an adjuster is still working on.

```sql
SELECT COUNT(*) AS open_claims_with_a_gap
FROM claims c
WHERE c.status NOT IN ('APPROVED', 'DENIED')
  AND (
    (json_extract(c.coverage_snapshot_json, '$.schemaVersion') = 1
     AND (EXISTS (SELECT 1 FROM json_each(c.coverage_snapshot_json, '$.covLines') line
                  WHERE json_extract(line.value, '$.lim') = 0)
          OR json_extract(c.coverage_snapshot_json, '$.dedAmt') = 0
          OR json_extract(c.coverage_snapshot_json, '$.cdedAmt') = 0))
    OR c.legacy_case_ref = 'AS400-000000'
    OR EXISTS (SELECT 1 FROM evidence e WHERE e.claim_id = c.id AND e.sha256 = '')
  );
```

### F. Is the live desk tied to the sample data?

**F1. The sample-data marker.** Sample copy: one row, `2026-10-31.1`. This one matters for the
most urgent start-up risk (risk 3 in the [fix proposal](risk-fix-proposal.md)). If your live
desk shows a value here, it was set up from the sample data, and a code update that changes the
sample would erase it at the next start. If it shows nothing, the desk erases everything the
first time it starts without the setting `LOSS_DESK_SEED=0`. Either way, please pass the answer
to whoever runs the live desk.

```sql
SELECT key, value FROM app_meta WHERE key = 'seed_version';
```

## To see which claims are behind a count

In any check that starts `SELECT COUNT(*) AS ... FROM claims c`, replace `COUNT(*) AS ...` with
`c.claim_number, c.status` to list the claims instead. For the evidence checks, use
`e.evidence_number, e.status`. That still prints only numbers and statuses.

## Your answers

| Check | What it counts | Sample copy | Your live desk |
| --- | --- | --- | --- |
| A1 | Claims in the old format | 2 | |
| A2 | Policies in the old format | 0 | |
| A3 | Claims missing a limit | 1 | |
| A4 | Claims missing a deductible | 1 | |
| A5 | Claims with no usable limit (open only) | 1 (0) | |
| A6 | Active policies with no limits | 0 | |
| A7 | Claims whose policy coverage has changed since | 2 | |
| B1 | Claims with the "unknown" reference | 1 | |
| B2 | Claims sharing a reference | 0 | |
| B3 | Payment instructions with an unmatchable reference | 0 | |
| C1 | Notes without a fingerprint | 2 of 6 | |
| C2 | Verified notes without a fingerprint | 2 | |
| C3 | Fingerprint job remaining | 2 | |
| D1 | Claims with no audit entry | 5 | |
| D2 | Notes with no audit entry | 6 | |
| D3 | Reviews not in the history | 5 | |
| D4 | Claims with missing steps | 4 | |
| E1 | Open claims with a gap | 0 | |
| F1 | Sample-data marker | 2026-10-31.1 | |

Send the filled table back to us. We'll turn it into the real-claims version of the
[data reality check](data-reality-check.md) and say which gaps need a work-around on open claims.
