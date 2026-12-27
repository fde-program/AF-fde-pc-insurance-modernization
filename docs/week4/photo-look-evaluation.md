# Photo look evaluation (T30)

Run 2026-12-27 with `known-answers (dry run)` (dry run: no model called).
Tokens in/out: 0/0; cost $0.00000 at Nova Lite list prices ($0.06 / $0.24 per million).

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

Views under the 90% cutoff (treated as unclear): none.

A dry run only checks the scoring. The cutoff is set from a live run; until then
`app/storm_pipeline/photo_trust.json` is absent and no label is marked untrusted.
