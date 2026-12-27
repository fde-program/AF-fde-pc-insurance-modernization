# Week 4 build plan (for the developer)

Status: draft, 27 Dec 2026, waiting on Bea's sign-off of the tickets (Mon 28 Dec). Build in this
order, Mon 28 to Thu 31 Dec; the pull request to main is due Thu 31 Dec at noon. Steps and
marks: [step list](step-list.md). Tickets: [T26 to T35](../tickets/README.md).

## Before anything else

1. **The suite is red after the Week 4 pack.** Nine tests in `tests/test_claims_set.py` error with
   `sqlite3.OperationalError: table agent_drafts already exists`. The pack's fixture (line 45)
   creates `agent_drafts` to stand for "a learner's own table", and Week 3 added that table to
   `app/db.py`. Change the fixture's table name (for example `my_week3_notes`) and its check at
   line 187. That file isn't pinned by `tests/test_handoff.py`; the pinned files are the ADRs,
   `handoff/example-engineering-evidence.json` and
   `tests/test_{modernization_baseline,security,fnol_v1,outbox}.py`. Don't touch those.
2. **Run the masking tool once** so `.local/storm/masked/` and `.local/storm/photo_facts.json`
   exist: `uv run --script tools/storm/mask_photos.py`. On 27 Dec it masked all 83 photos and
   refused none. Tests must build their own temporary folders, never rely on `.local/`.
3. **Run the runner in the project's environment, not as a `uv run --script`.** The script's own
   environment has LangGraph but not the app's packages, so it can't import
   `app.storm_pipeline`. Add `scripts/storm_run.py`, which puts `tools/storm` on `sys.path`, imports
   `JobRunner`, `Caps` and `send_once`, and runs `JobRunner(build, caps=Caps(...))`. The app
   already pins `langgraph` and `langgraph-checkpoint-sqlite`; check they agree with the tools'
   pins (1.3.5 and 3.2.0).
4. Don't rewrite the client's tools. Import them. Don't change the v1 wire format.

## Order of work

| Order | Ticket | Hours | Lands in |
| --- | --- | --- | --- |
| 1 | T26 Start from what works | 1 | `tests/test_claims_set.py` (fixture only), `app/modernization/policy_search.py` (`DOCUMENT_FOLDERS` adds `fixtures/claims_set/policy_documents`), `app/storm_pipeline/lookup.py` |
| 2 | T27 Storm review graph | 2.5 | `app/storm_pipeline/state.py`, `graph.py`, `store.py`, `write.py`, `scripts/storm_run.py`, `docs/week4/storm-graph.md` (printed diagram) |
| 3 | T28 Only masked photos | 1 | `app/storm_pipeline/photos.py` (wraps `storage.agent_photo`) |
| 4 | T29 Complete file | 1.5 | `app/storm_pipeline/parts.py` (location to part), `complete.py`, `request_draft.py` |
| 5 | T31 Flags | 2.5 | `app/storm_pipeline/checks/` (`photo_facts.py`, `papers.py`, `history.py`, `instructions.py`, `report_match.py`) |
| 6 | T30 Photo look | 2.5 | `app/storm_pipeline/photo_look.py`, `known_answers.json` under `tests/fixtures/storm/`, `scripts/storm_photo_eval.py` |
| 7 | T32 Reply mid-check, restart | 1.5 | `graph.py` (evidence version), `store.py` (photo cache), tests |
| 8 | T33 Holds and limits | 1.5 | `app/storm_pipeline/holds.py`, `limits.py` |
| 9 | T34 Cost per claim | 1 | `scripts/storm_cost.py`, `docs/week4/storm-cost.md` |
| after 31 Dec | T35 Question a flagged claim (5 Jan) | 4 | `app/storm_pipeline/question_agent.py`, reusing `app/modernization/claim_agent.py` patterns |

T31 comes before T30 on purpose: it needs no model, so the whole graph works with the model off
before any call is added.

## Package layout

```text
app/storm_pipeline/
  __init__.py
  state.py          StormReview TypedDict, reducers, envelopes
  graph.py          build(checkpointer) -> compiled graph, with recursion_limit 25
  lookup.py         submission id -> claim number, read-only (fnol_submissions)
  facts.py          load step: claim, coverage_view, paper fields, photo ids, history
  store.py          .local/storm/pipeline.sqlite: photo looks, holds, hold log, evidence version
  photos.py         photo gate; the only place that calls storage.agent_photo
  parts.py          loss location -> fixed part label
  photo_look.py     cheap call, second look, no-model path
  complete.py       what's missing, most important first
  checks/           plain-code flags (T31)
  request_draft.py  template draft; sees RequestView only
  holds.py, limits.py
  write.py          report.save_findings / add_timeline / add_photos
```

Reuse: `coverage_view` for coverage, `find_missing`'s style for rules, the decision-word check
(`DECISION_WORDS` in `app/modernization/evidence_prompt.py`) for the "no decision words" check, `llm_client` for the
Bedrock call and its budget, `record_usage` for any call not made through LangChain.

## Graph state

```python
import operator
from typing import Annotated, Literal, TypedDict

from job_runner import JobInput  # job_id, claim, event_kind, event_key, payload


def by_id(old: list[dict], new: list[dict]) -> list[dict]:
    """Merge by "id": a rerun of a step replaces its own items instead of adding copies."""
    merged = {item["id"]: item for item in old}
    merged.update({item["id"]: item for item in new})
    return list(merged.values())


class PaperFacts(TypedDict):
    document_id: str
    kind: str  # estimate, invoice, receipt, contractor_report, customer_message, adjuster_note
    dated: str
    arrives_on: str
    number: str | None
    issued_by: str | None
    total_cents: int | None
    lines_cents: list[int]
    instruction_like: bool  # set by our code at load; the body itself is never in the state


class PhotoRef(TypedDict):
    photo_id: str
    masked_sha256: str
    taken_iso: str | None
    original_sha256: str  # for the same-file check only; never sent anywhere


class StormReview(JobInput, total=False):
    steps_ran: Annotated[list[str], operator.add]  # every node appends its name
    submission_id: str
    claim_number: str | None
    decided: bool
    storm_date: str  # "2026-10-29"
    reported_part: str  # fixed label from parts.py
    report_words: list[str]  # matched words only: "two-story", "brick"
    policy_started: str
    papers: list[PaperFacts]  # written by load only
    photos: list[PhotoRef]  # written by load only
    unmasked: Annotated[list[str], operator.add]  # photo ids held back by the gate
    held: bool
    evidence_version: str  # hash of paper ids + photo hashes at load
    photo_looks: Annotated[list[dict], by_id]  # PhotoLookResult, id = masked_sha256
    findings: Annotated[list[dict], by_id]  # report.py findings, stable ids
    missing: list[str]  # written by complete only
    tokens_used: Annotated[int, operator.add]
    model_calls: Annotated[int, operator.add]
    needs_person: Annotated[list[str], operator.add]
```

Rules for the state:

- No name, address, contact detail, narrative, paper body, reply text, original path or photo
  bytes. Photo bytes are fetched inside `photo_look` with `agent_photo` and never returned.
- Every key two nodes write has a reducer. Keys written by one node only (`papers`, `photos`,
  `missing`) say so in a comment, and a test checks that only that node writes them.
- `request_draft` is given a `RequestView` (`submission_id`, `missing`) through its own input
  schema, so it can't read findings, history or holds. A test proves it.

## Envelopes

There is no agent-to-agent handoff in the overnight run. The handoffs are to the model and to the
report, and each has a request and a result:

```python
class PhotoLookRequest(TypedDict):  # what crosses to the model
    photo_id: str  # for our bookkeeping; not put in the prompt text
    masked_sha256: str  # must match agent_inputs.json
    reported_part: str  # fixed label
    tier: Literal["cheap", "second"]
    tokens_left: int  # checked before the call


class PhotoLookResult(TypedDict):  # what comes back, validated against fixed labels
    id: str  # masked_sha256
    photo_id: str
    view: Literal[
        "shows_reported_damage",
        "shows_part_no_damage",
        "shows_other_damage",
        "nothing_useful",
        "too_dark_or_blurred",
        "unclear",
        "not_looked_at",
    ]
    long_standing_signs: Literal["yes", "no", "unclear"]
    stories: Literal["one", "two_or_more", "unclear"]
    wall: Literal["siding", "brick", "other", "unclear"]
    tier: Literal["cheap", "second", "none"]
    tokens_in: int
    tokens_out: int


class Finding(TypedDict):  # what crosses to report.py
    id: str  # check name + source id, same on every run
    kind: Literal["evidence", "fraud_flag", "policy_note"]
    step: str  # node name, used to route a "return" job
    text: str  # facts only
    source: str  # photo id, document id, work id or notice id
    evidence_version: str
```

T35 (5 Jan) adds `QuestionRequest` (claim, finding id, question text, asker from the sign-in) and
`QuestionAnswer` (text, sources, tools called). Tool results carry ids and fixed facts only.

## Routes (each is an edge or a `Command`, printed in the diagram)

`load` -> `decided?` (yes: `end_decided`) -> `hold_check` (held: `end_held`) -> `photo_gate` ->
`reported_part` -> `photo_facts` -> fan-out `photo_look` per photo with `Send`, `max_concurrency`
4 -> `second_look` only for `unclear` -> `complete` -> `paper_checks` -> `history_checks` ->
`instruction_check` -> `report_match` -> `limits` (over: `needs_person`) -> `request_draft` ->
`write_findings` -> end. A `return` job goes from `load` straight to the step in
`payload["step"]`, then to `write_findings`.

Retry policy only on `load`, `photo_look` and `second_look` (transient errors, 2 tries). None on
`write_findings` or `request_draft`; they are safe to repeat because the runner re-runs a step that
crashed partway.

## Acceptance tests the tester will check

Each test reads `steps_ran` from the final checkpoint, not only the answer. New tests go in new
files (`tests/test_storm_*.py`). All of them run with the model off or a fake model; no network.

| Ticket | Test file | Tests |
| --- | --- | --- |
| T26 | `tests/test_claims_set.py`, `tests/test_storm_lookup.py`, `tests/test_policy_search_new_folder.py` | all 9 claims-set tests pass; a new-folder policy is found; Week 2 scores unchanged; `RB-7801` maps to its claim number; unknown id is "not loaded"; locked database gives the plain message |
| T27 | `tests/test_storm_graph.py` | RB-7801 full run, step order; same event twice runs once; `return` job runs only the named step; every edge is in the printed diagram; reducer keeps both steps' findings; rerun replaces by id; decided claim stops after load; write crash gives five findings not seven; three failures mark the job failed; no decision words |
| T28 | `tests/test_storm_photo_gate.py` | P29 bytes match the masked hash and the box is black; the original is refused and no call is made; a photo missing from `masks.json` skips `photo_look`; no original path in any checkpoint; a changed masked copy is refused; no masked folder means code-only checks |
| T29 | `tests/test_storm_complete.py` | RB-7811 with P24 only lists the daylight siding photo first; after P25 it's gone and the draft is withdrawn; RB-7802 has nothing missing; the draft step's input has only `submission_id` and `missing`; no-model wording; unknown location maps to "other" |
| T30 | `tests/test_storm_photo_look.py` | P24 caught by the brightness check with no call, then 2 `photo_look` and 0 `second_look` on RB-7811 with the known answers; `unclear` triggers one second look; still unclear gives "needs a person" and no third call; cached photo makes no call; a reply outside the labels is discarded; the prompt holds bytes and the part label only; model off makes no call |
| T31 | `tests/test_storm_flags.py` | one test per "Flags" row and per "Doesn't flag" row in T31; RB-7814 shows the roofer's note; RB-7817 changes no evidence status; rerun gives the same ids; RB-7815 not flagged; a bad date writes "couldn't read" |
| T32 | `tests/test_storm_reply_restart.py` | RB-7811 reply during the first job: first job complete, reply job looks at P25 only, draft withdrawn; same reply twice is one job; crash after `photo_look` doesn't repeat the call; spend counted once; P05's plate is black; a text-only reply makes no call |
| T33 | `tests/test_storm_holds_limits.py` | held claim stops at `hold_check` with no call; another adjuster's lift is refused and logged; setter's lift works and is logged; 5 photos give 4 looks; over-budget claim stops calls and gets "needs a person"; loop stops at the recursion limit; at most 4 looks in flight; unreadable holds store means held |
| T34 | `tests/test_storm_cost.py` | per-claim total equals the sum of calls incl. reruns; "cheap model only" listing; no-photo claim is $0; no personal detail in the report; missing usage is "unknown" |
| T35 | `tests/test_storm_question.py` (5 Jan) | flag page shows both INV-3105 copies; rejection stores who, when, why and queues a return; past-claims tool runs for RB-7812; unknown tool or other claim refused; no decision words or personal detail |

Also run before every push: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`,
`uv run python -m scripts.check_docs`, gitleaks, and the tools' own tests
(`uv run --script tools/storm/tests/run_tests.py`).

## Things to know

- The runner doesn't pass `recursion_limit`. Set it on the compiled graph
  (`graph.with_config(recursion_limit=25)`) and check in a test that it still applies when the
  runner invokes it.
- The runner gives each job its own thread (`job-<id>`). Anything a claim needs across jobs (photo
  looks, the evidence version, holds) lives in `store.py`, read in the first step.
- The runner retries a failed job from its checkpoint up to 3 times. That is why the write step
  must be safe to repeat.
- `report.py serve --adjuster "Eli Brooks"` records whatever name it was started with, not a
  sign-in. Fine for the demo; T35 must take who decided from the app's sign-in.
- Match storm files on submission id. Use `received_on` from `intake.jsonl` for the report date,
  not `created_at`.
- The brightness check (T30) needs Pillow, which the app doesn't have; only the masking tool's
  script does. Add `pillow==13.0.0` (the tool's pin) to the project, and run the check on the
  masked copy's bytes from `agent_photo`, never on the original.
- `000000` as a batch and `AS400-000000` as a case reference mean "unknown". Never match them.
