# Day 2: model selection and resilient calls

Feature I picked: the morning evidence summary for claim supervisors (Dana's week 1 ask).
Right now the app only has the contractor's placeholder, `DeterministicSummaryGateway` in
`app/modernization/local_baseline.py`. It just keeps the first N words of the notes and calls it a summary.

## 1. Model scorecard (3 candidates)

Weights are what I'd defend to Dana. Data residency is a gate, not just a score:
policyholder details and AS400 case refs can't go to a model at all, and the claim data has to stay in our AWS account.

| Axis (weight) | Claude Haiku on Bedrock | Claude Sonnet on Bedrock | Open-weight model self-hosted (Llama class) |
| --- | --- | --- | --- |
| Data residency / compliance (gate + 25%) | 5 - stays in our AWS account | 5 - same | 5 - stays in our network |
| Capability (25%) | 3 - fine for short summaries, may miss nuance in long note sets | 5 - handles long, messy evidence notes | 3 - ok, needs more prompt work and testing |
| Cost at volume (20%) | 5 | 3 | 3 - cheap per call but we pay for GPUs all the time |
| Latency (15%) | 5 | 4 | 3 |
| Context window (10%) | 4 | 4 | 3 |
| Tooling / ecosystem (5%) | 5 - Bedrock Converse, same SDK | 5 | 2 - we run and patch it ourselves |
| **Weighted** | **4.4** | **4.35** | **3.45** |

Pick: **Haiku as the default, Sonnet only for the hard claims** (lots of notes or conflicting evidence).
That's the cascade idea from today. I'd confirm it with a small eval set first: 10-20 real claims with summaries
a supervisor says are good, run against both.

Keep it swappable: the repo already has a `ModelGateway` protocol in `app/modernization/contracts.py`,
so a Bedrock gateway can sit next to the placeholder and switching is a config change.

## 2. Interactive vs batch

The morning summary is **batch**. Nobody is sitting there waiting for it. Supervisors want it ready when they start.
So: run it overnight / early morning for every open claim (Bedrock batch or a queued job), store the result,
and the screen just reads it. On a surge morning (queue doubles) the batch just runs longer, the desk doesn't wait.

If later someone asks a follow-up question about one claim on screen, that part is **interactive**, so stream it.

## 3. Resilient-call checklist (one model call from the summary job)

- **Timeout:** about 30s per call for batch, 10s for anything a person is waiting on. Never wait forever.
- **Retry policy:** retry only 429 (ThrottlingException) and 5xx (ServiceUnavailableException), not 400 or 401.
  Exponential backoff with jitter (1, 2, 4, 8s + random), max 4 tries. Use the SDK standard retry mode.
  For 503 on busy hours, use a cross-Region inference profile.
- **Idempotency:** key = claim number + evidence version + date. If the job retries or runs twice,
  it overwrites the same summary instead of making a second one.
- **Fallback:** if all tries fail, keep yesterday's summary marked "not refreshed" or show the plain notes.
  Never a raw error on the supervisor's screen, and the desk keeps working.
- **Logging:** log the claim number, status and timing only. No note text, no policyholder details, no AS400 refs.
