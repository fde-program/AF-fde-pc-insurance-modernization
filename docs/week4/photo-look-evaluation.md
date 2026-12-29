# Photo look evaluation (T30)

Run 2026-12-29 with `known-answers (dry run)` (dry run: no model called).
Tokens in/out: 0/0; cost none (no model called) at known-answers (dry run) list prices.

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

Where each photo ended up: code 1, first model 5, person 3.

Views under the 90% cutoff (treated as unclear): none in this dry run (the hand labels score themselves; not used).

A dry run only checks the scoring. The cutoff is not yet set on known answers: it
is set from a live run. Until then `app/storm_pipeline/photo_trust.json` is absent
and no label is trusted (fail safe): every photo the model labels goes to a person.
