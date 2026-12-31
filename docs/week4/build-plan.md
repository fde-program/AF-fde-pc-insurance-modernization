# Week 4 build plan (for the developer)

Status: draft, 27 Dec 2026, revised after the reviewer's pass and on 28 Dec for Dana's email (T37
auto-send within limits, T38 policy on the loss date), waiting on Bea's sign-off of the tickets (Mon 28 Dec). Build in this
order, Mon 28 to Thu 31 Dec; the pull request to main is due Thu 31 Dec at noon. Steps and
marks: [step list](step-list.md). Tickets: [T26 to T38](../tickets/README.md).

## Bea's two assistants (29 Dec, 3:26 PM): what changes in the build

Bea's email replaces "no agent in the overnight run": the fixed checks stay and run first, then two
assistants take what they can't settle. Design and rules: [assistants.md](assistants.md). Dana's
update the same minute lets the AI read claims, notes and papers once personal details are out.
The client's add-on pack (26 claims in labelled folders, `fixtures/storm_addon/`) is loaded and is
our test set; the folder names and pages never reach the assistants.

**Order of work, Wed 30 to Thu 31 Dec noon.**

| Order | What | Hours | Lands in |
| --- | --- | --- | --- |
| 1 | Changed tickets to Bea (morning) | done 29 Dec | this branch, email |
| 2 | Personal details out of paper text, with the every-tool test | 1.5 | `app/storm_pipeline/redact.py` |
| 3 | Read the add-on tables (`cs_storm_*`, `evidence`), copy `cs_storm_history` into our request records once | 1 | `app/storm_pipeline/addon.py` |
| 4 | File assistant: tools, 15 look-up cap, stop reasons, saved-answer tests on folders 1, 2 and 7 | 3 | `app/storm_pipeline/file_assistant.py` |
| 5 | Review assistant: tools incl. T35 look-ups, note, saved-answer tests on folders 3, 4 and 5 | 3.5 | `app/storm_pipeline/review_assistant.py` |
| 6 | Graph: the two steps after the fixed checks, the printed diagram | 1 | `graph.py`, `storm-graph.md` |
| 7 | Real runs: RB-7903 first, then one folder, then the first 12 claims and the 28 practice files | 1 | by hand |
| 8 | T34 cost page from the real runs, four-way split | 0.5 | `storm-cost.md` |
| 9 | Pull request Design part, readout, deck; review pass and Codex | 2 | PR #93 |

Total about **13.5 hours** from Wednesday morning to Thursday noon. That is more than fits.

**Where it stands, 29 Dec evening:** steps 2 to 8 are built and run for real on all 26 add-on files
(as a graph of their own, `assistants_graph.py`; the main graph's load step takes the pack on 5 Jan).
What the runs show and what is still short: [assistant-results.md](assistant-results.md). Left:
the flag fix (code sets the flag from the note's worries), RB-7905, then step 9 (PR Design part,
readout, deck).

**What I'd move to make Thursday noon (for Bea).**
1. T36's storm morning, real sending, reminders, a full storm night and the side-by-side design
   comparison: 5 Jan (Bea already allows this).
2. T35's question box and reject-with-reason: 5 Jan (Bea allows this). Its look-ups come Thursday.
3. Folder 6 (no labels) and the rest of the 26 add-on claims beyond folders 1 to 5 and 7: run if
   there's time; the pack says all 26 aren't needed.
4. T33's model and send switches as a page: an environment setting instead.
5. If still behind on Wednesday evening: the review assistant ships with older claims and repair
   records but without the Sonnet second look on photo-paper disagreements (Haiku's unsure cases
   still go to Sonnet).

## Where a model is used (29 Dec, after Charles's answer)

Charles's class on 29 Dec talked about a supervisor and several agents, each with its own tools.
The brief says the opposite ("checked in the background without a chatty agent swarm"; "if a
normal function can do the step, do not turn it into a conversational worker"). We asked him, and
Charles answered on 29 Dec, 12:40 PM: **keep agents where there is real judgment.** He also said
an add-on package of storm claims, example cases and business rules is coming; when it lands we
fold it into the tickets and tests.

Bea, 28 Dec 4:07 PM: the gateway does take photos (base64, up to five a request, through the
Anthropic route), so T30 checks each masked photo against what the customer reported. Nothing
about who decides changes: only an adjuster decides a claim.

**What that means here.**
- The graph stays as designed: plain-code steps in a fixed order, routed on the event kind. Every
  check Bea approved (T29 complete, T31 flags, T33 limits, T37 limits, T38 loss date) stays plain
  code with its tests.
- The one step with real judgment is looking at a photo: code can tell a photo is too dark, but
  not whether it shows hail damage on siding. That step (`photo_look`, T30) is the only model
  call. It is one call per photo with a fixed question and fixed labels, not a tool loop.
- Customer requests (T37) use fixed templates and plain-code limits. Wording a request from a
  template needs no judgment, so no model writes to a customer.

**Customer-facing kept apart from internal checks, proved by tests.**
- The request step sees only `RequestView` (submission id and missing items). It never sees a
  finding, a flag, a past claim, coverage or a hold.
- No internal check has a way to write to a customer.
- Paper and message text never reach the model. The photo look's prompt holds the masked photo
  and the reported part only.

**The model.**
- Claude Haiku 5.5 through the FDE gateway's Anthropic route (`AnthropicPhotoModel`, with
  `FDE_GATEWAY_BASE_URL` and `FDE_GATEWAY_KEY`), switched on with `LOSS_DESK_AI=anthropic`.
- One photo a request as base64, shrunk so the long side is at most 1000 px (about 1,300 tokens).
- With the model off, photos that pass the code checks go to a person. The tests, the replay and
  the demo dry run cost nothing and give the same result every time.
- At most four photo looks a run and the claim's token budget (T33). Anything unclear goes to a
  person.

**Simpler versions we ruled out, and the one we didn't build (for the readout).**
- *All plain code, no model.* What we first planned. It can't tell whether a photo shows the
  reported damage, so every photo would go to a person.
- *A supervisor plus intake, consistency and customer request agents.* Each step there is already
  a function with a fixed rule; an agent choosing which checks to run adds cost and makes the
  results change run to run, with no judgment gained. Charles agreed: keep agents where there is
  real judgment.
- *A model writing customer requests.* Templates already say what is missing; a model there could
  only add risk (a finding leaking into a request would tip off a customer).

**Second look (29 Dec, after Charles's class).** Haiku answers with a confidence; a photo it
isn't sure of gets one look on Claude Sonnet 5.6; still unsure goes to the adjuster. Same masked
copy, same question, same fixed labels. It is still one call at a time, not an agent loop.

**Order of work, Tue 29 to Thu 31 Dec.**
1. `photo_look` on the Anthropic route, with a stand-in model in tests (done 29 Dec). Then the
   real evaluation on the known-answer photos, within the day's budget.
2. T30, T34 and T36 updated and sent to Bea; the design doc and the step list updated; Nadia told
   (done 29 Dec).
3. Charles's add-on package, when it lands: new claims and rules into the tickets and tests.
4. Codex, push, and pull request #93 updated.

## Before anything else

1. **Done: the suite was red after the Week 4 pack.** Nine tests in `tests/test_claims_set.py`
   errored with `table agent_drafts already exists`. The pack's stand-in table is now `my_drafts`
   (8164be4). That file isn't pinned by `tests/test_handoff.py`; the pinned files are the ADRs,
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
| 1 | T26 Start from what works | 0.5 | `app/modernization/policy_search.py` (`DOCUMENT_FOLDERS` adds `fixtures/claims_set/policy_documents`), `app/storm_pipeline/lookup.py` |
| 2 | T27 Storm review graph | 3 | `app/storm_pipeline/state.py`, `graph.py`, `store.py`, `write.py`, `events.py` (`report:` and `paper:` keys), `scripts/storm_run.py`, `docs/week4/storm-graph.md` (printed diagram) |
| 3 | T28 Only masked photos | 1 | `app/storm_pipeline/photos.py` (wraps `storage.agent_photo`) |
| 4 | T29 Complete file | 1.5 | `app/storm_pipeline/parts.py` (location to part), `complete.py`, `request_draft.py` |
| 5 | T31 Flags | 3 | `app/storm_pipeline/checks/` (`photo_facts.py`, `papers.py`, `history.py`, `instructions.py`, `report_match.py`) |
| 6 | T30 Photo look | 2 | `app/storm_pipeline/photo_look.py`, `known_answers.json` under `tests/fixtures/storm/`, `scripts/storm_photo_eval.py` |
| 7 | T32 Reply mid-check, restart | 1.5 | `graph.py` (evidence version), `store.py` (photo cache), tests |
| 8 | T33 Holds and limits | 2 | `app/storm_pipeline/holds.py`, `limits.py`, `app/routes/storm_holds.py` (set, lift, retry, model switch; behind `app/auth.py`) |
| 9 | T34 Cost per claim | 1 | `scripts/storm_cost.py`, `docs/week4/storm-cost.md` |
| 10 | T38 Policy as it stood on the loss date | 1 | `app/storm_pipeline/facts.py` (loss date from `dtIncident`, `received_on`; Week 2 `document_in_force`; mirror-changed note) |
| 11 | T37 Ask the customer for a missing item, within limits | 2.5 | `app/storm_pipeline/send_request.py`, `request_limits.py`, a desk service that records each send in `claim_events` and `audit_log` (system account `storm.pipeline`), `.local/storm/outbox` |
| 12 | T36 Replay a storm morning, one photo live | 2 | `scripts/storm_replay.py` |
| 13 | Real-model run: T30 evaluation, T34 measured cost | 0.5 | by hand, within the day's budget |
| 14 | Pull request Design part (choice, client fact, ruled out, cost, guard), readout, deck | 1.5 | pull request description, readout, deck |
| 15 | Review pass before pushing | 1 | the five checks, plus the tools' own tests |
| after 31 Dec | T35 Question a flagged claim (5 Jan) | 4 | `app/storm_pipeline/question_agent.py`, reusing `app/modernization/claim_agent.py` patterns |

Total: **24 hours to Thu 31 Dec at noon, with T37 and T38 added on 28 Dec. That doesn't fit
comfortably.** Much of T27 to T34 is already built (see the commits since 28 Dec), so what's left
is less, but we say plainly it's tight. The second look on Sonnet was added on 29 Dec after
Charles's class. If we are behind on Wednesday evening, cut in this order and say so in the pull request:
T36's real-model switch; T33's model and send switches as a page (use an environment setting);
T31's cross-claim invoice and safety rows; T37's quiet hours (Bea's 1-a-day and
3-per-claim limits, the once-per-48-hours rule, stop on arrival and no send on a flagged claim stay).

T31 comes before T30 on purpose: it needs no model, so the whole graph works with the model off
before any call is added.

## Package layout

```text
app/storm_pipeline/
  __init__.py
  state.py          StormReview TypedDict, reducers, envelopes
  graph.py          build(checkpointer) -> compiled graph, with recursion_limit 25
  lookup.py         submission id -> claim number, read-only (fnol_submissions)
  events.py         report: and paper: event keys, through job_runner.enqueue()
  facts.py          load step: claim, coverage_view, paper fields, photo ids, history from the
                    app's claims table (seeded claims and claims_set load)
  store.py          .local/storm/pipeline.sqlite: photo looks, holds, hold log, evidence version
  photos.py         photo gate; the only place that calls storage.agent_photo
  parts.py          loss location -> location group -> part (table in T29)
  photo_look.py     brightness pre-check lives in photo_facts; cheap call, no-model path
  complete.py       what's missing, most important first
  checks/           plain-code flags (T31)
  request_draft.py  template draft; sees RequestView only
  send_request.py   T37: limits, send_once, record in claim_events + audit_log, outbox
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
    tier: Literal["cheap"]  # the second look (Sonnet) is decided in the step, tier "strong"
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
    tier: Literal["cheap", "none"]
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
4 (an `unclear` answer is listed for a person) -> `complete` -> `paper_checks` -> `history_checks` ->
`instruction_check` -> `report_match` -> `limits` (over: `needs_person`) -> `request_draft` ->
`write_findings` -> `send_request` -> end. "Decided?" and "held?" are conditional edges out of `load` and
`hold_check`, not nodes. A `return` job goes `load` -> `hold_check` -> the step in
`payload["step"]` -> `write_findings`. A reply, paper or photo job takes the full route; the photo
cache means only new photos cost a call.

Retry policy only on `load` and `photo_look` (transient errors, 2 tries). Every model attempt is
counted as spend, and the budget is checked again before a retry. None on
`write_findings`, `request_draft` or `send_request`. The first two are safe to repeat because the
runner re-runs a step that crashed partway; `send_request` uses `send_once` and records before it
sends, so it never repeats.

## Acceptance tests the tester will check

Each test reads `steps_ran` from the final checkpoint, not only the answer. New tests go in new
files (`tests/test_storm_*.py`). All of them run with the model off or a fake model; no network.

| Ticket | Test file | Tests |
| --- | --- | --- |
| T26 | `tests/test_storm_lookup.py`, `tests/test_policy_search_new_folder.py` | a new-folder policy is found; Week 2 scores unchanged; `RB-7801` maps to its claim number; unknown id is "not loaded"; locked database gives the plain message |
| T27 | `tests/test_storm_graph.py` | RB-7801 full run, exact node order from T27; a `paper:` event for JVM-EV-262218 runs `paper_checks` and writes the two-totals finding, twice is one job; RB-7814 `report:` event with no photos skips `photo_look`; same event twice runs once; `return` job runs only the named step; every edge is in the printed diagram; reducer keeps both steps' findings; rerun replaces by id; decided claim stops after load; write crash gives five findings not seven; three failures mark the job failed; no decision words |
| T28 | `tests/test_storm_photo_gate.py` | P29 bytes match the masked hash and the box is black; the original is refused and no call is made; a photo missing from `masks.json` skips `photo_look`; no original path in any checkpoint; a changed masked copy is refused; no masked folder means code-only checks |
| T29 | `tests/test_storm_complete.py` | RB-7811 with P24 only lists the daylight siding photo first; after P25 it's gone and the draft is withdrawn; RB-7802 has nothing missing; the 29 location values map as in T29's table and RB-7807 is `window`; the draft step's input has only `submission_id` and `missing`; no-model wording; unknown location maps to "other" |
| T30 | `tests/test_storm_photo_look.py` | RB-7811 with all three photos on file: P24 caught in `photo_facts` with no call, then 2 `photo_look` calls; `unclear` gives "needs a person" and no second call; a timeout then success counts two calls; cached photo makes no call; a reply outside the labels is discarded; the prompt holds bytes and the part label only; model off makes no call |
| T31 | `tests/test_storm_flags.py` | one test per "Flags" row and per "Doesn't flag" row in T31, each checking the node in `steps_ran` and the set loaded (`storm`, `--practice` or `--all`); RB-7814 shows the roofer's note; RB-7817 changes no evidence status and is not quoted; RB-7812's past-claim note has no status word; RB-7804 shows JVM-CL-260016, matches nothing on `AS400-000000`, never shows $0; rerun gives the same ids; RB-7815 not flagged; a bad date writes "couldn't read" |
| T32 | `tests/test_storm_reply_restart.py` | RB-7811 reply during the first job: first job complete, reply job starts `load`, `hold_check` and looks at P25 only, draft withdrawn; same reply twice is one job; crash after `photo_look` doesn't repeat the call; spend counted once; P05's plate is black; a text-only reply makes no call |
| T33 | `tests/test_storm_holds_limits.py` | held claim stops at `hold_check` with no call; a held claim's reply job stops there too; no sign-in or bad form token changes nothing; the model switch makes `photo_look` call nothing and is logged; another adjuster's lift is refused and logged; setter's lift works and is logged; 5 photos give 4 looks; 15,000-token calls: first made, second refused by the pre-call rule, "needs a person"; loop stops at the recursion limit; at most 4 looks in flight; unreadable holds store means held |
| T34 | `tests/test_storm_cost.py` | per-claim total equals the sum of calls incl. reruns and retries; "cheap model only" vs "sent to a person"; storm total and worst case at the cap; no-photo claim is $0; no personal detail in the report; missing usage is "unknown" |
| T36 | `tests/test_storm_replay.py` | 12-claim replay with the model off: every job done or waiting, `steps_ran` per event kind as the step list; second replay queues nothing; live P25 drop runs one job, `photo_gate` before `photo_look`, draft withdrawn; output has ids and counts only |
| T37 | `tests/test_storm_send_request.py` | RB-7811 at 9 AM: `send_request` after `write_findings`, one outbox request from the template, one `claim_events` and one `audit_log` row; crash after send resends nothing; crash mid-send is `needs_check`; item arrives first, nothing sent; same item within 48 hours, third that day, 10 PM, flagged claim (RB-7833), switch off: nothing sent and the limit recorded; input has only `submission_id` and `missing`; text equals a template; locked desk sends nothing |
| T38 | `tests/test_storm_loss_date.py` | loss date 2026-10-29 and received 2026-10-30 whatever the clock; cited document in force on 29 Oct; mirror change keeps the snapshot and writes one note; RB-7804 `NOPOLICY` after extract 0043 listed for a person, no request sent; gen-1 limit 0 shown as not migrated |
| T35 | `tests/test_storm_question.py` (5 Jan) | flag page shows both INV-3105 copies with no model call; rejection takes who from the sign-in and the return job runs `paper_checks` only; past-claims tool runs once for RB-7812 and returns no status, reason or amount; claim 250902 shown as not migrated; unknown tool or other claim refused; no decision words or personal detail |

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
- History comes from the app's `claims` table, not only `past_claims.jsonl`. RB-7804's policy has
  seeded claims JVM-CL-260016 (open, kitchen, 28 Oct) and JVM-CL-250902 (generation 1, limit 0 =
  not migrated, the client's exact sentence). Read coverage only through `coverage_view`.
- The tools' finding kinds are fixed (`evidence`, `fraud_flag`, `policy_note`); keep the word
  "fraud" out of the text itself.
