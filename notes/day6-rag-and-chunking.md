# Day 6: RAG fundamentals and chunking

Dana's week 2 ask starts with "Our adjusters search the same policy twice, because callers and
policies use different words…". So this week is about finding the right part of the right
policy even when the caller says it differently. Today is just the groundwork: size the
documents, decide retrieval vs fine-tuning, and get a chunking baseline I can measure later.

Run the numbers yourself:

```bash
uv run python -m scripts.corpus_inventory
uv run python -m scripts.corpus_inventory --chunk-size 500 --overlap 75
```

## 1. Inventory: what's actually there

Two different things could be "the corpus", and they come out very differently.

| Source | What it is | Size | Needs RAG? |
| --- | --- | --- | --- |
| Policy documents library (`fixtures/policy_documents/`) | 215 Markdown policy terms: 153 homeowners, 51 auto, 11 amended homeowners (`-A1`, they say what they replace) | 1,008,802 chars, about 252,000 tokens | Yes |
| One claim's evidence notes (seed) | 6 notes across all the sample claims, longest 146 chars | 706 chars total | No, they fit in the prompt |

Every document has the same shape: a title, a header list (document id, type, issued date,
sometimes "Replaces"), then `## Declarations` with a table, `### Coverages and limits`,
`### Deductibles`, `### Forms and endorsements`, then `## Policy wording` with the sections.
2,711 sections in total, median 367 characters, the biggest 865.

The declarations table has the policyholder's name and address (homeowners) or garaging address
and vehicle reference (auto). Those can't go to a model, an embedding service or a log.

## 2. Assumptions (so Dana can check them)

1. **Tokens = characters / 4.** That's a rough rule for English. Tables and policy numbers
   probably tokenize worse, so the real count is likely higher, not lower. It doesn't change
   the answer.
2. **The sample is not the real size.** The README says Polaris has about 120,000 policies and
   this folder is a small sample. Even the sample is over the 200K-token line, so the real
   library is way past it.
3. **Policy documents change.** New terms every year, amended declarations mid-term (11 of them
   here already). I'm assuming that keeps happening.
4. **The ask is about wording, not tone.** Adjusters need the right clause found, not the model
   writing in a different voice.
5. **The right version matters.** A search has to know which term or amendment applied on the
   loss date. The `-A1` files have a newer Coverage A than the original. I haven't built that
   yet, I'm just flagging it. Coverage amounts on a claim still come from the frozen snapshot
   through `coverage_view`, never from these documents.
6. **Nothing leaves the machine yet.** Same as T4: a hosted embedding service counts as an
   outside AI service, so until Dana says yes, embeddings have to run locally. Personal rows are
   withheld before chunking either way.
7. **The documents are Markdown we can trust structurally.** Headings are consistent (`##`,
   `###`), so splitting on them is safe. Real PDFs from the document store would need a proper
   load step first, and that's where tables usually get mangled.

## 3. Decision: retrieval, not fine-tuning

**Retrieval (RAG) for the policy documents library. No fine-tuning.**

- The facts change: new terms, amendments, endorsements. With retrieval I re-index a document.
  With fine-tuning I'd retrain every time, and the model would still give old answers in between.
- The adjuster has to see *which* document and section an answer came from. Retrieval gives
  that for free (doc id plus section). Fine-tuned weights can't point to a source.
- It's too big to skip: about 252K tokens for the sample alone, over the roughly 200K
  "just put it all in the prompt" line, and the real library is about 120,000 policies.
- Fine-tuning would only make sense for tone or jargon, and we don't have that problem. Also,
  training on policy documents would bake names and addresses into the weights, which breaks
  the privacy rule.

**For one claim's evidence notes, no RAG.** They're tiny and already go into the prompt whole
(week 1). T4's problem there is ranking the right note first, not fitting it in the window.

## 4. Chunking baseline

Code: `app/modernization/chunking.py`, tests: `tests/test_week2_chunking.py`.

- **Recursive split**, separators in order: `## ` heading, `### ` heading, blank line, line,
  word, character. That's the same idea as LangChain's `RecursiveCharacterTextSplitter`, just
  with the heading levels added in front and no new dependency.
- **Chunk size 800 characters, overlap 120 (15%).** I picked 800 because sections are a median
  367 and at most 865, so nearly every section stays whole and a coverages table stays with its
  heading. 500 would cut more sections in half.
- **Withhold personal rows first.** Named insured, residence premises, garaging address and
  vehicle reference become `[withheld]` before splitting. A test checks that no chunk in the
  whole library holds any of them.
- **Each chunk keeps** its doc id, order number, the section it starts in and every section it
  touches (short sections like Deductibles share a chunk with their neighbours), so an answer
  can cite "JVM-DOC-HO-20481-2026, Coverages and limits" and not the wrong section.

Numbers on the sample:

| Setting | Chunks | Median size | Stored vs original |
| --- | --- | --- | --- |
| 800 / 120 (baseline) | 1,892 | 650 chars | +19% |
| 500 / 75 (lesson's example) | 3,133 | 404 chars | +20% |
| 800 / 0 | 1,657 | 670 chars | -1% |

A bug I had in the first version: overlap only carried over *whole* pieces that fit in 120
characters. My pieces are mostly whole sections (median 367), so almost nothing fit, and the
inventory said "-0%" stored with 15% overlap set. That's the overlap setting doing nothing. Now
each new chunk opens with the last 120 characters of the one before (cut at a word or line
break), every neighbouring pair shares text (1,677 of 1,677), and the cost is +19%, close to the
lesson's worked example of about 18%. A test checks every chunk starts with the end of the last
one, and another fails if the storage cost drifts out of 10-25%.

I'm keeping 800 / 120 for now and I'll tune both numbers against the retrieval eval later this
week instead of guessing.

Redaction also got stricter: it handles bold labels, any capitals, extra table columns and
"Label: value" lines (plain, bullet, numbered, quoted), and if a personal label is followed by anything but [withheld] in a field-like shape, it
raises instead of letting the value through.

## 5. Open questions / next

- Which term or amendment applies to a loss date: filter by policy number and period before
  ranking, probably on day 8.
- Local embeddings (no hosted service until Dana says yes) on day 7.
- Write eval questions in the callers' words vs the policy's words (e.g. "tree fell on my shed"
  should find Coverage B and the windstorm clause), for day 9.
