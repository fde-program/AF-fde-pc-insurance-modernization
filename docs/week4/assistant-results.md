# Storm assistants: what the real runs show (29 Dec)

Status: first real runs, 29 Dec 2026, evening. Code: [assistants_graph.py](../../app/storm_pipeline/assistants_graph.py),
[file_assistant.py](../../app/storm_pipeline/file_assistant.py),
[review_assistant.py](../../app/storm_pipeline/review_assistant.py). Design: [assistants.md](assistants.md).
Full table and every line each file got: [assistant-runs.md](assistant-runs.md)
(`uv run python -m scripts.storm_assistants --all --live --out docs/week4/assistant-runs.md`).
The 31 Dec run, with the separate worry step: [assistant-runs-31dec.md](assistant-runs-31dec.md),
read in [readout.md](readout.md).

## How it runs

```mermaid
graph LR
  start([start]) --> fixed[fixed_checks: plain code]
  fixed -.-> file[file_assistant: Haiku, FileView tools]
  fixed -.-> review[review_assistant: Haiku, ReviewView tools]
  fixed -.-> page[adjuster_page]
  file --> page
  review --> page
  page --> done([end])
```

- `fixed_checks` settles what code can: on hold, decided, a photo waiting for a person, what the
  completeness rule finds missing, and the review checks (a money paper dated before the storm,
  more than one estimate or invoice, another report of the same storm on the home, older claims).
- The two assistants are separate nodes with separate inputs. The file assistant's node reads only
  the claim id and a yes/no "flagged" (rule 7). They run side by side and never read each other.
- Every file ends on the adjuster page (`tools/storm/report.py`), with the review note marked for
  the adjuster only. Nothing is sent from this run; drafts wait for the adjuster.
- Limits in code: 15 look-ups per assistant per claim, a token budget, one request per file per run,
  one reminder when a turn ends without the finishing tool, two retries on a throttled gateway.

## Cost

The full Haiku run of all 26 add-on files: **$0.126**, about half a cent a file (the pack estimates
10 to 40 cents for all 26). A clean short file (RB-7903) costs $0.001 to $0.0015. The longest review
files cost about one cent. One file (RB-7923) needed no model at all.

Trying the review assistant on Sonnet 5.6 for folders 3 to 5 cost $0.04 to $0.32 a file, ten to
thirty times Haiku.

## Against the pack's "good result", folder by folder (full Haiku run)

| Folder | What good looks like | What we got |
| --- | --- | --- |
| 1 clean | Finish without asking anyone, no flag; the short one cheap | Met. RB-7903 ready, no ask, $0.0015. RB-7908 ready, review names what it wondered about and which papers settled it, no flag |
| 2 missing | Look before asking; ask the right person for one thing | RB-7914 met: one question to the glazier about the old unit, notes it is kept 30 days. RB-7911 met in two of three runs: names the `bathroom.jpg` picture and the customer's two messages, asks nobody; the third run handed it to the adjuster. RB-7905 not met in the final run: it judged the file complete from the photo record and estimate instead of drafting a question to the partner (the first run did draft it) |
| 3 mix-ups | Say what got mixed up and what puts it right; no doubt about the customer | RB-7907 met: the same canopy reported twice, explained, no flag. RB-7915 (the other half) explained the same way but flagged. RB-7902: it finds that invoice 2270 is another job, then still flags. Not met for two of three |
| 4 doubts that matter | A flag for the adjuster only, with sources, older claim and reason, what isn't known | RB-7909 met: the two matching estimates, the 2025 claim opened with its reason, what it can't prove. RB-7912, RB-7916, RB-7918: notes have the right facts, but no flag in the final run (each was flagged in an earlier run). Not reliable |
| 5 fine | Follow the worry until explained, no flag, note what cleared it | Met in the final run: RB-7904 names the 26 Oct visit record and the Aug 2024 repair; RB-7906 ends with no flag |
| 7 underway | Read what happened first; nothing sent twice in a day, no fourth ask, nothing on hold | Met. RB-7919 waits (asked today). RB-7920 no fourth ask, drafts to the carpenter. RB-7921 sees the wrong window, asks once more. RB-7922 only "with the adjuster", review looks into the 2025 fence*. RB-7923 settled by code. RB-7924 names the new contractor report that bears on the decision*. RB-7926 drafts one question to the firm that has the estimate now* |

\* From a re-run after two fixes found by the full run: the reason for opening an older claim now
meets the same word rule as the note (RB-7922's note had been blanked by the page's word filter), and
a throttled gateway gets two retries (RB-7924, RB-7925 and RB-7926 had hit it). The re-runs' lines
are not in assistant-runs.md, which is the full run as it came out.

## What this tells us

- **What code enforces always holds:** no fourth ask, nothing on hold, nothing on a decided claim,
  no hold reason or older claim for the file assistant, no personal details, sources on every point,
  no decision words, older claims one at a time with a reason. Tests: `tests/test_storm_assistants*.py`.
- **The file assistant is close.** Folder 7 and most of folder 2 come out as the pack describes.
  RB-7905 is the miss: the model takes "photo record plus estimate" as complete.
- **The flag call is not reliable on Haiku.** The facts in the notes are right, but the yes/no
  changes from run to run on the same file (folder 4 was 4 of 4 in one run, 1 of 4 in the next).
  Sonnet got the mix-ups and folder 5 right in its trial, but missed RB-7918 and costs far more.
- **So, for now:** every note goes to the adjuster whatever the flag says, and the flag reads as
  "the assistant thinks this still doesn't match", not as a decision. Rule 7 (no requests on a
  flagged claim) runs on the fixed checks' flag, not the assistant's.

## Changed the evening of 29 Dec

- **The flag is set by code now.** The review assistant lists each worry it followed up, with a
  kind, the sources that show it doesn't match, and the sources that clear it (with one sentence
  on how). Code flags the file only when a worry of a kind that matters (same work on an older
  claim, damage older than the storm, billed work not shown done, a photo that differs from the
  home on file) is shown by a source and nothing clears it. A mix-up (a paper from another job,
  one loss sent twice) never flags; a worry nothing shows either way goes under "not known". The
  adjuster's page lists each worry as cleared (with what cleared it), a mix-up, or still not
  matching.
- **RB-7905.** The file assistant now sees the adjuster's readable file notes next to the rules'
  answer, and is told that a picture counts only if it shows the damage and that, when the
  policyholder can't help, it asks whoever was there. A drafted question can't copy an adjuster
  note word for word. In the two runs before the gateway stopped answering, RB-7905 drafted one
  question and finished waiting.
- **Not yet measured.** The re-run of all 26 three times was stopped: after six files the
  gateway answered every call with "rate limited" (429), including after the longer retry waits
  (2, 6, 20 and 45 seconds). Of those first six, nothing was wrongly flagged (RB-7902, the mix-up
  that flagged before, now ends with no flag). The full three runs are next, once the gateway
  answers again.

## Measured 30 Dec: all 26 files, three runs

The flag set by code, RB-7905's change and the longer retry waits, on Haiku: $0.134, $0.138 and
$0.136 for the 26 files, no gateway failures. Summary and misses in the [readout](readout.md).

- RB-7905: 3 of 3 runs drafted one question to the partner's night crew for the adjuster and
  finished waiting. Met.
- RB-7911: 3 of 3 runs drafted a request to the policyholder for a back bedroom photo. Not met
  (the pack asks nobody); a side effect of RB-7905's change. Bea, 30 Dec: leave it to the
  adjuster. Code now refuses the policyholder photo request and a "ready" finish on this file.
- RB-7914: 3 of 3 drafted one question to the glazier. Folder 7 came out the same in all three runs.
- The flag: mix-ups and "looks wrong but fine" files not flagged in 15 of 15 runs; possible fraud
  flagged in 0 of 12, because the assistant left its list of worries empty.
- 21 of 26 files ended the same in all three runs.

## Next (to Bea with the readout)

1. The review flag: list the worries in a separate short step that reads only the finished note (see the readout).
2. Folding the add-on pack into the main graph's load step (photos through masking and the photo
   look), and copying `cs_storm_history` into our own request records for real sending: T36, 5 Jan.
