# Claim desk agent (Week 3)

Code: `app/modernization/claim_agent.py`. Tests: `tests/test_week3_claim_agent.py`.
One live run: `uv run --env-file .env python -m scripts.ask_claim_agent JVM-CL-260014`.

## Why an agent

Adjusters ask open questions like "where does this claim stand and what's still missing?",
and what to read next depends on what the last read returned: a claim waiting on evidence
needs its evidence list, while a decided claim may only need its status and frozen coverage.
That choice of next step is what the agent loop is for. A request that never changes shape,
such as "show the status of claim JVM-CL-260014", is better served by the plain claim page,
which is cheaper, faster and fully testable.

## What it can do today

Two read tools, nothing that writes:

| Tool | Returns | Never returns |
|---|---|---|
| `get_claim_status` | status, loss type, incident and decision dates, verified evidence count, frozen coverage via `coverage_view` | policyholder name or address, claim narrative, decision reason, AS400 reference |
| `list_claim_evidence` | each record's number, category, status, dates, whether a checksum is on file | evidence text |

- The person asking comes from the sign-in as runtime context, never from a tool argument.
- Deny by default: unknown people, system accounts and roles without `view_claim` are refused
  before any claim is read, with the same words used for a claim that doesn't exist.
- A generation-1 limit of 0 comes back as not migrated. Code (not the model) makes sure the
  final reply holds the client's exact sentence, adding it if the model reworded it.
- If the database is unavailable the tool says so, and the model is told not to guess.

## Open questions for the client lead

- May an adjuster read any claim, or only claims assigned to them?
- Should a refused read be kept in the audit log, and for how long?
