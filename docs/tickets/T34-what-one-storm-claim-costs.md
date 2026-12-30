# T34: What one storm claim costs, photos and reruns included

## User story

As the finance partner, I want to see what one storm claim costs, photos and reruns included, and
which claims code handles and which go to a person, so that I can budget the next storm.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** Draft, 27 Dec. Sent back by Bea 28 Dec 12:42: "bring it in line with T30". Approved by Bea 28 Dec
with no photos going to a model. Photo counts and costs updated 29 Dec after Bea's T30 correction
(photos now go to the model; Bea: "T34 and T36 stay approved, just update their photo counts and
costs to match"). Estimate: **1 hour**.

## Changed 29 Dec (Bea's two assistants)

Bea, 29 Dec 3:26 PM: "I can see what each assistant is for and what it costs a claim." Design: [two assistants](../week4/assistants.md).

- The cost page splits each claim's cost four ways: Haiku photo looks, Sonnet second looks, the file
  assistant and the review assistant, each with its calls, tokens and look-ups.
- Measured, not estimated: one claim first (RB-7903), then one add-on folder, then the first 12
  storm claims. The pack's own estimate is about one cent a claim for both assistants on Haiku; we
  report what we measure next to it.
- The three numbers for the readout: files settled by the fixed checks alone, files the assistants
  finished, and files left for a person to think through.

**Measured 29 Dec:** the four-way split is on the [cost page](../week4/storm-cost.md): $0.126 for all 26 add-on files on Haiku (file assistant $0.034, review assistant $0.092; no photo or Sonnet calls on these files yet).


## What changes

- A plain-code cost report, `scripts/storm_cost.py`, that reads the runner's per-claim spend and
  our photo results. Per claim: model calls, tokens in and out, dollars, photos checked, reruns
  (reply, paper and return jobs), retries, and who judged each photo: code, the model or a person
  (as in T30). The storm total for the claims run is at the bottom.
- Photos that fail a code check (too dark, blurry, too small, same picture) cost nothing. Each
  photo that passes gets one model look on Claude Haiku 5.5 (T30), and a photo Haiku isn't sure
  of gets one second look on Claude Sonnet 5.6. Each call is priced by the model that made it. A
  photo already looked at is not paid for again (cache by masked hash).
- Each claim shows how many photos each model settled and how many went to a person, so finance
  can see what the second look buys.
- Each claim is sorted as "judged by code and the model" (every photo was settled by a code check
  or a trusted model label) or "went to a person" (at least one photo went to the adjuster as
  "not looked at by the AI; the adjuster looks").
- Written to `docs/week4/storm-cost.md` with the date used, the model name and its price, and
  whether the figures were measured or estimated.

## Expected figures (estimate until the real run)

- A photo look is about 1,300 tokens in (the shrunk photo plus the fixed question) and about 40
  out. At Haiku 5.5's price ($0.10 per million in, $0.50 per million out) that is about $0.00015
  a photo.
- The first 12 claims have 28 photos. Minus the ones code settles, the replay costs about 2
  cents at most with second looks (28 Haiku looks about $0.004, plus Sonnet for the unsure).
- A second look on Sonnet 5.6 is about $0.003, assuming Sonnet 5.5's price ($2 per million in,
  $10 out) until the gateway lists Sonnet 5.6's; the lesson warns twelve items on Sonnet can use a
  whole $1 day, so the real run's measured figure replaces this. If 1 photo in 5
  needs it, a photo averages about $0.00075.
- The 40 claims with photos have 83 photos, about 2 each: about $0.0015 a claim with second
  looks, $0.0003 without.
- The whole storm (100 claims, 83 photos, plus about one rerun in five): about $0.08 with
  second looks, under two cents without.
- Time against cost (ballpark from Charles's class, 29 Dec, labelled as such): at 1,000 claims a
  week, Haiku alone leaves about 200 for adjusters, with Sonnet about 100. The second look costs
  cents a week against about 100 fewer files for an adjuster to open.
- Worst case per claim, at the 20,000-token cap: about $0.01 (all of it as output, the dearest
  case). For 100 claims all at the cap: about $1.00. That cap is what finance budgets against.
- The one real run of the known-answer photos (T30's evaluation, by hand, within the day's
  budget) replaces these estimates with measured figures.

## Measured (29 Dec, the real run on 9 hand-labelled photos)

- Haiku 5.5: about 1,000 tokens in and 50 out a photo, about $0.00013.
- Sonnet 5.6 (second look): about 1,000 in and 170 out, about $0.004 at the assumed price.
- Of 9 photos: code 1, Haiku 5, Sonnet 1, a person 2. Whole run: about $0.012
  ([evaluation](../week4/photo-look-evaluation.md)).
- Until each label is checked on at least 10 hand-labelled photos, no Haiku label is trusted
  alone, so every photo Haiku labels also gets Sonnet's look: about $0.004 a photo, about $0.11
  for the first 12 claims and about $0.40 for the storm. Once labels are trusted, the 1-in-5
  figures above apply.

## Done when

- [ ] *Partly: the 12-claim stand-in run in docs/week4/storm-cost.md gives per-claim calls and a storm total, and test_a_claims_total_is_the_sum_of_its_calls_reruns_and_retries_included checks the sums, but that run is priced as Nova Lite, not Haiku 5.5, and no test checks all 12.* Given a replay of the 12 claims with a stand-in model that reports token counts, when the
      report runs, then each claim's photo calls and dollars match the stand-in's counts at Haiku
      5.5's price, and the storm total is the sum of the claims.
- [ ] *Partly: test_rb7811_dark_photo_by_code_then_two_calls_with_the_known_answers proves P24 has no call and P25 and P26 one each, but the cost report has no per-photo rows saying who judged each photo.* Given RB-7811 (P24 "too dark" by code with no call; P25 and P26 one model look each), then
      P24 shows $0, P25 and P26 each show one call, and each photo row says who judged it: code,
      the model or a person.
- [ ] *Partly: test_cheap_model_only_versus_sent_to_a_person lists the claim as "sent to a person" and test_unclear_goes_to_a_person_with_no_second_call shows its one call, but no test checks that call in the cost report.* Given a photo the model answers `unclear`, then its claim is listed as "went to a person",
      and its one call is still counted.
- [x] Given a photo sent to the second look, then both calls are counted, each at its own
      model's price (Haiku 5.5 and Sonnet 5.6). *Built: test_an_unsure_first_look_is_settled_by_the_second (two rows, each with its model), test_cost_rows_are_priced_by_the_model_that_made_them.*
- [x] Given a claim with no photos, then it shows 0 calls and $0. *Built: test_a_claim_with_no_photos_shows_zero_calls_and_zero_dollars.*
- [x] Given a reply job on a claim whose photos were already looked at, then no new photo call is
      counted. *Built: test_a_text_only_reply_reruns_the_code_checks_with_no_call, test_a_reply_during_the_first_job_runs_after_it_and_looks_at_p25_only.*
- [x] Given each claim's total, then it equals the sum of its rows, reruns and retries included. *Built: test_a_claims_total_is_the_sum_of_its_calls_reruns_and_retries_included.*
- [x] Given the report, then it lists submission ids and numbers only: no name, address or
      narrative. *Built: test_the_report_has_ids_and_numbers_only_and_the_storm_totals.*

## No case

- With the model off (no key, switched off or budget used up), the report shows every claim at $0
  for photos, says no photo was sent to a model, and lists the photos that passed the code checks
  as "went to a person".

## Failure case

- A call with no token count (a reply that doesn't report usage) is counted as "unknown", shown as
  such, and never as $0.

## Open

- The second look on Sonnet came from Charles's class (29 Dec). Q for Frank and finance: is about
  $0.003 a second look worth about half the photos that would otherwise wait for an adjuster?
