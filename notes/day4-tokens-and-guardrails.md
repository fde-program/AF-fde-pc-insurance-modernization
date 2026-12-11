# Day 4: token optimization and output guardrails

Feature: the morning evidence summary on the claim page (`app/modernization/claim_summary.py`,
prompt in `app/modernization/evidence_prompt.py`). Everything below was tested offline with the
stand-in model. No live calls this week until Dana answers question 1.

## Cost

### ① Where prompt caching would cut the bill, and what would silently break it

The summary prompt is a big fixed part plus a small part that changes per claim:

- **Fixed (cacheable):** the system prompt (6 rules), the one-shot example, the reasoning
  instruction and the JSON schema. This is most of the prompt, and it is the same for every claim.
- **Changes per claim (after the cache point):** `<claim_data>`: claim number, loss type, date,
  status, coverage line and the evidence notes. On a retry, the feedback goes after that too.

So the cache point belongs right before `<claim_data>`. On a surge morning, every open claim after
the first one would read the fixed part from cache instead of paying for it again.

**The silent invalidator:** anything that changes per call placed above `<claim_data>`. For example
a "generated at" timestamp, the claim number in the system prompt, the date in the example, or a
re-ordered JSON schema (`json.dumps` without a fixed key order). The prompt would still work, so
nothing fails. The bill just stops going down. You only see it in the usage data: the cache read
count stays at 0.

**Guard:** `tests/test_day4_guardrails.py::test_prompt_prefix_is_identical_across_claims_so_it_can_be_cached`
checks that two different claims produce byte-identical prompts up to `<claim_data>`. In production
I would also alert when the cache read tokens are 0 for a whole batch.

Caching isn't switched on yet. Nova Lite (this week's model) and the Claude models handle it
differently, so I'll add the cache point when the model for the pilot is confirmed.

### ② Per-call cost and the first slice to track

One summary is about 3,500 input tokens and 1,500 output tokens (from `docs/cost-estimate.md`).

| Model | Input | Output | One summary | With the one retry (worst case) |
| --- | --- | --- | --- | --- |
| Nova Lite ($0.06 / $0.24 per million) | $0.00021 | $0.00036 | about $0.0006 | about $0.0012 |
| A large Claude model (the cost estimate's upper bound, $4 / $20 per million) | $0.014 | $0.030 | about $0.044 | about $0.088 |

Output is most of the cost even though it is fewer tokens, so keeping the answer short (the schema
caps facts at 8) matters more than trimming the notes.

**Slice to track first: per feature.** This week there is one feature, but next week adds
questions and answers. Per-feature cost tells Dana what each part of the tool costs and is what the
daily cap protects. Per user can wait (all supervisors use the same summary), and per run comes
next for spotting retries. Each log line already has claim number, model, cost, time, outcome and
`tries`, so retries show up as extra cost per claim.

## Guardrails

### ① The guardrail on one untrusted output: schema, retry budget, fallback

The model's summary is untrusted text until it passes these checks, in this order:

1. **Refusal first** (`is_refusal`): if the model stopped for any reason other than finishing
   (`max_tokens`, `guardrail_intervened`, ...), or the answer is empty or starts with "I can't" or
   "Sorry", it is not parsed. A refusal is held back with **no retry**, because retrying a refusal
   just pays twice for the same answer.
2. **Schema and rules** (`extract_json` + `check_output`): JSON schema, counts, citations to this
   claim's notes only, numbers and amounts present in the cited note, no decision wording, no
   AS400 refs or private details, Dana's exact 250902 sentences.
3. **Retry budget: 1** (`MAX_RETRIES`). The second try gets the exact problem list appended after
   `<claim_data>` ("Your last answer failed these checks: ... Fix only these problems."), so the
   cached prefix stays the same. Both tries are billed and logged (`tries=2`). No retry if the
   daily cap is reached.
4. **Fallback:** still failing → "AI summary held back: it didn't pass our checks. The evidence
   notes below are complete." Model slow, down, no key or over the cap → "AI summary unavailable
   right now. ..." A supervisor never sees a raw error, and the desk keeps working.

Tests: `tests/test_day4_guardrails.py` (fixed by one retry, retry capped at 2 calls, refusal not
retried, cut-off answer not parsed, no retry at the cap, retry feedback placed at the end).

### ② Where a made-up answer would do real harm, and two mitigations

**Claim coverage on pre-migration claims like JVM-CL-250902.** The dwelling limit and deductible
never came over from the old system. A model asked "what's the limit?" will happily produce a
plausible number in perfectly valid JSON. A supervisor or adjuster who trusts it could misjudge a
claim, and the schema check would never notice.

Mitigations:

1. **Ground and cite:** the model may only use the claim's notes and coverage line, every fact
   cites its note, and any number or amount must appear in the note it cites. Otherwise it fails
   with "grounded: fact not supported by cited note".
2. **A sanctioned "missing" answer that the model can't override:** the coverage line says
   `NOT_MIGRATED`, never `$0`, and the exact sentences ("The dwelling limit never came over from the
   old system, so it can't be shown." / "The deductible never came over ...") come from code, not
   the model. Any other wording, or any `$0`, is held back.

A later layer: Bedrock Guardrails' contextual grounding check could flag answers not grounded in
the source, but it doesn't replace these checks.

## Project

- **"A missing figure is said, not made up":** done. See ② above. 250902 shows Dana's sentences
  with no amount in every outcome (AI, held back or unavailable), and amounts must be in the cited
  note.
- **Honest read of the system:** `docs/system-read.md` (ticket T1, approved by Dana).
