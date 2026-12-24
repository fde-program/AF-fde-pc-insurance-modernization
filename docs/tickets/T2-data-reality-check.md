# T2: How complete is the migrated data?

## User story

As the Claims Operations Director, I want to know which kinds of gaps the January migration left, so that nobody is misled by a missing or old-format figure.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- Question 10 (read-only access to the live desk): until then, we assume the live desk looks like
  the seed counts in this ticket. The checks have only run on the seed copy.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 10 of 11 done; the open boxes say why. Update 23 Dec: the live-system steps are written and tested, so 11 of 11 are done. Running them on the live desk waits on Dana (question 10).

Status on 9 Dec: Not started

Pull requests:

- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)
- [PR #72](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/72): the live-desk checks (and the risk-fix proposal)

## Background

The January migration brought the older claims across, but in the sample copy of the desk we
were given, a few records arrived incomplete: some amounts are in the old format, one limit and
one deductible never came over, and some notes are missing their tamper-check fingerprint.

We only have five made-up claims, two of them from before the migration. So this report shows
which kinds of gaps the migration can leave and how the desk handles each one. To count how many
of your real claims are affected, someone on your side with read-only access would run the same
checks on the live system after Friday (question 10 in the README). We'll hand over the steps.

## Done when

- [x] For the sample claims, open and decided, we've listed every case of: ([docs/data-reality-check.md](../data-reality-check.md), table
      and sections 1-5, from a fresh seeded copy read through `coverage_view`)
  - [x] coverage still in the old format (amounts in cents, not dollars) (report section 1:
        claims 250871 and 250902)
  - [x] limits or deductibles that never came over (stored as zero) (report section 2: claim
        250902, dwelling limit and deductible)
  - [x] the "unknown" placeholder instead of a real legacy case reference (report section 3:
        claim 250902)
  - [x] evidence notes without a fingerprint (checksum), because the job adding them was paused
        (report section 4: JVM-EV-250119 and JVM-EV-250163)
- [x] For each kind of gap, we've written down what someone looking at the claim sees today and
      what they should see instead. (report, "Seen today" / "Should see" in each section)
- [x] The report says which of these sit on decided claims. Those records can't be changed, so we
      work around them for good rather than wait for a fix. (report, "What sits on decided
      claims": all of them, both decided claims, with the work-around for each)
- [x] T3's summaries and answers say a missing figure never came over from the old system and
      can't be shown, with no amount (never $0), and have their own test. This report uses the
      same wording. (tests/test_week3_claim_agent.py and tests/test_codex_p1_fixes.py check the
      wording; the report's section 2 quotes it)
- [x] The "unknown" placeholder is never matched up as if it were a real reference, and there's a
      test for that. (claim search never matches it, the claim page shows "Unknown
      (pre-migration)"; tests/test_carry_forward_week1.py)
- [x] Old records keep their original values. We flag problems; we don't quietly change them.
      (nothing in app/ rewrites them; tests/test_legacy_data.py shows the old-format coverage and
      "Awaiting backfill" as stored)
- [x] Dana gets step-by-step checks her team can run on the live system to get real counts.
      ([docs/live-data-checks.md](../live-data-checks.md): read-only steps and 19 checks, each
      with the count the sample copy gives; every check run against a freshly seeded copy on 23
      Dec and gave those counts. Running them on the live desk waits on Dana: question 10)

## Not in this ticket

Running the checks on the live system, restarting the fingerprint job, or re-migrating
anything.

## Pointers

Read coverage through `coverage_view` in `app/legacy/coverage.py`, never by parsing the JSON
yourself; a line with `amount_usd is None` is a figure that never came over. The placeholder
reference is `AS400-000000`. The claim page already shows "Not migrated" for claim 250902
(`tests/test_legacy_data.py`), and labels notes without a fingerprint "Awaiting backfill". Claim
numbers are fine in the report, but leave out policyholder details and AS400 references. The
live-system checks must be read-only.
