# Repository map

```text
.
├── app/
│   ├── legacy/          # Inherited surfaces: snapshot generations, Polaris import, FNOL v1
│   ├── modernization/   # Weeks 1–5 extension contracts and local baselines
│   ├── routes/          # HTML, read-only JSON, and the pinned /api/v1 bridge adapter
│   ├── services/        # Transactional claim/evidence workflows and the payment outbox
│   ├── static/          # Local design tokens, application CSS, progressive JS
│   ├── templates/       # Role-aware Jinja workbench
│   ├── auth.py          # Actor, CSRF, and permission enforcement
│   ├── db.py            # SQLite schema and transaction helper
│   ├── domain.py        # Roles, permissions, statuses, transition rules
│   ├── main.py          # FastAPI application factory
│   ├── repositories.py  # Joined reads, operations posture, transactional write facade
│   └── seed.py          # Deterministic mixed-generation synthetic state
├── docs/                # Architecture, security, curriculum, operations, ADRs, validation
├── fixtures/            # Recorded Polaris extracts and FNOL v1 surge traffic
├── handoff/             # Producer evidence contract plus payments-compatible projection
├── scripts/             # Reset, scenario, pressure, mirror import, outbox dispatch, docs checks
├── tests/               # Journey, security, fixture, page, seam, legacy-contract, handoff tests
├── training/            # Change requests, delayed threads, retrieval cases
├── .ua/                 # Understand Anything graph, metadata, fingerprints
├── .archify/            # Archify candidates and receipts
├── PRODUCT.md           # Durable product and design contract
├── AGENTS.md            # Project-intrinsic agent memory
├── pyproject.toml       # Runtime and validation dependencies
└── run.py               # Loopback development entry point
```

## Dependency direction

```text
run.py
  -> app.main
     -> routes
        -> auth + domain
        -> claim/evidence services
           -> repositories
              -> SQLite transaction helper
```

Templates and static assets depend on route-provided view models. They do not call the database or own authorization. Modernization adapters depend on contracts and read repositories but cannot record claim decisions.

## Start points by task

| Task | Start here | Follow next |
|---|---|---|
| Run the product | `README.md` | `run.py`, `app/main.py` |
| Change a workflow rule | `app/domain.py` | relevant service and journey test |
| Change a page | relevant route | template, CSS, page/security tests |
| Work a learner request | `training/change_requests.json` | `app/modernization/`, `app/legacy/`, `docs/architecture.md` limits |
| Reproduce an operational pressure | `docs/operations.md` | `scripts/pressure.py`, `scripts/mirror_import.py`, `scripts/dispatch_outbox.py` |
| Touch a legacy contract | `docs/adr/0004-fnol-v1-compatibility.md` | `app/legacy/`, `tests/test_fnol_v1.py`, `tests/test_mirror_import.py` |
| Inspect security | `docs/roles-and-security.md` | `app/auth.py`, route mutation, security tests |
| Validate the team handoff | `docs/handoff.md` | producer manifest, payments projection, handoff tests |
| Reset a scenario | `scripts/reset_db.py` | `app/seed.py` |
| Refresh architecture evidence | `AGENTS.md` | `.ua/`, `.archify/`, onboarding guide |
