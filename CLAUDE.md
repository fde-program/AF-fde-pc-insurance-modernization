# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Juniper Vale Mutual Loss Desk: a synthetic P&C policy, claim and evidence app. It is a FastAPI
modular monolith with server-rendered Jinja templates and SQLite. All data is fictional, but treat
it as if it were real customer data (see Project rules).

## Commands

```bash
uv sync --locked --group dev          # install (Python 3.12+)
uv run python run.py                  # serve on http://127.0.0.1:8765 (/welcome, /api/health)
uv run python -m scripts.reset_db     # rebuild .local/loss-desk.db from the deterministic seed
uv run ruff check .
uv run ruff format --check .
uv run pytest                         # single test: uv run pytest tests/test_outbox.py::test_name
uv run python -m scripts.check_docs
```

Operational pressure scripts (documented in `docs/operations.md`): `scripts.pressure surge`,
`scripts.mirror_import <extract.psv>`, `scripts.dispatch_outbox [--crash-after N]`.

## Done means

- All five checks pass: `ruff check`, `ruff format --check`, `pytest`, `scripts.check_docs` and
  gitleaks (pre-commit hook, or run it by hand where the hook isn't installed).
- `check_docs` checks that the required docs exist and that local links in `README.md` and
  `docs/**/*.md` resolve.
- `tests/test_handoff.py` pins SHA-256 hashes of the ADRs, `handoff/example-engineering-evidence.json`
  and `tests/test_{modernization_baseline,security,fnol_v1,outbox}.py`. Editing any of them fails
  the suite, so put new tests in new files.
- Always work on a branch, never on `main`.

## Architecture

Request path: `app/routes/` (web forms, JSON API, `api_v1` partner bridge) → `app/auth.py` (role
and CSRF checks) → `app/services/` (business rules) → `app/repositories.py` → SQLite (`app/db.py`
schema, `app/seed.py` deterministic fixtures). `app/main.py:create_app` wires everything and sets
the CSP and security headers. Tests build a fresh app per test against a temporary DB
(`tests/conftest.py`).

- Every mutation goes through a service that checks authorization on the server, appends to
  `claim_events` and `audit_log` in the same transaction. The JSON API never bypasses this.
- `app/domain.py` holds roles, permissions and `ALLOWED_TRANSITIONS`. Only adjusters change claim
  state or decide, and decision review needs two verified evidence records.
- Claim creation freezes the policy's `coverage_json` into `claims.coverage_snapshot_json`. Later
  Polaris mirror changes affect only new claims.
- Approval requires a settlement amount checked against the frozen snapshot and enqueues a
  `payment-instruction/v1` outbox row in the same transaction. Dispatch is at-least-once
  (`scripts/dispatch_outbox.py`); consumers dedupe on `instructionId`.
- `app/legacy/`: coverage snapshot generations, the Polaris extract import (sequenced files,
  rejected whole if stale or gapped, bad rows quarantined, re-import is a no-op) and the frozen
  2019 FNOL v1 wire contract (`X-Bridge-Key`, MMDDYYYY dates, `submissionId` dedupe, audited
  drift conflicts). Do not change the v1 wire format.
- `app/modernization/`: interfaces in `contracts.py` (model gateway, evidence retriever, workflow
  checkpoint store) and deterministic stand-ins in `local_baseline.py` (summary gateway, keyword
  retriever, tool specs) that learner work replaces. They are seams, not finished features.
- Append-only history: evidence text and checksums are never edited; decided claims are
  immutable; the audit log is never rewritten. Legacy oddities (empty backfill checksums, gen-1
  snapshots) must be handled, not cleaned up.
- ADRs live in `docs/adr/`; `docs/architecture.md` lists the inherited constraints in full.
- `docs/visualizations/` holds generated diagram snapshots with no generator in the repo; do not
  hand-edit them.

## Project rules

- Read coverage only through `app/legacy/coverage.py` (`coverage_view`). Never parse
  `coverage_json` or `coverage_snapshot_json` directly.
  - Generation 1 (`schemaVersion: 1`) stores integer **cents**; generation 2 stores dollars.
  - A gen-1 limit of `0` means "not migrated" (`amount_usd is None`). Never display it as `$0`
    or use it as a limit; show it as not migrated.
  - Claim 250902: summaries say exactly "The dwelling limit never came over from the old system,
    so it can't be shown." No amount, no guess (the client's wording; same for its deductible).
- `AS400-000000` as a legacy case reference means "unknown, pre-migration". It is not a real
  reference and must not be matched or reconciled as one.
- Never send policyholder details (names, addresses, contact info) or AS400 case references to any
  model, prompt, or log line.
  - Since 29 Dec 2026 (Dana Whitfield, "Rule update: what the AI may read"), the AI may read the
    made-up claims, including their notes, messages, narratives and papers, **once those personal
    details are taken out in code first**. Photos still go only as masked copies checked by a person
    (T28). Raw model replies never go to logs.
- Generated summaries state facts only. Never use approve, deny, pay or similar decision wording;
  decisions are recorded by a human adjuster.
- Secrets: the Bedrock key lives only in `.env` (git-ignored). Never read or print `.env`; use
  `.env.example` for variable names.

## Compact instructions

When compacting, keep: the current task, the files changed so far, and failing tests with their
error output. Drop dead ends and abandoned approaches.
