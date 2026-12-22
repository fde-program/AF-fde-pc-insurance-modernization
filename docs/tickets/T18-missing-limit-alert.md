# T18: A missing limit tells the adjuster what to do next

## User story

As an adjuster, when a coverage limit never came over from the old system, I want to be told
plainly and given a way to get the real number, so that I'm not stuck when I evaluate the claim.

## Status

Done (21 Dec): alert (with the client's exact sentences) and underwriting draft on the claim page, tests in
`tests/test_t18_t20_claim_page.py`, screenshot `docs/images/missing-limit-250902.png`. From the client feedback at the 21 Dec demo.

## Background

A gen-1 limit of 0 means "not migrated". It must never show as $0 or be used as a limit. The
existing platform already holds the old communications; we only need to point the adjuster to
them.

## Done when

- [x] Claims with a not-migrated limit show an alert next to the coverage, using the client's
      exact wording for claim 250902.
- [x] The alert gives two next steps: look up the original limit in the existing records, or
      send a request to the underwriting team.
- [x] The underwriting request is a draft the adjuster sends; the assistant never sends it.
- [x] The request names the policy and the missing item only, with no policyholder details.
