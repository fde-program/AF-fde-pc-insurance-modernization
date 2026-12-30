# T28: Only masked photos reach the model; originals stay with the adjuster

## User story

As the security engineer, I want proof that a photo nobody checked, or the unmasked original,
can never reach a model, so that a customer's mail, card or car plate stays with the adjuster.

## Status

**Approved by Bea, 28 Dec.**

Draft, 27 Dec; Frank's answers folded in 28 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **1 hour**. Step 4 in the
[step list](../week4/step-list.md).

## What changes

- The photo gate step uses `storage.agent_photo` only. The model is given `photo.data` (the bytes
  that were checked), never a path or a file opened again.
- The graph state holds photo ids and masked SHA-256 hashes only. Original paths and bytes are
  never in it, and never in a log line.
- A photo with no masked copy goes on a "not checked for private details" list for a person. The
  claim's other checks still run.
- Masks cover only the boxes a person listed. A photo with no box list is refused (Frank, 28 Dec).

## Done when

- [x] Given RB-7812's photo P29 (a bank card, boxed in `masks.json`), when the photo look step
      loads it, then `steps_ran` shows `photo_gate` before `photo_look`, the bytes match the masked
      copy's hash in `agent_inputs.json`, and the box area is black. *Built: `tests/test_storm_photo_gate.py::test_p29_reaches_the_model_only_as_the_masked_copy_with_the_card_black`.*
- [x] Given the original file `fixtures/claims_set/photos/STORM-12-P29.jpg`, when our own loading
      path is called with it, then it is refused (`NotAllowedForAgent`) and no model call is made
      (test counts calls on a fake model). *Built: `tests/test_storm_photo_gate.py::test_the_original_is_refused_and_no_call_is_made`.*
- [x] Given a photo id removed from `masks.json`, when the claim runs, then `steps_ran` shows the
      photo gate ran and the photo look did not run for that photo, and the report lists it as
      "not checked for private details". *Built: `tests/test_storm_photo_gate.py::test_a_photo_with_no_mask_entry_skips_the_look_and_is_listed_for_a_person`.*
- [x] Given a full run, when the final state is saved, then no value in it is a path under
      `fixtures/claims_set/photos/` (test walks the checkpoint). *Built: `tests/test_storm_photo_gate.py::test_no_checkpoint_holds_an_original_path_or_photo_bytes`.*

## No case

- A masked copy changed after masking (one byte flipped) is refused, like an original.

## Failure case

- `.local/storm/masked/` is missing (masking never ran): no photo goes to a model, the claim is
  checked with code only, and the report says the photos weren't masked yet.

## Answered

- Frank, 28 Dec: masks cover only the boxes a person listed; a photo with no list is refused.

## Answered by Nadia (Security), 28 Dec

- Before any photo goes out for real, a second person checks each photo's box list. Nadia: that is
  the minimum, and her check on masked photos is closed on that basis. A photo with no agreed list
  is refused, and the originals stay with the adjuster.
- An automatic check for text and plates would be a good second net, but it doesn't hold this
  week's work (backlog).
- If photos are ever sent to a model, tell Nadia before it ships.

## Open

- Masking only blacks out boxes a person listed. It finds nothing by itself. A detector plus a
  person is backlog (see the [tickets README](README.md)).
