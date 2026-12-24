# Data reality check: what the January migration left behind (T2)

Checked on 22 Dec 2026 against a fresh copy of the sample desk (`uv run python -m scripts.reset_db`),
reading every coverage figure through `coverage_view` in `app/legacy/coverage.py`. Claim and policy
numbers only; no policyholder details and no real legacy case references.

The sample has five claims: two from before the migration, both decided, and three open.

| Claim | Status | Coverage format | Figures that never came over | Legacy case reference | Notes without a fingerprint |
| --- | --- | --- | --- | --- | --- |
| JVM-CL-250871 | Decided (approved) | Old format (cents, `schemaVersion: 1`) | None | A real reference | JVM-EV-250119 |
| JVM-CL-250902 | Decided (denied) | Old format (cents, `schemaVersion: 1`) | Dwelling limit and all perils deductible (stored as 0) | The "unknown" placeholder `AS400-000000` | JVM-EV-250163 |
| JVM-CL-260014 | Open (under review) | Current format (dollars) | None | A real reference | None |
| JVM-CL-260015 | Open (evidence required) | Current format (dollars) | None | A real reference | None |
| JVM-CL-260016 | Open (submitted) | Current format (dollars) | None | A real reference | None |

All four policies now hold current-format coverage. Every gap sits in the coverage frozen onto the
two older claims, and in their notes. Policy JVM-HO-19307 is shared by claim 250902 (old snapshot,
figures missing) and claim 260016 (new snapshot, all figures present): a later fix to a policy
reaches only claims opened after it.

## Each kind of gap

### 1. Coverage still in the old format (cents)

- Cases: JVM-CL-250871 and JVM-CL-250902 (both decided).
- Seen today: the claim page shows dollars (for 250871: dwelling $338,000, other structures
  $33,800, deductible $1,500), because `coverage_view` divides the cents by 100. The stored value
  is unchanged.
- Should see: the same. Risk is only for code that reads the JSON by hand and shows cents as
  dollars (100 times too high); the project rule is to read coverage only through `coverage_view`.

### 2. Limits or deductibles that never came over (stored as zero)

- Cases: JVM-CL-250902, dwelling limit and all perils deductible (decided).
- Seen today: "Not migrated" on the claim page with a short explanation; the summary says "The
  dwelling limit never came over from the old system, so it can't be shown." (tested in
  `tests/test_week3_claim_agent.py` and `tests/test_codex_p1_fixes.py`).
- Should see: exactly that. Never "$0", never a guessed amount, and the figure is never used as a
  limit (`max_limit_usd` returns nothing when any limit is missing).

### 3. The "unknown" placeholder instead of a real legacy case reference

- Cases: JVM-CL-250902 (decided).
- Seen today: "Unknown (pre-migration)" on the claim page, with the placeholder in small grey text
  marked as not a real reference.
- Should see: "Unknown (pre-migration)". It must never be matched or reconciled as if it were a
  real reference (test tracked separately in this ticket).

### 4. Evidence notes without a fingerprint (checksum)

- Cases: 2 of 6 notes: JVM-EV-250119 (claim 250871) and JVM-EV-250163 (claim 250902). Both are
  marked reviewed. The fingerprint job (`evidence-sha256-backfill`) is paused since the document
  store export licence lapsed; the empty value stays until it resumes.
- Seen today: "Awaiting backfill" in the Checksum field.
- Should see: the same. The note must not be shown as tamper-checked, and its text is never edited
  to make a fingerprint fit.

### 5. Old coverage frozen on the claim (other oddity)

- Cases: JVM-CL-250871 and JVM-CL-250902. Their policies now hold current-format coverage, but
  each claim keeps the coverage it was opened with.
- Seen today: the claim page shows the claim's frozen coverage, not the policy's current one.
- Should see: the same. Claims are judged on the coverage at the time.

## What sits on decided claims, and what we work around for good

Every case above sits on the two decided claims, JVM-CL-250871 and JVM-CL-250902. Decided claims
can't be changed and old records keep their original values, so all five kinds are worked around
for good, in how the desk shows them, not by fixing the data:

| Gap | Work-around kept for good |
| --- | --- |
| Old-format cents | Always read through `coverage_view` |
| Figures that never came over | "Not migrated" and the fixed sentence above; never $0, never a limit |
| `AS400-000000` placeholder | Shown as "Unknown (pre-migration)"; never matched |
| Missing fingerprints | "Awaiting backfill"; may fill in if the job resumes, nothing else changes |
| Frozen old coverage | Claim keeps its snapshot; policy fixes reach new claims only |

None of the open claims has any of these gaps in the sample. Real counts on the live system wait
on Dana (question 10); the read-only steps to get them are in
[live-data-checks.md](live-data-checks.md).
