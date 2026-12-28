# T30: Does the photo show the reported damage? Code checks the photo, a person judges the damage

## User story

As an adjuster, I want each storm photo sorted before I open the file (shows the damage, shows
something else, shows nothing useful, too dark), so that I only chase the photos that need it.

## Status

**Approved by Bea, 28 Dec.**

Draft, 27 Dec; revised 28 Dec with Frank's answers and the gateway finding. To Bea for sign-off
Mon 28 Dec. Estimate: **2 hours**. Steps 6 (darkness), 7 and 8 in the
[step list](../week4/step-list.md).

## What changes

**The program's model gateway takes no images (28 Dec). So this week no photo is judged by the
model.** Code checks the photo's quality; a person judges the damage.

- Plain code in `photo_facts`, on the masked copy only: too dark, blurry, too small, or the same
  picture twice on the claim. Each cutoff is set on our labelled photos.
- A photo that fails gets a plain reason ("too dark") and drives a request for a clearer photo
  (T29, T37). RB-7811's STORM-11-P24 is caught as "too dark" and drives the request for "a photo of
  the west wall siding in daylight".
- Every other photo goes to a person with: "the photo is clear enough to read; whether it shows the
  damage is for the adjuster".
- The report and the replay list, for every photo, who judged it: code, the model, or a person.
  This week the answer is code or a person, never the model (Frank, 28 Dec, wants this plain).

**For later, when a gateway route takes images** (built, switched off this week):

- One structured-output call per new masked photo that's left, on the cheap model (Nova Lite on Bedrock, as in
  Week 3). The model is given the masked photo bytes and the reported part label (for example
  "siding"), nothing else: no narrative, no name, no address, no paper text.
- Fixed answers only:
  - `view`: `shows_reported_damage`, `shows_part_no_damage`, `shows_other_damage`,
    `nothing_useful`, `too_dark_or_blurred`, `unclear`
  - `long_standing_signs`: `yes`, `no`, `unclear` (mold, weathered wood, old stains)
  - `stories`: `one`, `two_or_more`, `unclear`; `wall`: `siding`, `brick`, `other`, `unclear`
- A photo the cheap model calls `unclear` goes to a person. No second model this week: a second
  look on a stronger model is backlog until Frank names the model and its price.
- Which answers we trust is set by testing on photos we labelled by hand, not by the model's own
  confidence. A label the cheap model gets right on fewer than 9 in 10 of the known photos is
  treated as `unclear` (sent to a person) until the prompt is fixed.
- Results are stored by masked SHA-256. A rerun, a reply or a return job never pays twice for the
  same photo.
- Retry only on slow, throttled or 5xx (2 tries). The call changes nothing outside, but each
  attempt is spend: it is counted, and the claim's budget is checked again before the retry.

## Known answers (from the photos we looked at, 27 Dec)

This week only the P24 row is checked, by code. The other rows are the model's expected answers
for when a route takes images; until then those photos go to a person.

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

- [ ] Given RB-7811 with all three photos on file (a test fixture; in the replay P25 and P26
      arrive with replies), when the claim runs, then `photo_facts` marks P24 "too dark" by code,
      the missing list asks for the daylight siding photo, P25 and P26 go to a person with "the
      photo is clear enough to read; whether it shows the damage is for the adjuster", and no model
      call is made (test counts calls: 0).
- [ ] Given a blurry photo, a too-small photo and the same picture twice on one claim (test
      fixtures), then each gets its own plain reason, worked out on the masked copy (one test each).
- [ ] Given the report and the replay output, then every photo is listed with who judged it (code,
      model or person), and this week no photo says model.
- [ ] (For later, model switched on in a test) Given a fake model that answers `unclear` for P26, then the report has a "needs a person"
      finding for P26, `steps_ran` shows `photo_look` once for P26, and no second call is made
      (test counts calls).
- [ ] Given P25 already looked at, when RB-7811's reply job runs, then no model call is made for
      P25 (cache by masked hash; test counts calls).
- [ ] Given a model reply outside the fixed labels, or with extra text, then it is discarded, the
      photo is "not looked at by the AI", nothing from the reply reaches the report, and
      `steps_ran` still continues to `complete`.
- [ ] Given the prompt sent, then it holds the masked bytes and the part label only (test inspects
      the fake model's input: no submission id text, no narrative, no paper body).
- [ ] A timeout then a success counts as two calls in the claim's spend.
- [ ] An evaluation script runs the known-answer set against the real model once, by hand, with
      the cost printed, and the result is written to `docs/week4/photo-look-evaluation.md`.

## No case

- No key, model switched off, budget used up, or (this week) a gateway that takes no images: no
  call is made, every photo that passes the code checks goes to a person, and every code check
  still runs.

## Failure case

- The model times out twice: the photo is "not looked at by the AI", the job finishes, and the
  claim is not marked complete on that photo's strength.

## Answered

- Frank, 28 Dec: "looks older than the storm" (RB-7804's heavy mold, P08 and P09) is shown to the
  adjuster as a fact or a note, never as a mark on the customer. This week no model looks, so the
  adjuster sees those photos themselves.
- Frank, 28 Dec: the write-up says plainly which photos got judged (by code) and which went to a
  person.

## Open

- A gateway route that takes images, before any photo is judged by the model.
- Photos are stand-ins from other seasons. A photo's season is never used as evidence; no label
  asks for it.
