# Week 4 readout: the storm night, with Bea's two assistants

Status: 31 Dec 2026 (three more real runs of all 26 files: the worry step, fix 1, fix 2), for Bea Lindqvist (claims intake), Dana Whitfield and Frank. Code on PR #93.
Measured on the add-on pack v1.2 (26 claims in 7 folders) with Claude Haiku 5.5 through the FDE
gateway. Every number below comes from a run named in [assistant-runs.md](assistant-runs.md),
[assistant-runs-31dec.md](assistant-runs-31dec.md) (and its -b and -c runs) or
[assistant-results.md](assistant-results.md);
estimates say so.

## For Bea, Dana and Frank (outcome)

**Misses first.**

1. **The review assistant's flag misses every file that matters.** Three runs of all 26 files on
   30 Dec with the flag set by code (29 Dec change): the four files in "possible fraud" were
   flagged 0 times out of 12. The mix-ups and the "looks wrong but fine" files were rightly not
   flagged, 15 of 15. The notes have the facts (RB-7909: "matches line for line the estimate on
   the 2025 windstorm claim"; RB-7916: one window fitted, two billed), but the assistant leaves its
   list of worries empty, so code has nothing to flag from.
   - Tried and taken back: sending a note with no worries back to the assistant. RB-7909 and
     RB-7916 then flagged, but the review stopped before writing its note on 7 of 14 files (token
     budget or no finish), against 0 before. Half the notes lost is worse than a missing flag, so
     the change is not in this PR.
   - Built 30 Dec: the worries are listed in a separate short step that reads only the finished
     note, with a fresh context. Measured 31 Dec, one run of all 26
     ([assistant-runs-31dec.md](assistant-runs-31dec.md)): the four possible-fraud files flagged
     1 time out of 4 (RB-7918); the mix-ups and fine files still not flagged (4 of 4 that wrote a
     note). Better than 0 of 12, not good enough.
   - Why the other three weren't flagged. RB-7916: the step listed the contractor's report (one
     window fitted, two billed) as what *cleared* the worry, when it is what shows it. RB-7909:
     the step left no worry open; its line was also blanked on the page (miss 4), so the
     adjuster couldn't read why. The page filter runs after the step, so it doesn't move the flag.
     RB-7912: the note has the facts (a pipe leak before the storm), but no worry stayed open.
   - Cost of the step: 2 of 16 reviews stopped before writing the note (RB-7908, RB-7915; 0 of 16
     on 30 Dec), and the run cost $0.178 against $0.134 to $0.138.
   - Fix 1, built 31 Dec and in this PR: a paper can't both show and clear a worry, and a clearing
     paper the note cites where it says something doesn't match gets one push-back (the same
     list sent again is accepted, so a paper that really explains it isn't blocked). Measured on
     all 26 ([assistant-runs-31dec-b.md](assistant-runs-31dec-b.md)): possible-fraud files
     flagged 2 of 4 (RB-7909, RB-7912), honest files wrongly flagged 0. RB-7916 still slipped:
     the step wrote "Not cleared." yet named a clearing paper. RB-7918: the step ended in plain
     text (it did on 4 of 16 files), so the flag fell back to the note.
   - Tried and taken back, 31 Dec (fix 2): refuse a "not cleared" reason that names a clearing
     paper, and force the step's one tool call. All four possible-fraud files flagged, but so did
     five honest files (RB-7902 a mix-up, RB-7904 and RB-7906 that look wrong but are fine,
     RB-7905, RB-7922): the step then listed explanations as worries
     ([assistant-runs-31dec-c.md](assistant-runs-31dec-c.md)). A flag on an honest customer is
     worse than a missed one, so fix 2 is not in this PR.
   - Next: the "not cleared" case alone, without forcing the call, measured on all 26 three
     times. Each figure above is one run: a first sign, not a rate.
2. **RB-7911 asked the policyholder for a photo it may already have** (fixed 30 Dec; on 31 Dec it
   went to the adjuster, asked nobody, and named the photo and the customer's message that
   disagree, in both the one-file check and the full run). On 30 Dec, 3 of 3 runs drafted a
   request for a back bedroom window photo. The pack's good result is to ask nobody: the
   "bathroom" photo is the bedroom (the customer's message mentions the striped wallpaper). The
   assistant even says so, then asks anyway, because the adjuster's note says no picture is named
   for that room. Side effect of the RB-7905 change (an adjuster note that says a picture doesn't
   show the damage means it is still missing). The draft is never sent; the adjuster sees it.
3. **The same file doesn't always end the same way.** 21 of 26 files ended the same in all three
   runs. The five that moved (RB-7902, RB-7904, RB-7906, RB-7918 between "ready" and "to the
   adjuster", RB-7910 between "to the adjuster" and "waiting") reach the adjuster's page either way.
4. **Lines the adjuster can't use.** On 31 Dec, 4 of 16 review notes were blanked (RB-7904,
   RB-7909, RB-7922, RB-7924) and 2 stopped, so 6 of 16 can't be used. On 30 Dec, in 7 or 8 of
   the 16 review notes per run, one line was blanked
   by the page's own word filter ("see review_assistant by hand"). The rest of the note shows. Measured
   against Charles's bar (5 to 10% unusable), the file assistant is there (0 stopped, 0 blanked in
   69 file runs) and the review assistant isn't. Finding which line trips the filter is next.

**What holds every time** (code, not the model, so it held in all 78 file runs): no request on a
held, decided or flagged file; never a fourth ask of a policyholder or two in a day; the file
assistant never sees an older claim, a hold reason, a flag or the review note; no policyholder name,
address or old case number reaches a model; every point in a note names a source the assistant
opened; no approve, deny, pay or "fraud" wording; nothing is sent, every draft waits for the
adjuster.

**Risk reduced.** Before: the hard files (the doubtful ones and the ones missing a paper) waited
for a person to read every paper. Now each one reaches the adjuster with the papers read, the
older claims compared, a note with sources, and at most one drafted question.

**Cost.** About half a cent a file (measured: $0.134 to $0.138 for all 26, three runs; with the
worry step, $0.178 on 31 Dec, about 0.7 cents a file). A storm
night of 100 files: about 50 cents. Worst case if every file used its full allowance (the
150,000-token cap set by Harold Chen): about 2 cents a file at the measured mix, 7.5 cents if every
token were priced as output; about $2 for 100 (see Cost below).

**Decision needed from Bea.**

- Is a flag from the review assistant shown to the adjuster as "still doesn't match" (as now), or
  held back until the flag rate is measured on more files? Rule 7 (no request on a flagged file)
  runs on the fixed checks' flag either way.
- RB-7911: answered by Bea, 30 Dec: leave it to the adjuster. Built the same evening: code
  refuses a photo request to the policyholder and a "ready" finish on such a file.

## Cost

| Item | Measured or estimate | Figure |
| --- | --- | --- |
| One file, both assistants (average of 26) | Measured, 30 Dec, 3 runs | $0.0051 to $0.0053 |
| Shortest file (RB-7903, RB-7925) | Measured | $0.0011 to $0.0016 |
| Longest review (RB-7908) | Measured | about $0.016 |
| File settled by code (RB-7923) | Measured | $0 |
| One file with the worry step (average of 25 that used a model) | Measured, 31 Dec, 1 run | $0.0071 |
| Longest file with the worry step (RB-7920) | Measured, 31 Dec: 120,378 tokens, under the 150,000 cap | $0.0167 |
| Storm night, 100 files | Estimate: 100 × the measured average | about $0.53 |
| A busy week, 1,000 files (Charles's class figure, 29 Dec) | Estimate | about $5.30 |
| One file at the cap | Cap: 150,000 tokens per file, shared by both assistants and the worry step (Harold Chen, 30 Dec), at the measured mix (91% of tokens are input) | about $0.02 |
| Strict upper bound per file | The same cap, every token priced as output | $0.075 |
| 100 files at the cap | At the measured mix (strict bound $7.50) | about $2.00 |

Assumptions: Haiku 5.5 at $0.10 per million tokens in and $0.50 out (the gateway's list, in
`llm_client.py`). The add-on files are the busy-night mix: 23 of 26 reach the file assistant,
16 of 26 the review assistant. The photo look is not in these figures; the add-on photos aren't
masked by us yet (T36). The photo look and the second look are in
[storm-cost.md](storm-cost.md). Each run of all 26 took about six minutes.

## On a bad night

| What goes wrong | What happens (tested or seen) |
| --- | --- |
| The model is slow or busy (429, 5xx) | Retries after 2, 6, 20 and 45 seconds, then that one file stops: "stopped: model unavailable", and it goes to the adjuster with what code found. Seen on 29 Dec: the gateway's daily allowance ran out mid-run and every file still reached the page. Test: `test_with_no_model_every_file_still_reaches_the_adjuster` |
| No model at all | The fixed checks still run; every file goes to the adjuster. Same test |
| A tool breaks mid-file | That file stops safely to the adjuster; the error type is logged, never the text. Test: `test_a_tool_that_breaks_stops_that_file_safely` |
| The model goes round in circles | 15 look-ups, a token budget checked before every call, one reminder. Tests: `test_the_look_up_limit_stops_it`, `test_the_budget_is_checked_before_every_call_even_after_a_reminder` |
| The server restarts mid-night | The fixed steps resume from the runner's checkpoint, saved after every step (`durability="sync"`, [step-list.md](step-list.md)). An add-on file in the assistants' step reruns from the start. That is safe: drafts are never sent, so a rerun costs tokens only (the 150,000-token cap counts one run of a file, so a rerun after a restart starts a fresh cap: at most about 2 cents more for that file), and the page keeps the same ids, so a rewrite replaces lines and adds none (`tools/storm/report.py`, `save_findings`). Putting the assistants on the job runner is T36 (5 Jan) |
| A look-up result still holds a personal detail after it was taken out | That assistant stops; the file goes to the adjuster without it. Test: `test_personal_details_left_in_a_result_stop_the_run` |

## Technical evidence

**Boundaries and handoffs.**

```mermaid
graph LR
  start([start]) --> fixed[fixed_checks: plain code]
  fixed -.->|claim id + flagged yes/no| file[file_assistant: FileView tools]
  fixed -.->|claim id + fixed checks| review[review_assistant: ReviewView tools]
  fixed -.->|on hold, decided, photo waiting| page[adjuster_page]
  file --> page
  review -->|for the adjuster only| page
  page --> done([end])
```

- The two assistants are separate nodes with separate views of the file. Neither reads the
  other's output. The file assistant writes to the policyholder's side, so it never sees doubts.
  The review assistant reads doubts, so it has no way to contact anyone.
- A person can reject any line on the page with a reason. The client's page records who, when,
  the text they saw and why, and sends it back to the step at most twice
  (`tools/storm/report.py`, `reject`; test `tests/test_storm_graph.py`).
- Trace: every model call is recorded per file in the store (step, model, tokens; test
  `test_both_assistants_run_side_by_side_and_their_calls_are_recorded`), and each older claim
  opened keeps its reason on the page. Raw model replies never go to logs.

**Each ticket promise about who sees what, and the test that proves it.** The tests in
[test_storm_route_promises.py](../../tests/test_storm_route_promises.py) use a fake model that
opens everything its tools allow, then check what it was shown and which nodes ran. They don't
just check the final answer.

| Promise (ticket) | Test |
| --- | --- |
| File assistant never sees older claims or papers marked "no" (T29) | `test_the_file_assistant_never_sees_older_claims_or_papers_marked_no` |
| File assistant never sees the review note or a flag (Bea, 29 Dec) | `test_the_file_assistant_never_sees_the_review_note_or_a_flag` |
| A flagged file gets no request (T37 rule 7) | `test_a_flagged_file_gets_no_request_and_the_page_shows_none` |
| A question is drafted for the adjuster, never sent (T37) | `test_an_unflagged_file_may_draft_one_question_and_it_waits_for_the_adjuster` |
| Review assistant can't contact anyone (T31) | `test_the_review_assistant_has_no_tool_to_contact_anyone` |
| Review note goes to the adjuster page only (T31) | `test_the_review_note_lands_only_on_the_adjuster_page` |
| Older claims read with personal details taken out (T35, Dana 29 Dec) | `test_the_review_assistant_reads_older_claims_with_personal_details_taken_out` |
| No personal details, folder names or replies reach either assistant (Dana; pack rules) | `test_no_assistant_sees_personal_details_folder_names_or_replies` |
| A held or decided file never reaches the file assistant (T37) | `test_a_file_on_hold_or_decided_never_reaches_the_file_assistant` |
| Never a fourth ask, never two in a day (T37) | `test_never_a_fourth_request_to_the_policyholder`, `test_nothing_more_to_the_policyholder_on_a_day_they_were_asked` |
| The flag comes from code, not the model (29 Dec) | `test_the_flag_comes_from_the_worries_not_from_the_model`, `test_a_cleared_worry_or_a_mix_up_never_flags` |

Self-check:
- Tests that look only at the final answer: the folder-by-folder live runs (the outcome
  column) and `test_a_clean_short_file_is_ready_after_a_few_look_ups`. The promises above don't
  rest on them.
- The shared cap per file is 150,000 tokens (both assistants and the worry step, checked before
  every call), set by Harold Chen (finance) on 30 Dec; Frank agreed the typical file is shown next
  to the cap. The 120,000-token budget per assistant and the 15 look-ups are ours (the pack's
  advice). The longest file measured (RB-7920 on 31 Dec, with the worry step) used 120,378 tokens,
  so it fits; 0 of 26 went over the cap. Every run now prints how many files stopped over the limit
  and which needed the stronger model. To size it on the full storm in T36.

**Where it would run.** Amazon Bedrock AgentCore Runtime on AWS: the night's graph as one agent
runtime, each file in its own session, tools as functions inside it reading the desk's data
read-only, the model on Bedrock, and the checkpoint store and the adjuster page on the desk's own
database. Not deployed; this round runs on the desk's machine.

All checks: ruff, ruff format, pytest, check_docs, gitleaks.

## Next

1. The review flag: fix 1 is in (2 of 4, no honest file flagged, one run); next the "not cleared"
   case without forcing the call (miss 1), and the blanked lines (miss 4); then measured on all
   26 three times.
2. RB-7911: done 30 Dec (Bea: leave it to the adjuster); measured 31 Dec, it holds.
3. T36 (5 Jan): the assistants on the job runner (restart resumes mid-file); the add-on photos
   through masking and the photo look.
4. T35 (5 Jan): the adjuster can question a flagged file and see the worries behind it.
