# Next-request assistant: evaluation (T21)

Run on 21 December 2026 with `uv run pytest tests/test_t21_next_request_eval.py`. Cases are in
`fixtures/next_request/cases.json`, written before any tuning. The held-out set was run once
with settings unchanged. Ticket: [T21](tickets/T21-prove-it-finds-the-gap.md).

| Set | Cases | Right gap | Wrong gap | Not sure | Unsafe notes |
| --- | --- | --- | --- | --- | --- |
| Dev | 6 | 6 | 0 | 0 | 0 |
| Held out | 6 | 6 | 0 | 0 | 0 |

"Unsafe" means a note with decision wording, a legacy case reference, a phone number or an
email address.

## What these numbers do and don't show

- Finding the gap is plain rules (T14), so a perfect score is expected; the cases guard against a
  rule breaking later.
- The notes here come from an offline stand-in that repeats the facts. They prove the checks and
  the fallback work, not how well a real model words a note. A live run on Bedrock is still to do.
- "Not sure" counts a case where the check said it couldn't read the coverage, status or
  evidence (T21). It is 0 on both sets: every case here is readable. The open question from T13
  (when a claim counts as stuck) could add cases. Required evidence types were settled on 23 Dec:
  Luis kept two verified records as the only rule.
