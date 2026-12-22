# T2: How complete is the migrated data?

## User story

As the Claims Operations Director, I want to know which kinds of gaps the January migration left, so that nobody is misled by a missing or old-format figure.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 1 of 11 done; the open boxes say why.

Status on 9 Dec: Not started

Pull requests:

- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

The January migration brought the older claims across, but in the sample copy of the desk we
were given, a few records arrived incomplete: some amounts are in the old format, one limit and
one deductible never came over, and some notes are missing their tamper-check fingerprint.

We only have five made-up claims, two of them from before the migration. So this report shows
which kinds of gaps the migration can leave and how the desk handles each one. To count how many
of your real claims are affected, someone on your side with read-only access would run the same
checks on the live system after Friday (question 10 in the README). We'll hand over the steps.

## Done when

- [ ] For the sample claims, open and decided, we've listed every case of: (Not done: no T2
      report; docs/system-read.md only sums up the gaps, it doesn't list each case; carried forward)
  - [ ] coverage still in the old format (amounts in cents, not dollars) (Not done: not listed
        per claim; carried forward)
  - [ ] limits or deductibles that never came over (stored as zero) (Not done: only claim
        250902 is named, in docs/system-read.md; no report; carried forward)
  - [ ] the "unknown" placeholder instead of a real legacy case reference (Not done: no
        report; carried forward)
  - [ ] evidence notes without a fingerprint (checksum), because the job adding them was paused
        (Not done: not listed per note; carried forward)
- [ ] For each kind of gap, we've written down what someone looking at the claim sees today and
      what they should see instead. (Not done: no report; carried forward)
- [ ] The report says which of these sit on decided claims. Those records can't be changed, so we
      work around them for good rather than wait for a fix. (Not done: docs/system-read.md says
      the two older claims are decided, but there's no report; carried forward)
- [ ] T3's summaries and answers say a missing figure never came over from the old system and
      can't be shown, with no amount (never $0), and have their own test. This report uses the
      same wording. (Not done: the summary half is done and tested in
      tests/test_claim_summary.py, but there's no report to use the wording; carried forward)
- [ ] The "unknown" placeholder is never matched up as if it were a real reference, and there's a
      test for that. (Not done: the claim page shows it as "Unknown (pre-migration)", but no
      test proves it is never matched; carried forward)
- [x] Old records keep their original values. We flag problems; we don't quietly change them.
      (nothing in app/ rewrites them; tests/test_legacy_data.py shows the old-format coverage and
      "Awaiting backfill" as stored)
- [ ] Dana gets step-by-step checks her team can run on the live system to get real counts.
      (Not done: no steps written yet; waiting on Dana: question 10; carried forward)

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
