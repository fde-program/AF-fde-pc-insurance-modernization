# Team handoff: Loss Desk, weeks 1 to 3

For the Juniper Vale team that will run and change the Loss Desk after us. It says what the desk
does today, how to run and check it, what each part is for, who owns what, and what is still
open. Updated as work lands; the latest state is at the top of each section.

## What the desk does today

- **Policies and claims:** adjusters, service reps, evidence reviewers and the technical lead
  each see and do only what their role allows (see [roles-and-security.md](roles-and-security.md)).
- **Week 1, honest read of the system:** what the inherited code can and can't do
  ([system-read.md](system-read.md)).
- **Week 2, policy search:** an adjuster searches one claim's policy, in the version in force on
  the loss date, and gets the policy's own wording, never an answer
  ([policy-search-architecture.md](policy-search-architecture.md),
  [policy-search-evaluation.md](policy-search-evaluation.md)).
- **Week 3, next-request assistant (Dana's ask):** on each open claim, the Next step panel says
  what to do next and why, drafts a note the adjuster can edit or discard, and lists every
  record it read. It never approves, denies or pays. Missing items come from plain rules; a
  model may only reword the note, and code checks every word
  ([next-request-workflow.md](next-request-workflow.md)).
- **Week 3, turned-down drafts (T22, T23):** discarding a draft takes one of four reasons and
  writes one audit entry (who, when, claim, missing items, reason), never the draft text. An
  optional note of up to 200 characters is kept in its own table, `discard_notes`, shown only on
  the claim page to adjusters; the System evidence page shows the counts per reason.
- **Week 3, claim-desk agent (separate pull request):** an agent with two read tools proposes
  status changes; an adjuster approves or rejects each one on the Approvals page before
  anything is written.

## Run it and check it

```bash
uv sync --locked --group dev
uv run python -m scripts.reset_db     # fresh demo data
uv run python run.py                  # http://127.0.0.1:8765/welcome
uv run ruff check . && uv run ruff format --check . && uv run pytest
uv run python -m scripts.check_docs
```

Pick a role on the welcome page. Good demo claims: `JVM-CL-260015` (evidence waiting),
`JVM-CL-250902` (decided; dwelling limit and deductible never came over from the old system),
`JVM-CL-260014` (nothing missing).

## Where things live

| Part | Code | Tests |
| --- | --- | --- |
| Missing-item rules | `app/modernization/missing_item.py` | `tests/test_t14_missing_item.py` |
| Next-step note and its checks | `app/modernization/next_step_note.py` | `tests/test_t15_next_step_note.py` |
| Read-only suggestion, who may ask | `app/modernization/next_request.py` | `tests/test_t16_t17_next_request.py` |
| Turned-down draft audit entry, reason and note | `app/services/next_step_audit.py` | `tests/test_t22_discarded_draft_audit.py`, `tests/test_t23_discard_reason.py` |
| Offline evaluation | `app/modernization/next_request_eval.py` | `tests/test_t21_next_request_eval.py` |
| Claim page | `app/templates/claim_detail.html` | `tests/test_t18_t20_claim_page.py`, `tests/test_ux_pass_dec22.py` |

Rules that must not change without the client: coverage is read only through `coverage_view`; a
limit that never came over is shown as not migrated, never `$0`; claim 250902 keeps the client's
exact sentences; `AS400-000000` means unknown and is never matched; no policyholder details or
AS400 references go to any model or log.

## Who owns what

| Team | What they need from this |
| --- | --- |
| Claims (Dana Whitfield, Luis Ortega) | The Next step panel, the tickets in [tickets/README.md](tickets/README.md), the audit entry for turned-down drafts |
| Security (Nadia Haddad) | [next-request-access.md](next-request-access.md): every rule next to its test |
| AI platform (Kwame Asante) | Model settings, cost per note and the daily budget ([next-request-workflow.md](next-request-workflow.md)) |
| Operations | [operations.md](operations.md) and [troubleshooting.md](troubleshooting.md) |

## Open items

- Live AI run for the next-step note waits on Dana's go-ahead (T21).
- Real sign-ins: the role picker is for local demos, not production authentication.
- T13's three questions are answered (23 Dec). Luis: "two verified records" stays the only
  evidence rule, and the 14-day stuck figure stays a written, unconfirmed assumption, kept out of
  the build (T14). Kwame: name every missing item, blocking item first.
- T24, tracing a refused attempt to turn a draft down, is approved and gets built after Week 3.
