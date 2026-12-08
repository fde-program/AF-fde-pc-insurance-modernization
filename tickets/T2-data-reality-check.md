# T2: How complete is the migrated data?

The January migration brought the older claims across, but a few records arrived incomplete:
some amounts are in the old format, one limit never came over, and some notes are missing their
tamper-check fingerprint. Before supervisors or an AI tool rely on these records, we'll count
exactly how many are affected and what each looks like on screen.

## Done when

- [ ] We have counts of claims, open and decided, with:
  - [ ] coverage still in the old format (amounts in cents, not dollars)
  - [ ] limits or deductibles that never came over (stored as zero)
  - [ ] the "unknown" placeholder instead of a real legacy case reference
  - [ ] evidence notes without a fingerprint (checksum), because the job adding them was paused
- [ ] For each of those, we've written down what someone looking at the claim sees today and what
      they should see instead.
- [ ] The report says which of these sit on decided claims. Those records can't be changed, so we
      work around them for good rather than wait for a fix.
- [ ] Anything new we add (this report, T3's summaries and answers) shows a missing limit as "not
      found" or "not migrated", never as $0, and has its own test.
- [ ] The "unknown" placeholder is never matched up as if it were a real reference, and there's a
      test for that.
- [ ] Old records keep their original values. We flag problems; we don't quietly change them.
- [ ] Dana gets a plain answer to "how complete is the data?" with the numbers behind it.

## Not in this ticket

Restarting the fingerprint job or re-migrating anything.

## Pointers

Read coverage through `coverage_view` in `app/legacy/coverage.py`, never by parsing the JSON
yourself; a line with `amount_usd is None` is a limit that never came over. The placeholder
reference is `AS400-000000`. The claim and policy pages already show "Not migrated"
(`tests/test_legacy_data.py`). Counts and claim numbers are fine in the report, but leave out
policyholder details and AS400 references.
