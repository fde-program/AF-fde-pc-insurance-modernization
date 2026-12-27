# T30: Does the photo show the reported damage? One call per photo

## User story

As an adjuster, I want each storm photo sorted before I open the file (shows the damage, shows
something else, shows nothing useful, too dark), so that I only chase the photos that need it.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **2.5 hours**. Steps 7 and 8 in the
[step list](../week4/step-list.md).

## What changes

- First, plain code: a photo whose average brightness is under a cutoff (set on our labelled
  photos) is `too_dark_or_blurred` with no call. RB-7811's P24 should be caught here.
- Then one structured-output call per new masked photo that's left, on the cheap model (Nova Lite on Bedrock, as in
  Week 3). The model is given the masked photo bytes and the reported part label (for example
  "siding"), nothing else: no narrative, no name, no address, no paper text.
- Fixed answers only:
  - `view`: `shows_reported_damage`, `shows_part_no_damage`, `shows_other_damage`,
    `nothing_useful`, `too_dark_or_blurred`, `unclear`
  - `long_standing_signs`: `yes`, `no`, `unclear` (mold, weathered wood, old stains)
  - `stories`: `one`, `two_or_more`, `unclear`; `wall`: `siding`, `brick`, `other`, `unclear`
- A photo the cheap model calls `unclear` gets one call to the stronger model. Still `unclear`
  goes to a person. No third call.
- Which answers we trust is set by testing on photos we labelled by hand, not by the model's own
  confidence. A label the cheap model gets right on fewer than 9 in 10 of the known photos always
  gets the second look.
- Results are stored by masked SHA-256. A rerun, a reply or a return job never pays twice for the
  same photo.
- Retry only on slow, throttled or 5xx (2 tries). The call changes nothing outside.

## Known answers (from the photos we looked at, 27 Dec)

| Photo | Claim and reported part | Expected |
| --- | --- | --- |
| STORM-11-P24 | RB-7811, siding | `too_dark_or_blurred` |
| STORM-11-P25 | RB-7811, siding | `shows_reported_damage` |
| STORM-11-P26 | RB-7811, siding | `shows_other_damage` (water on an inside floor) |
| STORM-01-P02 | RB-7801, roof (attic leak) | `shows_part_no_damage` |
| STORM-02-P04 | RB-7802, fence | `shows_reported_damage` |
| STORM-04-P08, P09 | RB-7804, inside wall | `long_standing_signs: yes` (heavy mold) |
| STORM-07-P15 | RB-7807, window | `stories: one`, `wall: siding` |
| STORM-12-P27 | RB-7812, porch roof | `shows_reported_damage`, `wall: brick` |

The developer labels the other photos of the first 12 claims the same way and the tester checks
them before the cutoff is set. The labels are ours, written down before any model run.

## Done when

- [ ] Given the known-answer set and a fake model that returns those answers, when RB-7811 runs,
      then P24 is labelled `too_dark_or_blurred` by the brightness check with no call, and
      `steps_ran` shows `photo_look` for P25 and P26 only and `second_look` zero times.
- [ ] Given a fake cheap model that answers `unclear` for P26, when RB-7811 runs, then
      `steps_ran` shows `second_look` once, for P26 only.
- [ ] Given the second look also answers `unclear`, then the report has a "needs a person" finding
      for P26 and no third call is made (test counts calls).
- [ ] Given P25 already looked at, when RB-7811's reply job runs, then no model call is made for
      P25 (cache by masked hash; test counts calls).
- [ ] Given a model reply outside the fixed labels, or with extra text, then it is discarded, the
      photo is "not looked at by the AI", and nothing from the reply reaches the report.
- [ ] Given the prompt sent, then it holds the masked bytes and the part label only (test inspects
      the fake model's input: no submission id text, no narrative, no paper body).
- [ ] An evaluation script runs the known-answer set against the real model once, by hand, with
      the cost printed, and the result is written to `docs/week4/photo-look-evaluation.md`.

## No case

- No key, model switched off or budget used up: no call is made, each photo is "not looked at by
  the AI; the adjuster looks", and every code check still runs.

## Failure case

- The model times out twice: the photo is "not looked at by the AI", the job finishes, and the
  claim is not marked complete on that photo's strength.

## Open

- Q for Frank: is a one-day-old photo with heavy mold (RB-7804) something he wants flagged as
  "looks older than the storm", or only shown? Working assumption: shown as a fact, not a fraud
  flag.
- Photos are stand-ins from other seasons. A photo's season is never used as evidence; no label
  asks for it.
