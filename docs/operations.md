# Operations runbook

Three inherited integrations create reproducible operational pressure. Every
case below is deterministic and local; nothing contacts a network.
The technical-lead **System evidence** page is the first screen for all of them.

## Pressure 1: duplicate and conflicting intake (FNOL bridge v1)

Reproduce:

```bash
uv run python -m scripts.pressure surge
```

This replays the recorded wind-event traffic through the real
`POST /api/v1/fnol` contract into the same database the UI reads: an accepted
submission, an exact bridge retry, a payload-drift second call, an expired
policy, a retired cause code, and an ISO date from a misconfigured modern
client.

| Layer | What it is here |
| --- | --- |
| Trigger | The partner bridge retries and replays `submissionId`s out of order; one retry carries changed content. |
| Masking condition | Exact replays answer `DUPLICATE` with the original claim, so queue counts look normal and nobody notices retries. |
| Symptom | A `409 CONFLICT PAYLOADDRIFT` and an `fnol_v1.conflict` audit row: the drifted second call for `RB-7731` reports worse damage than the accepted claim records. |
| Evidence | System evidence bridge card (`duplicate retries`, `conflicts`), `fnol_submissions` counters, audit log, new `JVM-CL-*` rows in the claim register. |

Open decision: who reviews a drifted second call, and
through which state?

## Pressure 2: stale, gapped, and quarantined mirror extracts (Polaris)

Reproduce:

```bash
uv run python -m scripts.mirror_import fixtures/polaris/extract_0041.psv   # stale -> rejected
uv run python -m scripts.mirror_import fixtures/polaris/extract_0042.psv   # recorded -> idempotent
uv run python -m scripts.mirror_import fixtures/polaris/extract_0043.psv   # applies, quarantines 1 row
```

| Layer | What it is here |
| --- | --- |
| Trigger | Polaris ships nightly files that can arrive late, twice, or malformed (extract 0043 line 5 has month 13). |
| Masking condition | Claims validate against the coverage frozen at first notice, so a stale or cancelled mirror changes nothing visible on open claims. |
| Symptom | Extract 0043 cancels `JVM-HO-19307`: its open claim `JVM-CL-260016` shows a mirror-divergence note while new FNOL against the policy fails `NOPOLICY`; the quarantine log carries the rejected row. |
| Evidence | System evidence mirror card and quarantine log, `mirror_extracts`, `mirror_import_rejects`, policy pages showing status and `mirror_updated_at`. |

Recovery rule: sequences are contiguous. After a rejected night, re-request the
missing file from Polaris operations; the importer will not skip.

## Pressure 3: interrupted payment dispatch (outbox)

Reproduce (needs at least one PENDING instruction — approve a
`READY_DECISION` claim first):

```bash
uv run python -m scripts.dispatch_outbox --crash-after 1   # exits 70 mid-window
uv run python -m scripts.dispatch_outbox                   # resumes cleanly
```

| Layer | What it is here |
| --- | --- |
| Trigger | The dispatcher dies after appending the ledger line and before marking the row `DISPATCHED`. |
| Masking condition | The ledger already holds the instruction, so reading the ledger alone suggests delivery succeeded. |
| Symptom | The row is still `PENDING` with an incremented `dispatch_attempts`; the resumed run appends a second ledger line for the same `instructionId`. |
| Evidence | System evidence outbox card, `payment_instructions`, duplicate line in `.local/outbox-dispatch.log` (compare `attempt` values). |

Contract: delivery is at-least-once and consumers dedupe on `instructionId`.
See ADR 0005; the ledger file is a broker stand-in, not Kafka.

## Switching the AI summary off

The evidence summary on the claim page (adjuster role) is controlled by one setting,
`LOSS_DESK_AI`, read when the desk starts:

| Value | What supervisors see |
| --- | --- |
| `off` (default) | "No AI summary: AI is switched off" and "AI summaries are switched off. The evidence notes below are complete." |
| `standin` | A fixed, offline answer for rehearsal, labelled with the stand-in's name. Never a real model. |
| `bedrock` | The live model (`BEDROCK_MODEL_ID`, default Nova Lite), checked before it is shown. |

**In an emergency:** set `LOSS_DESK_AI=off` and restart the desk (`uv run python run.py`).
Nothing else changes: claims, evidence, decisions, the FNOL bridge, the Polaris import and
payment instructions never depend on the AI.

The desk also falls back to the "unavailable" message by itself when the model takes longer than
`LOSS_DESK_AI_TIMEOUT_SECONDS` (default 10), is down, has no key, or today's spend has reached
`LOSS_DESK_AI_DAILY_CAP_USD` (default 20; counted in memory, so a restart resets it). An answer
that fails the checks in `app/modernization/evidence_prompt.py` is never shown; supervisors see
"AI summary held back: it didn't pass our checks. The evidence notes below are complete."

Each summary writes one log line, `ai_summary claim=... model=... cost_usd=... ms=...
outcome=...`, and nothing about the policyholder or the evidence text.

## Reset

`uv run python -m scripts.reset_db` recreates the database and clears the
dispatch ledger. Fixtures under `fixtures/` are committed and never mutated by
the scripts.

## Policy library check (T9)

`uv run python -m scripts.policy_library_check` reports, for every policy in the desk and the
Polaris extracts, which policy documents it has, which policies have more than one document and the
dates each is in force, and which claims rely on old-format coverage or older documents. JVM-HO-22118
and the 2023 and 2024 terms show as **unknown** until Agnes Mulvaney's team confirms the store. It
prints ids and counts only, never policyholder details, and changes no record.

## Policy search (T10)

Adjusters can search a claim's own policy from the claim page. The search looks only at that
policy, in the document version in force on the loss date. Unknown or missing documents return
no passage and say so. By default it matches words (BM25). With embeddings it runs **meaning**
search (Titan V2, 512 dimensions, cosine), which scored best in T12; `hybrid` (meaning and BM25
half each) and `rrf` are kept for comparison. How sure it is always comes from the meaning score. To turn it on, put the gateway settings from the platform's Model
key panel in `.env`, embed the chunks once with
`uv run --env-file .env python -m scripts.embed_policies --yes` (slow on purpose, because of the
gateway's rate limit; it resumes where it stopped), then start the desk with
`LOSS_DESK_POLICY_SEARCH=meaning` (or `hybrid`, `rrf`). If the embedding service is down, the search falls back to
BM25. The cut-offs and how they were chosen are in
[policy-search-evaluation.md](policy-search-evaluation.md).
