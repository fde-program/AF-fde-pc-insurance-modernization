# T29: Is the file complete? Say what's missing and draft the ask

## User story

As an adjuster, I want to see what's still missing on a storm claim, and a draft asking the
customer for it, so that I stop losing the morning chasing photos that don't show the damage.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** **Approved by Bea, 28 Dec.**

Draft, 27 Dec; Frank's answers folded in 28 Dec. To Bea for sign-off Mon 28 Dec. Estimate:
**1.5 hours**. Steps 5, 9 and 14 in the [step list](../week4/step-list.md).

**What "complete" means (Frank, 28 Dec, a working assumption he holds to).** A storm file counts as
complete when it has a usable photo of the reported part **and either a repair estimate or an
invoice**. Either paper is enough; it does not need both. Bea: this is the rule T29 is built and
tested on.

## Changed 29 Dec (Bea's two assistants)

Bea, 29 Dec 3:26 PM: "your completeness rules and sending limits stay. When they can't settle a file,
the first assistant works out what's missing, looks in the file before it asks, and asks the right
person for one named thing." Design: [two assistants](../week4/assistants.md).

- The completeness rules run first, as approved. "Complete" is now Bea's rule 5: a usable photo of
  the reported part **and** an estimate or an invoice.
- When the rules leave something missing, the **file assistant** reads the claim's papers (personal
  details taken out), its saved photo notes, who is on the claim and what was already asked, then
  either says the file is ready, or drafts one request for one named thing to the right person.
- It never sees an older claim, a flag, a review note, a hold reason, coverage amounts or a paper
  marked `desk_may_read: no` (Bea's rule 1).
- Simpler version: the rules alone. Falls short on RB-7905 and RB-7911 (see the design).

New done-when:

- [x] *Changed 30 Dec for Bea's answer: when the adjuster's note and the customer's message disagree about a picture, the file goes to the adjuster, not to the policyholder. Live runs on 30 Dec had drafted a policyholder request 3 of 3 times; code now refuses it. Built: `tests/test_storm_picture_disagreement.py` (the note and the later message are paired, only RB-7911 of the 26 has it, no photo request, no "ready").* Given RB-7911, then nobody is asked, the file goes to the adjuster, and the result names the picture sent as `bathroom.jpg`
      and the customer's message about the green stripe as what shows the back bedroom.
- [x] Given RB-7905, then the policyholder is not asked again, and a question to the partner is
      drafted for the adjuster to send. *Built: 3 of 3 runs on 30 Dec drafted one question to the partner's night crew, for the adjuster, and finished waiting ([results](../week4/assistant-results.md)).*
- [x] Given RB-7923, then no photo is asked for or opened, and the adjuster is told a photo is
      waiting to be cleared.
- [x] Given any add-on claim, then no tool of the file assistant returns an older claim, a flag, a
      `hold_reason` row or a `desk_may_read: no` paper or title (test calls every tool).

**Built 29 Dec:** `app/storm_pipeline/file_assistant.py`, run by `assistants_graph.py` after the fixed checks; real runs in [results](../week4/assistant-results.md). Tests: `tests/test_storm_assistants.py`, `tests/test_storm_addon_views.py`.


## What changes

- The report's loss location becomes a location group, then a part, in plain code. The 29
  location values in the 100 reports are mapped below; anything else is "other" and goes to a
  person. For an outside wall the part comes from words in the report, matched in our code only.

| Location values (from the 100 reports) | Group | Part |
| --- | --- | --- |
| Primary dwelling roof, Rear porch roof | roof | roof |
| Front, Rear, West, East, North, South fence line | fence | fence |
| Front, Rear, West, East, North, South elevation | outside wall | `window` if the report says window or glass; `siding` if siding or panels; `gutters` if gutter, fascia or downspout; otherwise outside wall |
| Attached garage | garage | `garage door` if the report says door; otherwise garage |
| Detached shed, Detached workshop, Detached garage, Detached carport | outbuilding | the outbuilding named |
| Upper hall skylight, Stairwell skylight | skylight | skylight |
| Bathroom, Back bedroom, Upstairs hall, Kitchen, Dining room, Basement, Laundry room, Ground floor, Family room, Den | inside room | `ceiling` if the report says ceiling; otherwise inside room |

- Same-part rule, used by the history checks (T31): two claims are on the same part when their
  location groups match. A seeded claim's location ("Kitchen at insured property") is matched on
  its first words against the same table; no match means "not compared", never a guess.
  So RB-7807 ("Front elevation", "front window") is `window`, and RB-7812 ("Rear porch roof") is
  in the same group as its past "Primary dwelling roof" claim.
- Rules, most important first: no photo of the reported part; only "too dark" photos; neither an
  estimate nor an invoice (one of the two is enough, Frank, 28 Dec); a photo that went to a person
  (see T30).
- A draft request from a fixed template for each missing item, shown on the adjuster's page. T37
  sends it by itself within limits (Dana, 28 Dec); this ticket only makes the draft. The draft step can read only the claim's submission id and the missing
  items, never a flag, a past claim or a hold.

## Done when

- [x] Given RB-7811 with only photo P24 (too dark), when the claim runs, then the missing list's
      first item is "a photo of the west wall siding in daylight", and `steps_ran` shows
      `reported_part`, `complete` and `request_draft` ran, in that order. *Built: `tests/test_storm_complete.py::test_rb7811_with_only_the_dark_photo_asks_for_the_siding_in_daylight_first`.*
- [x] Given RB-7811 after the reply brings P25 (siding torn off), when the reply job runs, then
      `steps_ran` shows `photo_look` for P25 and then `complete` and `request_draft`, "photo of the
      siding" is no longer missing, and the earlier draft is marked withdrawn. *Built: `tests/test_storm_complete.py::test_after_p25_arrives_the_siding_photo_is_no_longer_missing_and_the_draft_is_withdrawn`.*
- [x] Given RB-7802 (fence, P04 shows fence sections down, estimate PC-204 on file), when the claim
      runs, then `steps_ran` shows `complete` and `request_draft` ran, nothing is missing, and no draft
      is made. *Built: `tests/test_storm_complete.py::test_rb7802_has_nothing_missing_and_no_draft`.*
- [x] *Built: test_t29_an_estimate_and_no_invoice_means_no_paper_is_missing, test_t29_an_invoice_and_no_estimate_means_no_paper_is_missing, test_t29_neither_paper_lists_one_item_not_two; the wording matches since 30 Dec (Bea): `tests/test_storm_paper_wording.py`.* Given a claim with an estimate and no invoice, then no paper is missing. Given an invoice and
      no estimate, then no paper is missing. Given neither, then the missing list says "a repair
      estimate or an invoice" (one item, not two). One test each.
- [x] Given each of the 29 location values, then `reported_part` gives the group in the table
      (one table-driven test), and RB-7807 gives `window`. *Built: `tests/test_storm_complete.py::test_every_location_in_the_100_reports_maps_to_its_group`, `test_parts_from_the_table`.*
- [x] Given the draft step, when a test inspects what it was given, then it holds only the
      submission id and missing items: no finding, no past claim, no hold reason (test fails if
      any other key is present). *Built: `tests/test_storm_complete.py::test_the_draft_step_sees_only_the_submission_id_and_the_missing_items`.*
- [x] Given the no-model path, when RB-7811 runs, then the missing list says "photos not looked at
      by the AI; the adjuster looks" instead of guessing, and `steps_ran` shows `photo_look` with
      no model call (test counts calls). *Built: `tests/test_storm_complete.py::test_the_no_model_path_says_not_looked_at_instead_of_guessing`.*

## No case

- A decided claim gets no missing list and no draft.

## Failure case

- A loss location we've never seen ("Pool house") maps to "other": `steps_ran` shows
  `reported_part` then `limits` sending it to a person, and the report says "part not recognised;
  check by hand". No guess.

## Answered

- Frank, 28 Dec: a storm file is complete with either an estimate or an invoice. A working
  assumption he holds to; written into the rules and tests above.
