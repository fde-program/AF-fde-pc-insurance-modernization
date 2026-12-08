# T8: Tests run without a network

Dana asked that our tests never depend on the AI service being reachable. Tests that call the
real model are slow, cost money, give different answers each run, and would send claim data out
of the building just to check our own code.

## Done when

- [ ] The whole test suite passes with the network switched off.
- [ ] Every test that involves the model uses a fake model that gives fixed answers. No test
      calls the real AI service.
- [ ] If any test tries to reach the network, it fails straight away with a clear message, so a
      real call can't slip in by accident.
- [ ] Tests don't need the model key, and pass on a machine with no `.env` file.
- [ ] The fake model can also act slow, down or over budget, so T5's "AI summary unavailable"
      message is tested.
- [ ] `uv run pytest` is still the only command needed.

## Not in this ticket

A separate, manual check against the real model before a demo. That's worth having, but it
isn't part of the normal test run.

## Pointers

The desk has no outgoing network calls today (`docs/roles-and-security.md`), so the guard only
has to catch new ones. Put the fake model and the network guard in new files under `tests/`.
`tests/test_handoff.py` checks fixed hashes of several existing test files, so editing those
breaks it.
