# T2: How complete is the migrated data?

## User story

As the Claims Operations Director, I want to know which kinds of gaps the January migration left, so that nobody is misled by a missing or old-format figure.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). The checklist below has not been re-checked box by box, so the ticket stays open; anything not built is carried forward.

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

- [ ] For the sample claims, open and decided, we've listed every case of:
  - [ ] coverage still in the old format (amounts in cents, not dollars)
  - [ ] limits or deductibles that never came over (stored as zero)
  - [ ] the "unknown" placeholder instead of a real legacy case reference
  - [ ] evidence notes without a fingerprint (checksum), because the job adding them was paused
- [ ] For each kind of gap, we've written down what someone looking at the claim sees today and
      what they should see instead.
- [ ] The report says which of these sit on decided claims. Those records can't be changed, so we
      work around them for good rather than wait for a fix.
- [ ] T3's summaries and answers say a missing figure never came over from the old system and
      can't be shown, with no amount (never $0), and have their own test. This report uses the
      same wording.
- [ ] The "unknown" placeholder is never matched up as if it were a real reference, and there's a
      test for that.
- [ ] Old records keep their original values. We flag problems; we don't quietly change them.
- [ ] Dana gets step-by-step checks her team can run on the live system to get real counts.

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
