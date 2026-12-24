# Evidence note search evaluation (T4)

How we know the claim page's note search finds the right note, and where it misses. Run on
23 December 2026.

## Result

| Search | Original 3 questions | 14 storm questions | All 17 |
| --- | --- | --- | --- |
| Word search (the desk until now) | 2 of 3 | 2 of 14 | 4 of 17 |
| New search (now on the claim page) | 3 of 3 | 7 of 14 | 10 of 17 |

The new search passes all three questions the last contractor left, and the reworded example
in the ticket. It still misses 7 of our 14 storm questions. Read the misses before relying on it.

## Misses first

New search, the 7 misses:

| Question | Claim | What happened |
| --- | --- | --- |
| storm-02 "Is the inside of the house still wet?" | 261001 | The note about where the tree stands came first. It shares "inside" and "house"; the moisture readings note was second. |
| storm-07 "Did rain get into the home?" | 261003 | The gutter note ("heavy rain ... water pooled on the patio") came first. The right note ("no water got into the house") was second. This is the misleading note we warned about. |
| storm-13 "How old is the roof?" | 261005 | The ceiling stain note ("old tide marks") came first on the word "old". The right note gives a year ("put on in about 2004") and has no age word. |
| storm-01 "Can the roof be covered with a tarp yet?" | 261001 | Right note first, but the roof repair estimate request came back too. |
| storm-04 "What part of the outbuilding needs fixing?" | 261002 | Right note (shed roof estimate) first, but the fence estimate came back too. |
| storm-06 "Is the shed joined to the house?" | 261002 | Right note first, but the policyholder's limit question came back too. |
| storm-12 "Is the ceiling stain new?" | 261005 | Right note first, but the loss statement, which makes the stain sound new, came back too. |

The last four put the right note first. They fail because a note we listed as one to avoid
also came back lower down. On the claim page the right note is at the top of the list, but a
supervisor could still read the misleading one.

Word search, the 13 misses: rag-001 (ties the repair estimate with the loss statement), storm-01
to storm-10, storm-12 and storm-13. Five are ties, five put the wrong note first, two return a
note to avoid, and one (storm-08, "windows smashed") finds nothing.

## Every question

| Question | Claim | Right note | Word search | New search |
| --- | --- | --- | --- | --- |
| rag-001 What part of the detached structure needs repair? | 260014 | 260041 | Fail (tie) | Pass |
| rag-002 When did the wind begin? | 260014 | 260042 | Pass | Pass |
| rag-003 Was the insured vehicle moving? | 260015 | 260043 | Pass | Pass |
| storm-01 Can the roof be covered with a tarp yet? | 261001 | 261002 | Fail (tie) | Fail (avoid note back) |
| storm-02 Is the inside of the house still wet? | 261001 | 261005 | Fail (wrong first) | Fail (wrong first) |
| storm-03 Where is the family living right now? | 261001 | 261006 | Fail (tie) | Pass |
| storm-04 What part of the outbuilding needs fixing? | 261002 | 261012 | Fail (wrong first) | Fail (avoid note back) |
| storm-05 Were the fence posts sound before the storm? | 261002 | 261015 | Fail (avoid note back) | Pass |
| storm-06 Is the shed joined to the house? | 261002 | 261018 | Fail (tie) | Fail (avoid note back) |
| storm-07 Did rain get into the home? | 261003 | 261021 | Fail (tie) | Fail (wrong first) |
| storm-08 Were any windows smashed? | 261003 | 261022 | Fail (nothing found) | Pass |
| storm-09 Was the pump broken? | 261004 | 261030 | Fail (avoid note back) | Pass |
| storm-10 Has any mould shown up? | 261004 | 261038 | Fail (wrong first) | Pass |
| storm-11 Did the furnace need new parts? | 261004 | 261034 | Pass | Pass |
| storm-12 Is the ceiling stain new? | 261005 | 261043 | Fail (wrong first) | Fail (avoid note back) |
| storm-13 How old is the roof? | 261005 | 261042 | Fail (wrong first) | Fail (wrong first) |
| storm-14 Is water leaking through the roof now? | 261005 | 261049 | Pass | Pass |

Claim and note numbers drop the `JVM-CL-` and `JVM-EV-` prefixes. Nine of the storm questions
are negatives, where the note states the opposite of the question (storm-05 to storm-12, and
storm-14). The new search passes six of them. storm-06 and storm-12 put the right note first
but also return a misleading note, and storm-07 puts the misleading note first.

## The questions

- The three the last contractor left, in
  [`training/evaluation/rag_cases.json`](../training/evaluation/rag_cases.json), unchanged.
- 14 more in
  [`training/evaluation/storm_evidence_cases.json`](../training/evaluation/storm_evidence_cases.json),
  written from the five made-up storm claims in
  [`fixtures/storm_claims/storm_claims.json`](../fixtures/storm_claims/storm_claims.json). Each
  is in a supervisor's words, not the note's, and names the one note that answers it and the
  notes that would mislead if they came back.

## How a question is scored

A question passes only if the right note comes first with a score strictly higher than every
other note (a tie fails), and no note it should avoid comes back in the list the page shows
(up to five notes).

## Running it

```bash
uv run python -m scripts.evaluate_evidence_search
```

It builds a throwaway database in a temporary folder (the start-up data plus the storm claims),
runs every question through both searches and prints PASS or FAIL for each. It never touches
the desk's own database and uses no network.

## How the new search works

All on the desk's own machine. No note text goes to any AI service, nothing new is installed,
and the same question always gives the same list. Code:
[`app/modernization/evidence_search.py`](../app/modernization/evidence_search.py).

- Words are trimmed to a simple stem, so "roofing" meets "roof" and "replaced" meets "replace".
- A small claims vocabulary groups words an adjuster treats as the same ("outbuilding", "shed",
  "detached garage"; "repair", "fix", "replace"). The question's own word counts in full; a word
  from the same group counts half.
- Negatives: opposite states share a group ("moving" and "stationary", "broken" and "intact",
  "wet" and "dry"), so a yes-or-no question finds the note that says the opposite. Words like
  "not" and "no" never drop a note.
- Scores use the standard BM25 formula over the claim's own notes. Notes from other claims are
  never read.
- Only notes scoring at least half the best note's score come back.

## What we changed after the first run, and what we didn't

The first run passed 8 of 17. One miss was a plain fault: filler words like "up" in "has any
mould shown up?" counted as real words. We switched to the standard English list of filler
words (a word in the claims vocabulary is never treated as filler). That fixed storm-10 and,
because "before" became filler, storm-05: 10 of 17.

We did not change the questions, and we did not change the "half the best score" rule. If only
notes within three quarters of the best score came back, four more questions would pass
(storm-01, 04, 06, 12: 14 of 17). We chose not to switch that on: we would be picking the number
after seeing the answers, and a stricter cut also hides second notes that are useful. It needs
fresh questions to decide.

## What this does and doesn't show

- It's a first sign, not proof. We wrote the questions, the storm claims and the vocabulary, so
  the result is likely better than it would be on real questions. The next step is questions
  written by supervisors who haven't seen the notes.
- The vocabulary covers storm and auto words only. A claim about something else (theft, fire,
  injury) gets plain word matching with stems until the vocabulary grows.
- 17 questions is small. One question is about six points of the total.
