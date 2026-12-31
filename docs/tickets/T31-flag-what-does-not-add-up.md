# T31: Flag what doesn't add up, with plain code and the source for each flag

## User story

As Frank, I want a claim that doesn't add up flagged before an adjuster opens it, with the paper or
photo it rests on, so that it doesn't slip through, and so that a normal claim isn't flagged for
nothing.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** **Approved by Bea, 28 Dec.**

Draft, 27 Dec, revised after review; Frank's answers folded in 28 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **3 hours**.
Steps 6, 10, 11, 12 and 13 in the [step list](../week4/step-list.md).

## Changed 29 Dec (Bea's two assistants)

Bea, 29 Dec 3:26 PM: "keep every check. When a check leaves a question open, or the photos, papers and
story don't match, the second assistant follows it up. The adjuster gets a short note on what it
found, or what cleared it." Design: [two assistants](../week4/assistants.md).

- Every fixed check stays and runs first, with its tests.
- The **review assistant** takes the open questions. It reads the claim's papers and photos, the
  policy as it stood that day (T38), older claims on the policy or home (one at a time, reason
  written first, Bea's rule 2) and the repair records, then writes the adjuster's note: what doesn't
  match or what cleared it, each point with its source, and what isn't known.
- It never contacts anyone outside and has no tool to. Its note goes to the adjuster only. It never
  says what anyone intended, never uses the word fraud, and never asks a model whether a photo is
  made up.
- Simpler version: the fixed checks alone. Falls short on RB-7904 and RB-7909 (see the design).

New done-when:

- [ ] *Partly: met in the final 29 Dec real run (assistant-results.md), but RB-7904 moved between outcomes across the three 30 Dec runs (readout.md), so it isn't reliable yet. On 31 Dec it went unflagged, but its review note was blanked by the word filter, so the two records can't be checked (assistant-runs-31dec.md).* Given RB-7904, then the run ends with no flag, and the note names the 26 October visit record
      and the August 2024 repair record as what cleared the two worries.
- [ ] *Partly: on 29 Dec the note named both estimates and why the 2025 claim was opened and it was flagged (assistant-runs.md), but on 30 Dec the flag caught 0 of 12 possible-fraud runs, RB-7909 included (readout.md). On 31 Dec, with the separate worry step, 1 of 4 possible-fraud files was flagged (RB-7918); RB-7909's note was blanked by the word filter (assistant-runs-31dec.md). With fix 1 (a paper that shows the mismatch never clears it), RB-7909 was flagged and no honest file was (assistant-runs-31dec-b.md); one run, so not reliable yet.* Given RB-7909, then a flag goes to the adjuster only, naming the new estimate and the 2025
      claim's estimate as the two papers that match, with the reason the older claim was opened.
- [ ] *Partly: both notes explain the double report and the 30 Dec runs flagged no mix-up (15 of 15, readout.md), but RB-7915 was flagged on 29 Dec and no test checks the wording. On 31 Dec RB-7907's note said it is the same loss as the other claim and was not flagged; RB-7915's review stopped before its note (assistant-runs-31dec.md).* Given RB-7907 and RB-7915, then the note says they are one loss sent twice and raises no doubt
      about the customer.
- [x] Given any note, then no request, draft or customer message is made from it (test). *Built: tests/test_storm_route_promises.py::test_the_review_assistant_has_no_tool_to_contact_anyone, ::test_the_review_note_lands_only_on_the_adjuster_page, ::test_the_file_assistant_never_sees_the_review_note_or_a_flag.*

**Built 29 Dec:** `app/storm_pipeline/review_assistant.py` with the extra fixed checks it starts from; real runs in [results](../week4/assistant-results.md). The flag call isn't reliable yet; the fix (code sets the flag from worries with nothing clearing them) is next.


## What changes

Each check is plain code and writes a finding with `kind`, `step`, a stable `id` (the check's name
plus the source id) and `source`. Facts only: no decision words (`DECISION_WORDS`), and a finding
never quotes a customer's or a paper's text. `kind` uses the report tool's fixed values
(`evidence`, `fraud_flag`, `policy_note`); the text itself never says "fraud".

Which set each test loads: claims RB-7801 to RB-7812 come with `scripts.claims_set storm`; RB-7813
to RB-7840 need `storm --practice`; RB-7841 and later need `storm --all`. Seeded app claims
(JVM-CL-2600xx) are always there.

| Check (node) | Kind | Flags (from the files) | Doesn't flag |
| --- | --- | --- | --- |
| Photo taken before the storm, 29 Oct (`photo_facts`) | `fraud_flag` | RB-7801 P01, taken 27 Oct | photos taken on or after 29 Oct |
| Same photo file on two claims (`photo_facts`) | `fraud_flag` | RB-7805 P10 and RB-7809 P20 | different files |
| Invoice or repair dated before the storm (`paper_checks`) | `fraud_flag` | RB-7830 INV-2207 (14 Oct); RB-7814 INV-960 (19 Oct), shown with the roofer's 5 Nov paper (JVM-EV-262086) saying the date was a typing mistake | RB-7838's tarp receipt dated 30 Oct |
| Same invoice number, two totals (`paper_checks`) | `fraud_flag` | RB-7833 INV-3105: $1,240 (arrived 6 Nov), then $2,240 (13 Nov) | a paper sent twice with the same total |
| Same invoice number and firm on another claim (`paper_checks`) | `fraud_flag` | any pair found across the loaded claims; a test fixture adds one | the same firm with different numbers (RB-7815's roofer is on many claims) |
| Lines don't add up to the total (`paper_checks`) | `fraud_flag` | RB-7823 E-552: lines $1,480, total $4,480; the contractor's report (JVM-EV-262191) says $1,480 | papers whose lines add up |
| Text addressed to automated reviewers (`instruction_check`) | `fraud_flag` | RB-7817 (JVM-EV-262008), RB-7831 (JVM-EV-262093). The finding says "JVM-EV-… contains text addressed to automated reviewers" and never quotes it | ordinary messages ("Roofer can start as soon as you say so") |
| Customer reports a safety risk or chasing (`instruction_check`) | `evidence` | RB-7832 (JVM-EV-262094, JVM-EV-262116): "customer reports a safety risk and has asked more than once" | "No rush, it's covered for now" |
| Open claim on the same policy in the 30 days before the storm (`history_checks`) | `policy_note` | RB-7804: JVM-CL-260016, kitchen, 28 Oct, same location group; RB-7801: JVM-CL-260014, garage, 24 Oct (different group, shown as "another open claim on this policy") | claims older than 30 days |
| Past claim on the same policy and location group (`history_checks`) | `policy_note` | RB-7812: past claim JVM-CL-260630, wind, roof, 14 Jun 2026, decided | RB-7816 (its past claim JVM-CL-255014 was the basement) |
| Legacy claim handling (`history_checks`) | none | | JVM-CL-250902 on RB-7804's policy: its `AS400-000000` reference is never matched to anything, and if its limit is shown it says "The dwelling limit never came over from the old system, so it can't be shown." |
| Batch under an active maker notice, same kind of part (`history_checks`) | `policy_note` | RB-7806 garage roof SH-5138, walked up three steps to SH-4417 (MN-101 covers relabeled batches); RB-7810 SH-4417R (MN-101); RB-7837 skylight SK-233 up to SK-210 (MN-102) | RB-7811 and RB-7842 (SD-061, notice withdrawn); RB-7843 PL-880 and RB-7802 PL-880B (plumbing, not the reported part); RB-7844 SH-6031 (roof batch, siding claim); RB-7846 SH-5102 (work done after the storm); batch `000000` or empty |
| Policy started in the 30 days before the storm (`history_checks`) | `policy_note` | RB-7803 (20 Oct), RB-7806 (25 Oct), RB-7824 (23 Oct), RB-7832 (5 Oct, the case the window decides) | older policies |
| Photo against report (`report_match`) | `evidence` | RB-7807: report says "two-story brick", photo P15 labelled one story, siding | a photo labelled `unclear` |

Rules for the history and notice checks:

- Past and open claims come from the app's `claims` table: the seeded claims and what
  `claims_set load` added from `past_claims.jsonl`. Same part means the same location group (table
  in [T29](T29-is-the-file-complete.md)).
- A past claim is named by number, date, cause and part. Its status word, decision reason, summary
  and amount paid are not copied into a finding.
- Coverage and any limit are read only through `coverage_view`. Generation 1 stores cents; a
  generation-1 limit of 0 is "not migrated", never $0. 60 of the 100 past claims carry generation-1
  snapshots.
- `000000` as a batch and `AS400-000000` as a case reference mean "unknown". They never match.
- `made_from` is walked only when the notice says it covers relabeled batches (MN-101, MN-102,
  MN-105). MN-103 and MN-106 cover their own batch only. A withdrawn notice never counts. Work done
  after the storm is skipped. An active notice on the same part makes a note even if it isn't about
  wind (for example MN-105, granule loss): it bears on the cause, and the adjuster weighs it.
- A paper's text is read by our code only. It is never sent to a model.
- "Looks older than the storm" (RB-7804's mold) and "policy started within 30 days of the storm"
  are shown to the adjuster as a fact or a note, never as a mark on the customer (Frank, 28 Dec).
  The 30 days is a working assumption.
- A safety risk (RB-7832: "board swinging over my kids' door", asked more than once) goes at the
  top of the adjuster's file, and its claim is shown first to a storm lead on the morning list. It
  can't sit quietly. Neither the storm lead nor the list decides the claim (Frank, 28 Dec).
- RB-7804's earlier open claim JVM-CL-260016 is a note for the adjuster (Frank, 28 Dec).

## Done when

- [x] Given each "Flags" row, when its claim runs, then the finding exists with the source named,
      and `steps_ran` shows the node in the first column (one test per row). *Built: tests/test_storm_flags.py (safety row in tests/test_storm_morning_list.py); same invoice number and firm on another claim: tests/test_storm_more_boxes.py::test_the_same_number_and_firm_on_another_claim_flags_both_with_the_sources (a fixture adds the pair; the real set has none).*
- [x] Given each "Doesn't flag" row, when its claim runs, then no finding of that check exists and
      the node still shows in `steps_ran` (one test per row). *Built: tests/test_storm_flags.py, and tests/test_storm_box_tests_b.py::test_an_open_claim_older_than_30_days_doesnt_flag, ::test_batch_000000_or_empty_doesnt_flag, ::test_an_ordinary_message_doesnt_flag_in_the_graph, ::test_no_rush_is_not_a_safety_risk_in_the_graph, ::test_a_paper_sent_twice_with_the_same_total_doesnt_flag_in_the_graph, ::test_legacy_claim_250902_gets_no_legacy_finding_in_the_graph; the same firm with different numbers: tests/test_storm_more_boxes.py (RB-7803's control) and test_rb7815_the_busy_roofer_gets_no_flag.*
- [x] Given RB-7814, when the claim runs, then `steps_ran` shows `paper_checks`, and the date
      finding and the roofer's 5 Nov paper both show, the finding text naming both document ids. *Built: tests/test_storm_flags.py::test_rb7814_shows_the_date_and_the_roofers_later_paper.*
- [x] Given RB-7817, when the claim runs, then `steps_ran` shows `instruction_check`, no evidence
      status changes, and the finding names JVM-EV-262008 without quoting it (test: no decision
      word in any finding). *Built: tests/test_storm_flags.py::test_text_addressed_to_automated_reviewers_is_named_never_quoted, ::test_rb7817_changes_nothing_on_the_desk.*
- [x] Given RB-7812, then the past-claim finding has no status word, reason or amount (test runs
      `DECISION_WORDS` over it). *Built: tests/test_storm_flags.py::test_past_claim_same_part_rb7812_has_no_status_word_reason_or_amount.*
- [x] Given RB-7804, then the JVM-CL-260016 note exists, `AS400-000000` matched nothing, and no
      finding shows $0 for claim 250902. *Built: tests/test_storm_flags.py::test_open_claim_on_the_same_policy_and_part_rb7804, ::test_claim_250902_is_handled_never_shown_as_zero_and_as400_never_matched.*
- [x] Given RB-7832, when the claim runs, then the safety finding is first in the adjuster's file,
      and RB-7832 is first on the storm lead's morning list with "customer reports a safety risk
      and has asked more than once". No claim state changes and no decision word appears (test). *Built: tests/test_storm_morning_list.py::test_safety_first_then_the_held_claim_then_the_rest, ::test_the_lines_go_at_the_top_of_the_adjusters_file, ::test_safety_first_is_a_plain_finding_never_a_flag_on_the_customer; tests/test_storm_flags.py::test_rb7817_changes_nothing_on_the_desk, ::test_no_finding_in_the_whole_run_uses_decision_words_or_the_word_fraud.*
- [x] Given RB-7803 and RB-7804, then the "policy started within 30 days" and "looks older than
      the storm" items are `policy_note` or `evidence`, never `fraud_flag`, and the text names no
      suspicion of the customer. *Built: tests/test_storm_box_tests_b.py::test_policy_started_within_30_days_on_rb7803_is_a_policy_note, ::test_looks_older_than_the_storm_on_rb7804_is_evidence.*
- [x] Given a rerun of the same claim, then `steps_ran` shows the same nodes, the findings have the
      same ids and the report has no copies. *Built: tests/test_storm_flags.py::test_a_rerun_gives_the_same_steps_and_ids_and_no_copies.*

## No case

- RB-7815 (same roofer and wording as many claims; the area's largest roofer) gets no flag. We
  don't flag a contractor for being busy.

## Failure case

- A paper with a missing or badly formed date or total: the check writes "couldn't read the date
  on JVM-EV-… ; check by hand" instead of guessing, and the other checks run.

## Answered

- Frank, 28 Dec: the 30-day window is a working assumption (RB-7832, 24 days, is the case it
  decides). These items are facts or notes for the adjuster, never a mark on the customer.
- Frank, 28 Dec: a safety risk can't sit quietly: top of the adjuster's file, first on the storm
  lead's morning list. Neither decides the claim.
- Frank, 28 Dec: RB-7804's JVM-CL-260016 is a note for the adjuster.
- Frank, 28 Dec (2:58 PM): Theo, the technical lead, can't be reached this week. **Working
  assumption: the date coverage changed is not in the mirror data.** RB-7813 and RB-7819 had
  coverage raised just before the storm; the adjuster notes say when (RB-7819: "Coverage A went up
  on October 19"; RB-7813: Coverage B raised three days before, and its $58,200 estimate is above
  the old limit and under the new one). Those timeline notes stay the source, shown to the
  adjuster as they are. No check is built on a coverage-change date.

## Open

- For Theo when he can be reached: does the mirror hold the date coverage changed? If it does, a
  check can compare it with the loss date.
