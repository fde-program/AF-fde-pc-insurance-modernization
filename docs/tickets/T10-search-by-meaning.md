# T10: Find the policy wording in the caller's words

## User story

As a claims adjuster, I want to type what the caller said ("water came through the ceiling") and
get the part of that claim's policy that covers it ("roof leak", "water damage"), so that I stop
searching the same policy twice.

## Status

Done (17 Dec): built, tested and in the Week 2 pull request [#29](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/29).

## Background

Callers and repair shops don't use the policy's words, and the current search only matches exact
words. A search by meaning (embeddings) fixes that. Two things make it harder than it looks:

- A search on one claim must only look at that claim's policy, never another policyholder's.
- When a policy has several documents, the answer has to come from the one **in force on the loss
  date**, not the newest. Gareth confirmed this on 14 December. Example: claim 260014 (loss 24
  October) must use JVM-DOC-HO-20481-2026, not the 28 October amendment.

## Done when

- [x] The policy documents are split into chunks (the Day 6 chunker) and searched by meaning.
- [x] Keyword search stays as the baseline, so we can compare the two on the same questions.
- [x] A search for a claim only returns chunks from that claim's policy, and a test proves it
      can't return another policy's documents.
- [x] A search picks the document version in force on the claim's loss date, and a test covers
      claim 260014 and its amendment.
- [x] If a claim's policy has no document (see T9), the search says so plainly and returns
      nothing. It never borrows another policy's wording.
- [x] When nothing matches well, the adjuster sees "No clear match in this policy" with the
      closest passages marked as weak, not a confident answer. The cut-off for "weak" is set from
      the T12 questions and written down. (T12 set one cut-off, 0.17: below it the desk shows
      nothing, which is stricter than showing weak passages.)
- [x] When a policy's documents are unknown (T9), the result says so, so the adjuster knows to
      check the paper file instead of trusting an empty result.
- [x] Policyholder names and addresses are taken out of the chunks before anything is embedded,
      and never go into a log.
- [x] If we use a hosted embedding service, the corpus is embedded once and cached, the key stays
      in an environment variable only, and the tests run without a network.
- [x] Results only show policy wording. Nothing reads like approve, deny or pay.

## Not in this ticket

Searching across all claims at once, written answers from the model, or changing how coverage
amounts are read.

## Pointers

Chunker: `app/modernization/chunking.py`. Retriever seam: `EvidenceRetriever` in
`app/modernization/contracts.py`. A hosted embedding service counts as an outside AI service, so
only redacted policy wording goes to it. Put new tests in new files.
