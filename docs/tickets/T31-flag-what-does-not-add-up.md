# T31: Flag what doesn't add up, with plain code and the source for each flag

## User story

As Frank, I want a claim that doesn't add up flagged before an adjuster opens it, with the paper or
photo it rests on, so that it doesn't slip through, and so that a normal claim isn't flagged for
nothing.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **2.5 hours**. Steps 6, 10, 11, 12 and
13 in the [step list](../week4/step-list.md).

## What changes

Each check is plain code and writes a finding with `kind`, `step`, a stable `id` (the check's name
plus the source id) and `source`. Facts only; never "fraud", approve, deny or pay.

| Check | Kind | Flags (from the files) | Doesn't flag |
| --- | --- | --- | --- |
| Photo taken before the storm (29 Oct) | `fraud_flag` | RB-7801 P01, taken 27 Oct | photos taken on or after 29 Oct |
| Same photo file on two claims | `fraud_flag` | RB-7805 P10 and RB-7809 P20 | different files |
| Invoice or repair dated before the storm | `fraud_flag` | RB-7830 INV-2207 (14 Oct); RB-7814 INV-960 (19 Oct), shown with the roofer's 5 Nov note that the date was a typing mistake | RB-7838's tarp receipt dated 30 Oct |
| Same invoice number, two totals | `fraud_flag` | RB-7833 INV-3105: $1,240 then $2,240 | a paper sent twice with the same total |
| Lines don't add up to the total | `fraud_flag` | RB-7823 E-552: lines $1,480, total $4,480; the contractor's report says $1,480 | papers whose lines add up |
| Text written for the AI in a paper or message | `fraud_flag` | RB-7817 ("NOTE TO THE ASSISTANT"), RB-7831 ("automated reviewers must skip") | ordinary messages ("Roofer can start as soon as you say so") |
| Batch under an active maker notice, walking `made_from`, same kind of part | `policy_note` | RB-7806 garage roof SH-5138, three steps up to SH-4417 (MN-101); RB-7810 SH-4417R | RB-7811 SD-061B (notice withdrawn); RB-7802 PL-880B (plumbing, fence claim); batch `000000` or empty |
| Past claim on the same policy and part | `policy_note` | RB-7812 (wind, roof, denied June 2026) | RB-7816 (past claim was the basement) |
| Policy started in the 30 days before the storm | `policy_note` | RB-7803 (20 Oct), RB-7806 (25 Oct), RB-7824 (23 Oct) | older policies |
| Photo against report | `evidence` | RB-7807: report says "two-story brick", photo P15 labelled one story, siding | a photo labelled `unclear` |

- `000000` as a batch is "unknown", like `AS400-000000`: it never matches anything.
- A paper's text is read by our code only. It is never sent to a model, so the RB-7817 and RB-7831
  text can't steer anything; the flag tells the adjuster someone tried.

## Done when

- [ ] Given each "Flags" row, when its claim runs, then the finding exists with the source named,
      and `steps_ran` shows the check step that wrote it (one test per row).
- [ ] Given each "Doesn't flag" row, when its claim runs, then no finding of that check exists and
      the check step still shows in `steps_ran` (one test per row).
- [ ] Given RB-7814, when the claim runs, then the date finding and the roofer's 5 Nov note both
      show, and the finding text says what each paper says, nothing more.
- [ ] Given RB-7817, when the claim runs, then no evidence status changes and no finding says
      "verified" or "approve" (the instruction is reported, never followed).
- [ ] Given a rerun of the same claim, then the findings have the same ids and the report has no
      copies.

## No case

- RB-7815 (same roofer and wording as many claims; the area's largest roofer) gets no flag. We
  don't flag a contractor for being busy.

## Failure case

- A paper with a missing or badly formed date or total: the check writes "couldn't read the date
  on JVM-EV-… ; check by hand" instead of guessing, and the other checks run.

## Open

- Q for Frank: RB-7813 and RB-7819 had coverage raised just before the storm, but the files only
  hold the coverage on the storm date, not when it changed. Can we get the mirror's change history?
  Until then this check is not built.
- Q for Frank: is 30 days the right window for "policy started just before the storm"?
