# T12: Prove it finds the right thing, misses included

## User story

As the Claims Operations Director, I want to see each test question, what the search returned and
where it missed, so that I know when to trust it and when not to.

## Status

Not started

## Background

The last contractor's test questions "all pass", but there are only three
(`training/evaluation/rag_cases.json`). They're about claim evidence notes, not policy documents.
No test actually runs them, and the one reworded question (rag-001) fails on today's keyword
search. Nothing checks that an answer points at the right document and passage. Wen asked to see
the misses, not one average score.

## Done when

- [ ] A new set of at least 20 questions on the made-up claims, written in callers' and repair
      shops' words, each with the right document and section marked.
- [ ] It includes the hard cases: reworded questions, the amended policy (claim 260014), a policy
      with no document, claim 250902's missing limit, and questions that must return nothing.
- [ ] For a question that should return nothing, a hit means the search returns no passage and
      says there's no clear match (or no document). Any passage returned is a miss.
- [ ] One command runs the set against keyword search and search by meaning and prints a row per
      question: what came back, the right answer, and hit or miss.
- [ ] We report how often the right passage is in the top 5 (recall@5), but the per-question table
      comes first, misses at the top.
- [ ] Every result is checked for coming from the right policy and the right version. One wrong
      policy fails the run.
- [ ] The contractor's three questions stay as they are, and we write down what they test and what
      they don't.
- [ ] The run needs no network and is part of the normal test suite.

## Not in this ticket

Tuning the search until every question passes. Misses we can't fix by Friday are shown, not
hidden.

## Pointers

Put new cases in a new file under `training/evaluation/`. Put new tests in new files:
`tests/test_handoff.py` pins hashes of some existing test files.
