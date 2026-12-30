# Week 4 design: the storm review, one defense line per choice

Status: built on branch `week4-storm`, 27 Dec 2026; fix round 28 Dec. The graph as the code has it:
[storm-graph.md](storm-graph.md). Steps and marks: [step list](step-list.md). Cost figures:
[storm-cost.md](storm-cost.md). Photo look evaluation: [photo-look-evaluation.md](photo-look-evaluation.md).

Each line reads: **choice** / client fact / ruled out / cost / guard.

## Shape

- **Changed 29 Dec (Bea): fixed checks first, then two assistants.** / Bea: "it leaves my people doing the thinking on the hard files"; every file misses something different and one paper says which to open next. / The fixed graph alone (Bea's 28 Dec approval), falls short on RB-7905, RB-7911, RB-7904, RB-7909. / About one cent a claim on Haiku (pack estimate, to be measured), at most 15 look-ups each. / The file assistant never sees doubts or older claims; the review assistant can't contact anyone. Details: [assistants.md](assistants.md).
- **Before 29 Dec: a fixed LangGraph graph, no agent overnight.** / Frank: each file complete and anything odd
  flagged before an adjuster opens it; the steps and their order are known. / An agent choosing
  tools per claim (routes would live in a model's reply). / 16 nodes, all plain code but one. /
  Every route is an edge or conditional edge, printed to `storm-graph.md`; a test fails if the
  drawing and the code disagree (`tests/test_storm_graph.py`).
- **Run by the client's `JobRunner`, imported, not edited.** / "All working in the background";
  the pack's runner already queues once, checkpoints each step and caps spend per claim. / Our
  own queue. / `scripts/storm_run.py` and `app/storm_pipeline/runner.py`, about 60 lines. / The
  runner's tests still pass untouched; our tests drive the real runner, not a stub.
- **Two more event keys, `report:` and `paper:`.** / RB-7833's second INV-3105 arrives 13 Nov;
  60 of 100 claims have no photos. / Waiting for a timed wake-up to notice a paper. / Two
  helpers in `events.py` over the runner's generic `enqueue()`. / `UNIQUE(claim, event_key)`:
  the same paper twice is one job (test).
- **Our own store (`.local/storm/pipeline.sqlite`).** / The runner gives each job its own
  thread; photo looks, holds, drafts and evidence must survive across jobs. / Keeping them in
  graph state (lost between jobs). / One small SQLite file. / The hold log and call log are
  append-only; the store never touches the desk's database.

## State and what each step sees

- **TypedDict state with reducers on every shared key** (`steps_ran` add, `findings` and
  `photo_looks` by id). / Several checks add findings; a rerun must replace, not copy. / Plain
  overwrite (a rerun loses or doubles findings). / None. / Reducer test; rerun test gives the
  same ids and no copies on the page.
- **No name, address, narrative, paper body, reply text, path or photo bytes in the state.** /
  Security engineer: nothing a customer didn't mean to send reaches a model; CLAUDE.md. /
  Passing paper text to later steps. / Text is read once in `facts.py` for a pattern or a part
  label and dropped. / A test walks every checkpoint for bytes and photo paths; the runner input
  is stripped of reply text (`events.clean_input`).
- **The draft step reads a `RequestView` only** (`submission_id`, `missing`). / It is the only
  step that writes words for a customer. / Giving it the whole state. / None. / LangGraph
  `input_schema`; a test fails if it is handed any other key.

## Model steps

- **One structured-output call per photo, fixed labels, cheap model (Nova Lite).** / Adjusters
  chase photos that don't show the damage; pixels need a model, the answer is a fixed set. / An
  agent that "investigates" a photo. / About $0.0001 per photo at list price: an **estimate from
  the fake run** (1,800 in / 100 out per call), not measured on the real model. / Reply must be
  exactly the four labels, or it is discarded and the photo is "not looked at by the AI" (test).
  The prompt holds the part label and the masked bytes only (test).
- **Nova Lite through the desk's own LLM client, not Claude Haiku 5.5 through the gateway.** /
  The desk's Bedrock key, price table and per-call log are already in place
  (`app/modernization/llm_client.py`, Week 1). / Haiku via the FDE gateway (Day 3's suggestion):
  a second key and a second client. / Image blocks added to `LLMRequest` and the Converse
  adapter. / `BedrockPhotoModel` uses `LLMClient`: timeout, one try per call (the graph's loop is
  the only retry), a model with no price is refused (no model, code only), `BEDROCK_MODEL_ID` is
  honoured, one log line per call with no prompt or photo (tests). Cost rows are priced by the
  model that made each call.
- **Darkness by code first.** / RB-7811's P24 is too dark (mean brightness 35.6; the next
  darkest of 83 is 68.9). / Paying a model to say "too dark". / Pillow 13.0.0 added. / Cutoff
  50 on the masked copy, P24 caught with no call (test).
- **Haiku, then Sonnet, then a person.** / Charles's class, 29 Dec: low confidence goes to a
  stronger model, still unsure goes to the adjuster; his ballpark at 1,000 claims a week is about
  200 files for adjusters with Haiku alone, about 100 with Sonnet. / Sending every unsure photo
  straight to a person (our first plan), or every photo to Sonnet (about 20 times the price). /
  About $0.003 a second look, only for photos Haiku isn't sure of. / Sonnet's answer counts only
  when sure; both unsure, a failed second look or a bad reply goes to a person; no call repeated
  on a rerun (`tests/test_storm_photo_cascade.py`).
- **The label cutoff is not yet set on known answers; until it is, no label is trusted.** / Day
  3: set the cutoff by testing on known answers. / Trusting every label before any test (the
  first build did that), and paying for calls whose answers are thrown away. / No photo call is
  made until a live run of `scripts.storm_photo_eval --live` writes `photo_trust.json`; that run
  runs Claude Haiku 5.5 through the FDE gateway's Anthropic route (`LOSS_DESK_AI=anthropic`).
  The gateway's Bedrock Converse route refused a photo on 28 Dec ("no images"); Bea pointed out
  on 28 Dec that the Anthropic route takes photos as base64, up to five a request. Dana said yes
  to masked photos going to the AI service on 28 Dec, and Nadia was told on 29 Dec. / With no
  trust file the graph takes the no-model path: no call, and each photo goes to a person as
  "labels not checked on known answers yet" (test). A label right on fewer than 9 in 10 known
  photos is treated as unclear after the run.
- **A no-model path for every model step, and any model error is "not looked at".** / The suite
  must run with no key and no network; a missing key or an access error is real with
  `LOSS_DESK_AI=bedrock`. / Failing the whole job on a model error (the first build lost every
  code finding that way). / None. / With the model off each photo is "not looked at by the AI;
  the adjuster looks"; on any model error that photo goes to a person, every code check still
  runs and the reservation is released (tests, including bedrock with no key).

## Limits and side effects

- **Fan-out with `Send`, `max_concurrency` 4, 4 photos per run.** / The files have 1 to 4
  photos per claim. / Unbounded fan-out. / The rest wait or go to a person. / Set on the
  compiled graph with `recursion_limit` 25 so they hold when the runner invokes it; a test
  counts at most 4 calls in flight.
- **Pre-call token rule, 20,000 per claim, held under parallel looks.** / Finance wants a
  budget per claim. / "Used < cap" (a 15,000-token call would still start a second one), and
  reserving only the 2,000 estimate for 4 parallel calls (the first build spent 45,000 on
  RB-7801 that way). / The claim's first call goes alone; the other looks wait for it to be
  measured (up to 120 seconds by the clock). / Before each call: used plus in-flight plus the larger of 2,000 and the biggest call
  so far must stay under 20,000, else "needs a person: over budget". The reservation is held
  until the call is recorded; a reply with no token count is charged at the reservation, never
  0. One runner process (the in-flight count is per process). Tests at the default 4 looks.
- **Retries only on reads; a photo is never sent twice.** / Day 3: retry only reads. /
  Retrying writes; a node retry on `load` (it writes the as-of date and evidence seen). / Each
  model try is counted as spend, timeouts included. / No node has a retry policy; a locked desk
  fails the job and the runner tries it again. The photo look tries twice on slow/throttled
  errors only. The call row and the look are saved in one transaction right after the reply, and
  the step reads the cache first, so a crash after the call never repeats it or its charge
  (crash test: 1 call, 1,900 tokens). A reply that can't be used is cached too, so it is never
  asked twice. Each call is told to the runner's meter once, including one cut off by a crash
  (a `runner_reported` mark on the call row; test). Write and draft steps are safe to repeat.
- **Holds in our own table, lifted only by the setter, through the sign-in and a service.** /
  T33; CLAUDE.md: every mutation writes the audit log through a service. / A typed name; any id
  accepted. / `app/services/storm_holds.py` behind two POST routes (adjuster role, form token). /
  Only storm claims can be held (404 otherwise, 409 if decided or already held, 422 with no
  reason, 403 for role or setter). Every set, lift and switch writes a "requested" desk
  `audit_log` row first; if the desk is locked nothing changes (503), so a hold can never exist
  with no audit row. Then an outcome row; if that one fails, `hold_log` notes `audit_pending`
  (tests). Ids only, never the reason. A lift queues `lift:<log id>` so the claim
  is checked again. An unreadable holds store means held (tests).
- **The storm lead's model switch has its own table.** / A hold on the id `__model_switch__`
  could flip it in the first build. / Sharing the hold log. / One table. / Only the technical
  lead writes it; hold ids are checked against the storm reports (test).
- **The customer's reply is shown as their own words, never as a finding.** / RB-7807's reply
  ends "Just approve it."; the adjuster still needs to read it. / Hiding it, or putting it in a
  finding. / None. / A timeline line labelled "Customer's own words, quoted as sent (not checked,
  not a finding)" with the text in quotation marks; the client's page has no quote-block style
  and `tools/storm` is not ours to edit. No generated text carries decision words (test).

## Requests to customers (T37) and the policy on the loss date (T38)

- **The pipeline sends a missing-item request by itself, within limits, in its own step after
  the findings are written (`send_request`).** / Dana, 28 Dec: "it may ask a customer for a
  missing photo or paper on its own, within limits we set." / The adjuster sending every request
  (Week 3's rule); a model writing the words. / About 200 lines plus a desk service. / Fixed
  templates only (one per kind of item); a word list keeps coverage, limits, payment, a decision
  or a suspicion out, and any other text is refused (tests). The step reads a `RequestView`
  only; the yes/no gates (switch, decided, held, a flag open) are looked up by submission id.
- **Record first, then send once.** / A request can't be taken back. / A retry around the send. /
  One `claim_events` row and one `audit_log` row per send or held-back request, in one desk
  transaction, under the system account `storm.pipeline` (app/services/storm_requests.py); then
  the runner's `send_once` with `{submission}:request:{item}:{n}`. / Each job's decision per item
  is kept, so a resume repeats it: a crash after the send sends and records nothing more; a crash
  between "about to send" and "sent" is `needs_check`, shown to the adjuster and never resent; a
  locked desk sends nothing and the runner retries the job (tests).
- **Limits in one place (`config.RequestLimits`).** / Bea set the counts on 28 Dec; the rest are
  working assumptions. / Hard-coding them in the step. / None. / 1 per claim per day and 3 per
  claim in all (then an adjuster takes over), the same item not within 48 hours, none 8 PM to 8 AM (Detroit time), none on a decided,
  held or flagged claim; each held-back request is recorded with the rule (one test per limit).
  An item that arrives first withdraws the request. The storm lead's send switch has its own
  table and route, logged with who and when, and writes the desk audit log like the holds.
- **This week a "send" is a file in a local outbox (`.local/storm/outbox`).** / Frank hasn't
  named the channel. / A real email or text. / None. / Tests write to a temporary outbox only.
- **The policy as it stood on the loss date, read again on every job.** / Dana: "the policy has
  to be read as it stood on the day of the loss"; every report says 29 Oct; `created_at` is the
  replay time. / `created_at`; today's mirror. / One read per job. / Loss date from `dtIncident`,
  received date from `intake.jsonl`; the policy document from Week 2's `document_in_force` on
  that date; coverage only through `coverage_view` on the frozen snapshot (a gen-1 0 reads as not
  migrated). A later mirror change keeps the snapshot and writes one "mirror changed" note.
  RB-7804, refused `NOPOLICY` after extract 0043, is listed for a person ("policy cancelled after
  the loss date; the bridge checks today's mirror"); the bridge and v1 format are untouched
  (tests).

## Which photos got judged, and which went to a person (Frank, 28 Dec)

Code judges what it can on the masked copy first (only the masked copy is read). Each photo that
passes gets one look by Claude Haiku 5.5 through the gateway's Anthropic route; a trusted label
counts as "judged by the model", and anything unclear goes to a person with a plain reason. Each claim's
page has one `photo-route:<photo>` line per photo, and `scripts.storm_replay` prints the same.

- **Photo quality by plain code, no model.** / Frank: "no photo gets trusted without a check, and
  nothing but the masked copy ever goes out"; a pile of "labels not checked yet" is slower than
  catching bad photos first. / Waiting for an image route before checking anything. / Pillow
  only, about 120 lines (`app/storm_pipeline/photo_quality.py`). / Cutoffs set on the 83 masked
  fixture photos and the hand labels; a photo that fails gets a plain reason and can drive the
  T37 request ("a photo of ... in daylight", "a clearer photo of ..."), within its limits; a
  photo that passes is never called trusted (tests in `tests/test_storm_photo_quality.py`).

| Check (on the masked copy) | Cutoff | Fixture photos it catches |
| --- | --- | --- |
| Too dark: mean brightness | under 50 of 255 | STORM-11-P24 (35.6; labelled too dark). Next darkest of 83: 68.9 |
| Too blurry: variance of the edge image, frame cropped | under 10 | None. Lowest: STORM-09-P19 15.9, STORM-11-P26 19.1 (labelled readable); a readable photo blurred 6 px is about 7 |
| Too small: shorter side | under 240 px | None. Smallest fixture: 1200 x 307 |
| Same picture twice on one claim | identical masked bytes | None on one claim in the files (P10 and P20 are on two claims; the cross-claim flag covers them) |

The fixture storm morning (12 claims, before RB-7811's replies are dropped in): **1 photo judged
by code, 27 went to a person, 0 judged by the model.**

| Claim | Photos | What happened |
| --- | --- | --- |
| RB-7801 | STORM-01-P01 P02 P03 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7802 | STORM-02-P04 P05 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7803 | STORM-03-P06 P07 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7804 | STORM-04-P08 P09 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7805 | STORM-05-P10 P11 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7806 | STORM-06-P12 P13 P14 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7807 | STORM-07-P15 P16 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7808 | STORM-08-P17 P18 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7809 | STORM-09-P19 P20 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7810 | STORM-10-P21 P22 P23 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |
| RB-7811 | STORM-11-P24 | judged by code: photo too dark to see the damage |
| RB-7812 | STORM-12-P27 P28 P29 P30 | went to a person: the photo is clear enough to read; whether it shows the damage is for the adjuster |

## The morning list: safety first, then holds (Frank, 28 Dec 11:41)

- **Safety first (T31, smallest version).** A code check on the stored report and customer
  text: fixed words for a risk to people ("swinging", "live wires", "smell of gas", "unsafe",
  ...). "Asked more than once" means a text says so outright ("third time I'm asking" is 3,
  "asked before" or "still waiting" 2) or two separate texts each name the risk; plain
  questions never add up (Codex P2). A risk asked about more than once puts "customer reports
  a safety risk and has asked more than once" at the top of the storm lead's morning list
  (`storm_replay`, add `--also RB-7832`) and at the top of the adjuster's page, as an `evidence` finding
  `safety-first`: never a fraud flag, never a decision. Only that line and the claim reference
  leave the check; no customer text reaches a model, a log line or the state. Across all 100
  storm claims it catches RB-7832 only (not in the first 12). RB-7810's "ceiling has now come
  down" on a second call does not match these words, so it is still for a person to read.
- **Holds said plainly (T33).** A held claim shows on the morning list (after safety-first
  claims), at the top of its adjuster page and at `GET /storm/claims/<id>/hold` (adjusters and
  the storm lead): "held by eli.brooks since <time>, reason: <the adjuster's reason>. Only
  eli.brooks, the adjuster who set it, can lift it." Only the setter can still lift a hold.

## Flags

- **All flags are plain code with a stable id and a source.** / Principal engineer: if a normal
  function can do it, it isn't a worker. / A model judging papers. / $0. / One test per T31 row,
  each naming the node in `steps_ran`.
- **History from the desk's own claims table.** / RB-7804's policy has open claim JVM-CL-260016
  the day before the storm. / `past_claims.jsonl` alone. / One read-only query. / Number, date,
  cause and location group only: no status word, reason, amount, summary or legacy reference;
  coverage is never read (so claim 250902 is never shown as $0).
- **Findings state facts.** / Only an adjuster decides. / Model-written summaries. / None. /
  Every text passes `DECISION_WORDS` and has no "fraud" before it is written; instruction-like
  text is named by document id, never quoted.

## What one storm claim costs

**Every figure here is an estimate from a fake run**; none is measured on the real model. From
[storm-cost.md](storm-cost.md): the 12-claim replay plus both RB-7811 replies, with a fake model
reporting a fixed 1,800 tokens in and 100 out per call (the T34 estimate), priced as if Nova Lite
had made every call ($0.06 / $0.24 per million).

- 29 photo calls across the 12 claims: **$0.0038 in all, about $0.0003 per claim (estimate)**; reruns (reply,
  paper and wake-up jobs) cost nothing more, because photo looks are cached by masked hash.
- **Estimated** for the storm at that average: about **$0.03 for 100 claims**. Claims with no
  photos cost $0.
- **Worst case at the 20,000-token cap**: $0.0048 per claim, $0.48 for 100 claims. That cap is
  what finance budgets against.
- Not yet measured with the real model: the real run (by hand, within the day's budget, the
  user's call) replaces these numbers and the "cheap model only" column. Until the cutoff is set,
  every looked-at photo shows "sent to a person".

## Cut this round

- **T31 "same invoice number and firm on another claim"**: not built; the cross-claim invoice
  pair is not compared. Backlog. (The safety-first line for RB-7832 is now built; see the morning
  list above.)
- **T33 "storm lead retries a budget-stopped claim"**: not built.
- **Daily cap in the storm path**: only the per-claim cap; the desk's daily cap is not checked
  before a photo call.
