# T30: Does the photo show what the customer reported? Code checks the photo first, then the model looks, and anything unclear goes to a person

## User story

As an adjuster, I want each storm photo checked against what the customer told us before I open
the file (shows the reported damage, shows the part but no damage, shows something else, shows
nothing useful, too dark), so that I only chase the photos that need it.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** Approved by Bea on 28 Dec with no photos going to a model, then **sent back by Bea, 28 Dec 4:07
PM**: the gateway does take photos (base64, up to five a request, through the Anthropic route),
and the storm photos were given to be used. Revised 29 Dec. To Bea again. Estimate: **2 hours**.
Steps 6, 7 and 8 in the [step list](../week4/step-list.md). The photo look is one of the few steps
with real judgment, so it is one of the few places a model is used (Charles, 29 Dec: keep agents
only where there is real judgment; see the [build plan](../week4/build-plan.md)).

## Changed 29 Dec (Bea's two assistants)

Dana, 29 Dec 3:26 PM: the AI may "say what the photo shows and whether it matches the report, and
leave the adjuster a short note with no personal details in it. Its raw replies stay out of the
logs." Bea's rule 3: Haiku 5.5 and Sonnet 5.6 are both approved, photos included. Design: [two assistants](../week4/assistants.md).

- The photo look keeps its fixed labels and adds one short note for the adjuster (what the photo
  shows, and whether it matches the reported part), checked for personal details and decision words
  before it is kept. Raw replies are still never logged.
- Sonnet takes a second look when Haiku is unsure, **or when the photo and the papers disagree**
  (Bea's rule 3). The review assistant may ask for that second look; it is still one look per photo.
- Each photo is read once and the answer saved. Both assistants read the saved answer, never a new call.

New done-when:

- [x] Given a photo whose Haiku label is sure but a paper on file says the opposite, then one Sonnet
      look is made and both answers are kept with the reason for the second look. *Built: app/storm_pipeline/second_look.py, wired in the graph and in scripts/storm_assistants.py --live; tests/test_storm_second_look.py::test_a_sure_first_look_a_paper_contradicts_gets_one_stronger_look_both_kept, ::test_in_the_graph_the_review_assistant_gets_the_stronger_look_from_the_deps, tests/test_storm_second_look_script.py. Only a masked copy a person has checked, with a first look on file, is sent; a rerun never repeats the call.*
- [ ] *Partly: review notes are cleaned of personal details and word-checked (test_the_note_never_says_fraud_or_what_anyone_intended, test_the_word_rule_covers_the_worries_too), but the photo look's own short note isn't built; any note text in its reply is dropped.* Given any note, then it holds no name, street, phone or email, and no decision word.

## What changes

**Code checks every photo first, with no call.** In `photo_facts`, on the masked copy only: too
dark, blurry, too small, or the same picture twice on the claim. A photo that fails gets a plain
reason and drives a request for a clearer photo (T29, T37). RB-7811's STORM-11-P24 is caught as
"too dark" and drives the request for "a photo of the west wall siding in daylight".

**Then the model looks at each photo that passed, against what the customer reported.**
- Through the FDE gateway's Anthropic route, on Claude Haiku 5.5 (`LOSS_DESK_AI=anthropic`, with
  `FDE_GATEWAY_BASE_URL` and `FDE_GATEWAY_KEY`). The Bedrock Converse route we tried first takes
  text only.
- Only the masked copy goes (the listed boxes solid black, hidden data removed), shrunk to at most
  1000 px on its long side, as base64. One photo a request, well inside the gateway's five.
- With it goes one fixed question naming the reported part (for example "siding"), nothing else:
  no submission id, no name, no address, no claim story, no paper text.
- Fixed answers only:
  - `view`: `shows_reported_damage`, `shows_part_no_damage`, `shows_other_damage`,
    `nothing_useful`, `too_dark_or_blurred`, `unclear`
  - `long_standing_signs`: `yes`, `no`, `unclear` (mold, weathered wood, old stains)
  - `stories`: `one`, `two_or_more`, `unclear`; `wall`: `siding`, `brick`, `other`, `unclear`
- **Against what the customer told us:** `view` answers whether the photo shows the reported part
  and damage to it, and plain code compares `stories` and `wall` with the report's own words
  ("two-story", "brick"), matched in our code; the report's words never go to the model (T31).

**Haiku, then Sonnet, then a person** (Charles's class, 29 Dec). Haiku also answers with a
`confidence` (`high`, `medium`, `low`). A photo gets a second look on Claude Sonnet 5.6, the same
masked copy and the same question, when Haiku is not `high`, says `unclear`, or gives a label we
don't trust yet. Sonnet's answer counts only when it is `high` and not `unclear`. Otherwise, or if
the second look fails, the photo goes to a person. The model's own confidence never makes a label
trusted: which labels we trust is set on photos we labelled by hand. A label Haiku gets right on
fewer than 9 in 10 of the known photos, or checked on fewer than 10 of them, always gets the
second look, and when Haiku was sure of such a label Sonnet must agree with it; if they disagree,
a person looks. After the first real run (9 photos, 29 Dec) that is every label, so for now every
photo Haiku labels gets Sonnet's look too.

**Anything unclear goes to a person.** Both models unsure, a reply outside the fixed labels, or a
timeout twice: "not looked at by the AI; the adjuster looks", or "both models were unsure". The
model never decides anything; the adjuster does.

**Before the first photo goes** (Bea and Nadia, 28 Dec): a second person checks each photo's box
list, and a photo with no agreed list is refused. Nadia was told on 29 Dec. The originals stay
with the adjuster.

**Nadia's three rules (29 Dec, 1:06 PM), each with a test** (`tests/test_storm_photo_nadia.py`):
- **What the gateway receives:** the masked image and the fixed question, nothing else. No claim
  number, photo id, name, address, legacy reference or narrative.
- **What we keep:** only the parsed labels (the verdict), the record key and the token counts. The
  model's reply is never stored or logged as free text, so it can't repeat a plate or a name. A
  failure is recorded by its kind only (for example `error:RuntimeError`), never its message.
- **What the model can do:** mark a photo clear or unclear for a person, with one of the fixed
  labels. It never changes a claim's state, writes a decision or suggests one.

**Limits and cost.** At most four photo looks a run and the claim's token budget (T33). Results
are kept by masked SHA-256, so a rerun, a reply or a return job never pays twice. Retry only on
slow, throttled or dropped calls (2 tries), each counted as spend. A photo is about 1,300 tokens
in and 40 out: about $0.00015 a photo at Haiku 5.5's price ($0.10 and $0.50 per million tokens),
so the 28 photos of the first 12 claims cost well under one cent. A second look on Sonnet 5.6
(assumed $2 and $10 per million, as Sonnet 5.5; the gateway key reaches Sonnet 5.6, not 5.5) is about $0.003. If 1 photo in 5 needs it, a photo averages about
$0.00075, and the first 12 claims about 2 cents. The evaluation measures how many photos each
model settles; T34 shows the measured figure.

The report and the replay list, for every photo, who judged it: code, the first model, the
stronger model, or a person.

## Known answers (from the photos we looked at, 27 Dec)

P24 is caught by code, with no call. The other rows are the model's expected answers, written
down before any model run; the evaluation checks the model against them.

| Photo | Claim and reported part | Expected |
| --- | --- | --- |
| STORM-11-P24 | RB-7811, siding | `too_dark_or_blurred` |
| STORM-11-P25 | RB-7811, siding | `shows_reported_damage` |
| STORM-11-P26 | RB-7811, siding | `shows_other_damage` (water on an inside floor) |
| STORM-01-P02 | RB-7801, roof (attic leak) | `shows_part_no_damage` |
| STORM-02-P04 | RB-7802, fence | `shows_reported_damage` |
| STORM-04-P08, P09 | RB-7804, inside wall | `long_standing_signs: yes` (heavy mold) |
| STORM-07-P15 | RB-7807, window (location "Front elevation", report says window) | `stories: one`, `wall: siding` |
| STORM-12-P27 | RB-7812, porch roof | `shows_reported_damage`, `wall: brick` |

The developer labels the other photos of the first 12 claims the same way and the tester checks
them before the cutoff is set. The labels are ours, written down before any model run.

## Done when

- [x] Given RB-7811 with all three photos on file (a test fixture; in the replay P25 and P26
      arrive with replies), when the claim runs with a stand-in model, then `photo_facts` marks
      P24 "too dark" by code with no call, P25 and P26 each get one `photo_look` call, and the
      missing list asks for the daylight siding photo. *Built: tests/test_storm_photo_look.py::test_rb7811_dark_photo_by_code_then_two_calls_with_the_known_answers, tests/test_storm_photo_quality.py::test_rb7811s_dark_photo_is_judged_by_code_and_asks_for_a_daylight_photo.*
- [x] Given a blurry photo, a too-small photo and the same picture twice on one claim (test
      fixtures), then each gets its own plain reason, worked out on the masked copy, with no call. *Built: tests/test_storm_photo_quality.py::test_blurry_and_too_small_are_caught_by_code, ::test_the_same_picture_twice_on_a_claim_is_judged_by_code, ::test_only_the_masked_copy_is_read_for_the_checks.*
- [x] Given the request sent, then it holds the shrunk masked photo as base64 and the fixed
      question with the part label only: no submission id, narrative or paper text (test inspects
      the stand-in client's input). *Built: tests/test_storm_photo_look.py::test_the_prompt_holds_the_bytes_and_the_part_label_only, tests/test_storm_photo_nadia.py::test_the_gateway_receives_the_masked_image_and_the_fixed_question_only, tests/test_storm_photo_anthropic.py::test_a_big_photo_is_shrunk_to_1000px_on_its_long_side_before_it_goes.*
- [x] Given a stand-in model that answers `unclear` for P26, then the report has a "needs a person"
      finding for P26, `steps_ran` shows `photo_look` once for P26, and no second call is made. *Built: tests/test_storm_photo_look.py::test_unclear_goes_to_a_person_with_no_second_call.*
- [x] Given P25 already looked at, when RB-7811's reply job runs, then no model call is made for
      P25 (cache by masked hash; test counts calls). *Built: test_t30_rb7811_reply_job_makes_no_call_for_p25_already_looked_at.*
- [x] Given a model reply outside the fixed labels, or with extra text, then it is discarded, the
      photo goes to a person, nothing from the reply reaches the report, and the run continues. *Built: tests/test_storm_photo_look.py::test_a_reply_outside_the_labels_is_discarded, tests/test_storm_fix_round2.py::test_a_discarded_reply_is_not_asked_again_after_a_crash.*
- [x] Given the report and the replay output, then every photo is listed with who judged it (code,
      model or person). *Built: tests/test_storm_photo_quality.py::test_the_replay_lists_each_photo_plainly, ::test_with_checked_labels_the_model_judges_and_it_says_so.*
- [x] A timeout then a success counts as two calls in the claim's spend. *Built: tests/test_storm_photo_look.py::test_a_timeout_then_a_success_counts_two_calls, tests/test_storm_cost.py::test_a_claims_total_is_the_sum_of_its_calls_reruns_and_retries_included.*
- [x] Given RB-7811 run through the gateway client (a stand-in that records every request), then
      each request holds only the image and the fixed question: no claim number, photo id,
      holder name, address, legacy reference or narrative (Nadia). *Built: tests/test_storm_photo_nadia.py::test_the_gateway_receives_the_masked_image_and_the_fixed_question_only.*
- [x] Given a model reply that repeats a plate and a name, and a failure whose message does too,
      then neither appears in any stored record or log line; the failure is kept by its kind only
      (Nadia). *Built: tests/test_storm_photo_nadia.py::test_a_reply_and_a_failure_are_never_kept_as_free_text.*
- [x] Given every photo looked at, then no claim's status, decision or reason changes, no decision
      is written to the audit log, and no finding uses decision wording (Nadia). *Built: tests/test_storm_photo_nadia.py::test_the_model_marks_photos_for_a_person_and_never_touches_the_claim.*
- [x] An evaluation script runs the known-answer set against the real model once, by hand, with
      the cost printed, and the result is written to `docs/week4/photo-look-evaluation.md`. *Built: scripts/storm_photo_eval.py, docs/week4/photo-look-evaluation.md (live run 29 Dec, cost printed).*

- [x] Given Haiku answers with `confidence` below `high`, `unclear`, or an untrusted label, then
      Sonnet looks once; a sure Sonnet answer is kept as "judged by the stronger model", and an
      unsure one sends the photo to a person as "both models were unsure"
      (`tests/test_storm_photo_cascade.py`). *Built: tests/test_storm_photo_cascade.py::test_an_unsure_first_look_is_settled_by_the_second, ::test_both_unsure_goes_to_a_person, ::test_a_label_we_do_not_trust_yet_gets_the_second_look.*
- [x] Given a sure, trusted Haiku answer, then no Sonnet call is made. *Built: tests/test_storm_photo_cascade.py::test_a_sure_first_look_needs_no_second.*
- [x] Given the second look times out twice, then the photo goes to a person, and a rerun makes
      neither call again. *Built: tests/test_storm_photo_cascade.py::test_a_failed_second_look_sends_the_photo_to_a_person_and_is_not_repeated.*

## No case

- No key, model switched off or budget used up: no call is made, every photo that passes the code
  checks goes to a person, and every code check still runs.

## Failure case

- The model times out twice: the photo goes to a person, the job finishes, and the claim is not
  marked complete on that photo's strength.

## Answered

- Nadia, 29 Dec 1:06 PM: her T28 check stays closed if only the masked copy goes and nothing rides
  along with it. Her check on the photo-to-model step stays open until the three rules above are
  in the ticket with a test. They are now.

- Bea, 28 Dec 4:07 PM: the gateway takes photos; check each masked photo against what the customer
  told us, anything unclear to a person, keep the second person checking what gets hidden, and
  tell Nadia before the first photo goes out.
- Frank, 28 Dec: "looks older than the storm" (RB-7804's heavy mold, P08 and P09) is shown to the
  adjuster as a fact or a note, never as a mark on the customer.
- Frank, 28 Dec: the write-up says plainly which photos were judged by code, by the model, or went
  to a person.

## Open

- Photos are stand-ins from other seasons. A photo's season is never used as evidence; no label
  asks for it.
