# T2: Is the migrated data actually clean?

Dana said the older claims all came over to Polaris in January, "so the data's clean." From a
first look at the seed data, it isn't quite. Before supervisors or an AI tool lean on these
numbers, we should find out how much is missing and tell her straight.

## Done when

- [ ] We have counts of claims (open and decided) with:
  - [ ] coverage still in the old format (amounts in cents, not dollars)
  - [ ] coverage limits that never got migrated (stored as `0`)
  - [ ] `AS400-000000` as the old case reference, which means "unknown", not a real case
  - [ ] evidence notes with no checksum, because the backfill job was paused
- [ ] For each of those, we've written down what someone looking at the claim sees today and what
      they should see instead.
- [ ] The report says which of these sit on decided claims. Those records are locked, so we have
      to work around them for good, not wait for a fix.
- [ ] An unmigrated limit shows as "not migrated", never `$0`. The claim and policy pages already
      do this (see `tests/test_legacy_data.py`); anything new we add, like this report or T3's
      answers, does too, with its own test.
- [ ] `AS400-000000` never gets matched up as if it were a real reference, and there's a test for
      that too.
- [ ] Old records keep their original values. We flag problems; we don't quietly clean them up.
- [ ] Dana gets a plain answer to "is the data clean?" with the numbers behind it.

## Not in this ticket

Restarting the checksum backfill or re-migrating anything.

## Pointers

Read coverage through `coverage_view` in `app/legacy/coverage.py`, never by parsing the JSON
yourself. Counts and claim numbers are fine in the report, but leave out policyholder details and
AS400 references.
