# Reading-time check (T3)

Does the claim summary let a supervisor sort the morning queue without reading every note?
This page is the kit for finding out: five made-up storm claims, the steps, and the sheet the
supervisor fills in.

**Status (23 December 2026): ready, not run.** It waits on two answers from Dana: question 3
(are the targets right?) and question 4 (one supervisor for one hour). No result is recorded
yet.

## The claims

Five made-up open claims from one wind event on 19 December 2026, each with 8 to 12 evidence
notes, in [`fixtures/storm_claims/storm_claims.json`](../fixtures/storm_claims/storm_claims.json).
No real people, places, phone numbers or email addresses.

| Claim | What happened | Notes |
| --- | --- | --- |
| JVM-CL-261001 | An oak limb fell through the roof over a bedroom | 10 |
| JVM-CL-261002 | Wind damaged a shed roof and blew down part of a fence | 9 |
| JVM-CL-261003 | A trampoline from next door tore siding and window screens | 8 |
| JVM-CL-261004 | A long power cut stopped the sump pump; basement water | 11 |
| JVM-CL-261005 | Lifted shingles and a ceiling stain on an older roof | 12 |

They are not part of the desk's start-up data. Adding them there would change the start-up
data version, and the desk would then reload and lose every record in an existing local
database (the start-up risk in the [honest read](system-read.md)). They go into a separate
database instead.

The fixture file also says, for each claim, what we designed it to need next and how urgent
it is. That is for whoever runs the check. Don't show it to the supervisor.

## Targets (provisional until Dana confirms, question 3)

- The same call on at least four of the five claims.
- The summary route takes no more than half the full-read time, in total.

Doing the summary first means the full read benefits from already knowing the claim, so any
time saved is, if anything, understated. It also makes the same call likelier the second time,
so agreement on its own is a weak signal.

## Before the hour

1. Make the separate database and start a desk on it (any free port):

   ```bash
   uv run python -m scripts.load_storm_claims
   LOSS_DESK_DB=.local/storm-check.db uv run uvicorn app.main:app --port 8811
   ```

2. Choose the adjuster role (supervisors use it until Dana names one, question 7).
3. Print the sheet below, or copy
   [`fixtures/storm_claims/reading_time_sheet.csv`](../fixtures/storm_claims/reading_time_sheet.csv).
4. Decide which summary the supervisor uses:
   - If Dana has said yes to questions 1 and 2: the AI summary on the claim page, its links,
     and questions typed into "Search this claim's notes".
   - Otherwise: the claim page without the AI summary ("AI summaries are switched off"), the facts
     the desk shows on its own, and "Search this claim's notes" with its links. Write down which one
     was used.

## During the hour

For each claim, in the order on the sheet:

1. **Summary route.** Write the start time. The supervisor uses only the summary and what its
   links open, and may type questions. They write down what the claim needs next and how
   urgent it is (high, medium or low). Write the end time.
2. **Full read.** Write the start time. The supervisor reads every note on the claim, from top
   to bottom, and decides again: next step and urgency. Write the end time.

Times are to the minute, 24-hour clock. Don't help or hint; note anything that went wrong in
the notes column.

## After the hour

1. For each claim, compare the two decisions. Fill in `same_call`: **yes** if both name the
   same next step in substance and the same urgency, otherwise **no**.
2. Score it:

   ```bash
   uv run python -m scripts.score_reading_time fixtures/storm_claims/reading_time_sheet.csv
   ```

   It prints the number of same calls, both total times, the ratio and every miss, against
   the targets.
3. Write the result below: both times, every miss and why, and which summary was used.
4. Present it as a first sign, not proof. One supervisor on made-up claims can't settle it. A
   fair trial needs several supervisors on real claims after a wind event.

## The sheet

| Claim | Summary: start | Summary: end | Summary: next step | Summary: urgency | Full read: start | Full read: end | Full read: next step | Full read: urgency | Same call? | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| JVM-CL-261001 | | | | | | | | | | |
| JVM-CL-261002 | | | | | | | | | | |
| JVM-CL-261003 | | | | | | | | | | |
| JVM-CL-261004 | | | | | | | | | | |
| JVM-CL-261005 | | | | | | | | | | |

## Result

Not run yet (waiting on Dana: questions 3 and 4).
