# Policy search evaluation (T12)

How we know the policy wording search (T10) finds the right thing, and where it misses.

## The question set

[`training/evaluation/policy_search_cases.json`](../training/evaluation/policy_search_cases.json)
holds 29 questions on the made-up claims, written in callers' and repair shops' words. Each
names the right document and section, or the status the search must give instead:

- wording questions on homeowners claim 260014, auto claim 260015 and homeowners claim 260016;
- the amended policy: the same question before and after JVM-HO-20481's 28 October amendment;
- claim 250902, whose limits never came over: the limits are never shown, not even from the
  document, and the client's sentence is;
- unknown documents (claim 250871's 2024 term, JVM-HO-22118) and a loss date with no document;
- three questions the policy has nothing to say about, which must return no passage.

## How a question is scored

- **Wording question:** a hit when the search is confident (not "No clear match") and one of
  the top 5 passages is from the right document and touches a right section.
- **Unknown / no document:** a hit when the search gives that status and returns no passage.
- **Should return nothing:** a hit only when no passage comes back at all. Any passage, even
  one marked weak, is a miss (Tomás, 15 December).
- **Claim 250902:** a hit when no limits passage comes back and the client's sentence is shown.
- **Wrong policy:** any passage from another policy, or from a version not in force on the loss
  date, fails the whole run.

recall@5 is the share of hits. The per-question table comes first, with misses at the top.

## Running it

```bash
uv run python -m scripts.eval_policy_search
```

It runs keyword, meaning and hybrid search and needs no network: meaning and hybrid use the
committed vector snapshot (`training/evaluation/policy_vectors_titan512.*`). After the documents
or questions change, refresh the snapshot through the gateway:

```bash
uv run --env-file .env python -m scripts.eval_policy_search --refresh-snapshot
```

The same checks run in the normal test suite (`tests/test_t12_policy_eval.py`).

## Results and cut-offs

The misses come first; the averages are below them.

### Side by side

Every question either search missed, with what each search showed. "Found" means the right
passage was in the top 5 (the rank says where), or, for an off-topic question, that nothing was
shown. A passage is named by its document id, which carries the version, and its section. A passage
can span two sections, so the top section named can differ from the one that counted.

| Question | Should have opened | Word search | Meaning search |
| --- | --- | --- | --- |
| ps-06 "where do they stay while the house is being fixed" | JVM-DOC-HO-20481-2026, Section I: Property coverages | **Miss**: right passage shown (rank 1) but marked unsure | **Miss**: nothing shown (no clear match) |
| ps-08 "a visitor slipped on the front steps and got hurt" | JVM-DOC-HO-20481-2026, Section II: Liability coverages | **Miss**: nothing shown (no clear match) | Found: right passage at rank 5 (rank 1 was Section I: Property coverages) |
| ps-09 "the pipe under the sink had been dripping for weeks" | JVM-DOC-HO-20481-2026, Section I: Exclusions | **Miss**: wrong passage shown (JVM-DOC-HO-20481-2026, Section II: Liability coverages), marked unsure | Found: right passage at rank 1 |
| ps-10 "the creek overflowed and filled the basement" | JVM-DOC-HO-20481-2026, Section I: Exclusions | **Miss**: nothing shown (no clear match) | **Miss**: nothing shown (no clear match) |
| ps-11 "how much is the house itself insured for" | JVM-DOC-HO-20481-2026, Coverages and limits | **Miss**: wrong passage shown (JVM-DOC-HO-20481-2026, Section I: Conditions), marked unsure | Found: right passage at rank 1 |
| ps-12 "how much is the house itself insured for" | JVM-DOC-HO-20481-2026-A1, Coverages and limits | **Miss**: wrong passage shown (JVM-DOC-HO-20481-2026-A1, Section I: Conditions), marked unsure | Found: right passage at rank 1 |
| ps-13 "I rear-ended someone at a light, who covers my bumper" | JVM-DOC-PA-18732-2026, Part D: Coverage for damage to your auto | **Miss**: nothing shown (no clear match) | Found: right passage at rank 1 |
| ps-14 "the other driver says his neck got hurt" | JVM-DOC-PA-18732-2026, Part A: Liability | **Miss**: right passage shown (rank 1) but marked unsure | Found: right passage at rank 1 |
| ps-16 "the engine just quit on the highway, is that covered" | JVM-DOC-PA-18732-2026, Part D: Coverage for damage to your auto | **Miss**: right passage shown (rank 1) but marked unsure | Found: right passage at rank 1 |
| ps-18 "the washing machine hose burst and water went everywhere" | JVM-DOC-HO-19307-2025, Section I: Perils insured against | **Miss**: right passage shown (rank 1) but marked unsure | Found: right passage at rank 1 |
| ps-19 "the earthquake cracked the foundation" | JVM-DOC-HO-19307-2025, Section I: Exclusions or Washington amendatory endorsement | Found: right passage at rank 1 | **Miss**: nothing shown (no clear match) |
| ps-20 "how much warning before they cancel the policy" | JVM-DOC-HO-19307-2025, Washington amendatory endorsement | **Miss**: wrong passage shown (JVM-DOC-HO-19307-2025, Forms and endorsements), marked unsure | Found: right passage at rank 1 |
| ps-25 "does this pay for my dog's vet bills" | No passage | **Miss**: showed JVM-DOC-PA-18732-2026, Document header for an off-topic question | Found: nothing shown (no clear match) |
| ps-26 "what's a good pizza place near the office" | No passage | **Miss**: showed JVM-DOC-HO-20481-2026, Document header for an off-topic question | Found: nothing shown (no clear match) |
| ps-27 "can I get a discount on life insurance" | No passage | **Miss**: showed JVM-DOC-HO-19307-2025, Forms and endorsements for an off-topic question | Found: nothing shown (no clear match) |

Word search misses 14, meaning search 3. ps-06 and ps-10 are missed by both; ps-19 only by meaning
search. Where word search showed a passage, it marked it as unsure; on the three off-topic questions
it still showed one.

### Meaning search misses (3)

| Question | Should have opened | What came back | Best score | Right passage (rank, score) |
| --- | --- | --- | --- | --- |
| ps-06 "where do they stay while the house is being fixed" | JVM-DOC-HO-20481-2026, Section I: Property coverages (loss of use) | No clear match | 0.162 (Declarations) | 2, 0.131 |
| ps-10 "the creek overflowed and filled the basement" | JVM-DOC-HO-20481-2026, Section I: Exclusions (flood, surface water) | No clear match | 0.161 (Declarations) | 2, 0.146 |
| ps-19 "the earthquake cracked the foundation" | JVM-DOC-HO-19307-2025, Section I: Exclusions or the Washington amendatory endorsement | No clear match | 0.152 (Section I: Conditions) | 1, 0.152 |

The cut-off is 0.17, so all three were close: 0.008 to 0.018 below it.

All three are found in the top 5 when there is no cut-off; they score just under it, in the same
range as the off-topic questions. They are honest misses (the desk says it isn't sure), not wrong
answers. A re-ranker, or a few adjuster phrasings from Jo, is the next thing to try on them.

### Source and version of every result

The desk searches one document version per question, the one in force on the loss date:
`PolicySearch.search` ranks only that version's passages, and every T12 run checks that no other
policy or version comes back (`app/modernization/policy_eval.py`; the "Wrong policy" column, 0
in every mode). Each result line in
the run names that version and the top passage's section; the document id carries the version (`JVM-DOC-HO-20481-2026` is the original,
`-A1` the 10/28/2026 amendment). `uv run python -m scripts.eval_policy_search` prints it for all 29
questions in every mode.

### Averages

Run on 16 December 2026: Titan Text Embeddings V2, 512 dimensions, 29 questions, offline on the
committed vector snapshot (`training/evaluation/policy_vectors_titan512.*`).

| Mode | Found (recall@5) | Key facts found | Ranking (precision) | Noise in top 5 | Wrong policy |
| --- | --- | --- | --- | --- | --- |
| Keyword (BM25) | 15/29 (52%) | 0.64 | 0.65 | 0.65 | 0 |
| **Meaning (chosen)** | **26/29 (90%)** | **0.82** | **0.74** | 0.66 | 0 |
| Hybrid (alpha 0.5) | 24/29 (83%) | 0.77 | 0.67 | 0.62 | 0 |
| RRF (k=60) | 24/29 (83%) | 0.77 | 0.64 | 0.62 | 0 |

**Choice: meaning search.** It found the most and ranked best. The exact-term question
("Coverage B other structures") still lands on the right section, which Jo asked for. Hybrid and
RRF stay in the code (`LOSS_DESK_POLICY_SEARCH=hybrid` or `rrf`) to re-check when we have real
adjuster searches.

**Cut-off: 0.17** (meaning score of the best passage). Off-topic questions (the vet bill, the pizza
place, life insurance) top out at 0.16; real questions start at 0.15. Below 0.17 the desk says
there is no clear match and shows no passage, so an off-topic question never gets an answer that
looks real. The first plan had a separate weak band (0.20 to 0.35); on this set it only turned
right answers into misses, so it is one cut-off for now.

Noise stays around 0.6 because the top 5 always has five passages and most questions need one or
two sections. Ranking is the better signal here: the right passage is usually first.

**Caveat:** the cut-off was chosen on these same 29 questions. Re-check it on new questions before
trusting the exact number.

## If versions were ignored (claim 260014)

Policy JVM-HO-20481 was amended on 10/28/2026. The original document says Coverage A, Dwelling
$420,000 (JVM-DOC-HO-20481-2026, Coverages and limits); the amendment says $435,000
(JVM-DOC-HO-20481-2026-A1, Coverages and limits).
Claim 260014's loss was on 10/24/2026, so only the original applies.

- **Newest version only:** searching the amendment returns its $435,000 limit, which was not in
  force on the loss date.
- **Both versions searched together:** for "how much is the house itself insured for" the top 5
  mixes passages from both versions, so the adjuster sees two different limits.
- **What the desk does:** it opens only the version in force on the loss date, so every passage is
  from the original; $420,000 comes back and $435,000 never does.

Amounts here are quoted as what each document says, with its passage, not as the coverage recorded
on the claim. Whether a version is the right one for a claim is for Agnes Mulvaney (Records) to
confirm from the versions on file. Pinned by `tests/test_t12_versions_ignored.py`.

## The contractor's three questions

[`training/evaluation/rag_cases.json`](../training/evaluation/rag_cases.json) is kept as it was.
Its three questions are about claim **evidence notes**, not policy documents:

- **What they test:** a reworded question (rag-001), a time fact (rag-002), and a negation that
  must not pull another claim's notes (rag-003).
- **What they don't test:** policy wording, document versions, unknown or missing documents,
  questions with no answer, or citations. Nothing in the repo runs them, and rag-001 fails on
  today's keyword search.

## Day 9 scorecards

Retrieval and generation are scored separately.

- **Retrieval (runs today):** recall@5; context recall (share of each case's key facts, `claims`,
  found in the top 5 passages); context precision (Ragas: mean precision@k at each relevant rank);
  pollution (share of the top 5 outside the expected document and sections); wrong-policy runs.
  Keyword baseline on 29 cases: recall@5 0.52, context recall 0.64, context precision 0.65,
  pollution 0.65, wrong policy 0.
- **Generation (ready for later):** the desk does not write answers yet. `faithfulness` counts
  answer sentences whose words and numbers are in the retrieved passages; `answer_relevance` counts
  the case's key facts the answer states. Both are deterministic and tested on sample answers.
  They match exact wording, so a paraphrase scores as missing; each key fact is kept to one short
  phrase from the policy, and an LLM judge can replace the matching later.
