# What one storm claim costs (T34)

Written by `uv run python -m scripts.storm_cost`. Only the photo look calls a model; every
other step is plain code. Token counts come from the store's call log (one row per call, each
try counted), and the runner's own per-claim spend is kept the same.

| Claim | Jobs (reruns) | Model calls (retries) | Tokens in / out | Photos looked at | Cost | Cheap model only? |
| --- | --- | --- | --- | --- | --- | --- |
| RB-7801 | 4 (3) | 3 (0) | 5,400 / 300 | 3 | $0.00040 | sent to a person |
| RB-7802 | 4 (3) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | sent to a person |
| RB-7803 | 4 (3) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | sent to a person |
| RB-7804 | 4 (3) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | sent to a person |
| RB-7805 | 3 (2) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | sent to a person |
| RB-7806 | 4 (3) | 3 (0) | 5,400 / 300 | 3 | $0.00040 | sent to a person |
| RB-7807 | 5 (4) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | sent to a person |
| RB-7808 | 3 (2) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | sent to a person |
| RB-7809 | 3 (2) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | sent to a person |
| RB-7810 | 5 (4) | 3 (0) | 5,400 / 300 | 3 | $0.00040 | sent to a person |
| RB-7811 | 5 (4) | 2 (0) | 3,600 / 200 | 2 | $0.00026 | cheap model only |
| RB-7812 | 3 (2) | 4 (0) | 7,200 / 400 | 4 | $0.00053 | sent to a person |

- How measured: a fake run, not a real bill: the 12-claim replay plus both RB-7811 replies, with a fake model reporting a fixed 1,800 tokens in and 100 out per call (the T34 estimate), priced as if Nova Lite had made every call: an estimate, not measured. The run pretends the labels were checked on known answers (they are not yet; until then the real graph makes no photo call at all and costs $0), so the last column only means something after a real known-answer run.
- Prices: each call at its own model's list price (this run's calls priced as us.amazon.nova-lite-v1:0); us.amazon.nova-lite-v1:0 is $0.06 per million tokens in, $0.24 out (checked 2026-12-27). A model with no price shows unknown. Plain-code steps cost nothing.
- Total for these 12 claims: $0.00383; 12 of them made model calls.
- Average per claim: $0.00032. A storm of 100 claims at that average: $0.03190.
- Worst case per claim at the 20,000-token cap (all of it priced as output): $0.0048; 100 claims all at the cap: $0.48.
