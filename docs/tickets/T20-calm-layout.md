# T20: A calm layout for adjusters

## User story

As an adjuster, I want the claim page and the assistant panel to stay still while they load, so
that the page is easy to use and nothing jumps.

## Status

Done (21 Dec): fixed two-column Next step panel, readable dates (no raw ISO
times), tests in `tests/test_t18_t20_claim_page.py`, screenshots in `docs/images/`. From the client feedback at the 21 Dec demo.

## Done when

- [x] The assistant panel keeps its place and size while it loads, so content below doesn't move.
- [x] The missing item, the draft note and "what it looked at" are always in the same order.
- [x] Checked on the three demo claims at a normal laptop size, with screenshots in the pull
      request.
