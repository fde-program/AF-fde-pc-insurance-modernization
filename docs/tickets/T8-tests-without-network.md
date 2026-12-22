# T8: Tests run without a network

## User story

As the Claims Operations Director, I want our tests never to depend on the AI service, so that they are fast, repeatable, free and never send claim data out just to check our own work.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 6 of 6 done; the open boxes say why.

Status on 9 Dec: In progress. All current tests run without the network or the key; the AI is only called on demand. The guard that fails any test reaching the network is not built yet.

Pull requests:

- [PR #7](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/7): offline tests for the summary prompt (open, into dev)
- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

Dana asked that our tests never depend on the AI service being reachable. Tests that call the
real model are slow, cost money, give different answers each run, and would send claim data out
of the building just to check our own work.

## Done when

- [x] The whole set of automated tests passes with the network switched off. (tests/conftest.py blocks the network for every test; full suite passes)
- [x] Every test that involves the AI uses a stand-in that gives fixed answers. No test calls the
      real AI service. (StandInModel; tests/test_claim_summary.py)
- [x] If any test tries to reach the network, it fails straight away with a clear message, so a
      real call can't slip in by accident. (tests/conftest.py; test tests/test_claim_summary.py, network-guard test)
- [x] Tests don't need the AI service key, and pass on a machine that doesn't have one. (tests/conftest.py removes the key for every test)
- [x] The stand-in can also act slow, down or over budget, so T5's "AI summary unavailable"
      message is tested. (tests/test_claim_summary.py, slow/down/over-budget test)
- [x] Running the tests still takes one command. (uv run pytest)

## Not in this ticket

A separate, manual check against the real model before a demo. That's worth having, but it isn't
part of the normal test run.

## Pointers

The command is `uv run pytest`. The desk makes no outgoing network calls today
(`docs/roles-and-security.md`), so the guard only has to catch new ones. Put the fake model and
the network guard in new files under `tests/`. `tests/test_handoff.py` checks fixed hashes of
several existing test files, so editing those breaks it.
