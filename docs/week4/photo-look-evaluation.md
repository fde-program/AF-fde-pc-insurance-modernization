# Photo look evaluation (T30)

Run 2026-12-29 with `claude-haiku-5-5` (live).
Tokens in/out: 8013/416; cost $0.00101 at claude-haiku-5-5 list prices.

| Label | Right |
| --- | --- |
| `long_standing_signs=no` | 100% |
| `long_standing_signs=yes` | 100% |
| `stories=one` | 100% |
| `view=shows_other_damage` | 100% |
| `view=shows_part_no_damage` | 100% |
| `view=shows_reported_damage` | 100% |
| `view=too_dark_or_blurred` | 100% |
| `wall=brick` | 100% |
| `wall=siding` | 100% |

Where each photo ended up: code 1, first model 5, person 2, second model 1.
Second look `claude-sonnet-5-6`: tokens in/out 3084/517; cost $0.01134.

Views not trusted on Haiku alone (under 90%, or fewer than 10 hand-labelled photos; they get the
second look): all of them, since no label was checked on 10 photos yet (trust file rebuilt from
this run's scores on 29 Dec after the Codex review).

## What this run shows, and what it doesn't (29 Dec)

- The route works end to end: masked photos as base64 through the FDE gateway's Anthropic route,
  Haiku 5.5 first, Sonnet 5.6 for the photos Haiku wasn't sure of.
- Of 9 hand-labelled photos: code settled 1 (P24, too dark), Haiku 5, Sonnet 1, and 2 went to a
  person because both models were unsure. Haiku got every label we wrote down right.
- Per look: Haiku about 1,000 tokens in and 50 out (about $0.00013); Sonnet about 1,000 in and
  170 out (about $0.004 at the assumed Sonnet price). The whole run cost about $0.012.
- Nine photos is a small set: each label was checked on one to three photos, so "100%" here is
  not a measured accuracy. Charles's class figure is about 9 in 10 for Haiku. Before anyone
  relies on it, the other photos of the first 12 claims are labelled by hand and the run is
  repeated; in a trial, the adjuster's own calls are the measure.
