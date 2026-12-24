# Claim desk agent (Week 3)

Code: `app/modernization/claim_agent.py` and `app/modernization/claim_review.py`. Tests:
`tests/test_week3_claim_agent.py` and `tests/test_week3_claim_review.py`. Live runs and
reviews: see the top of `scripts/ask_claim_agent.py`.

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

## A person approves every write (Day 13)

Design: the run pauses before the write (LangChain `HumanInTheLoopMiddleware`, one interrupt
per proposed change), and the adjuster's decision resumes it in the same conversation.

- The one write, `change_claim_status`, can only move a claim to UNDER_REVIEW,
  EVIDENCE_REQUIRED or READY_DECISION. Approve, deny and pay are never offered to the agent.
- The access check runs before the pause, so nobody is asked to approve a change on a claim
  the asker can't see, and a malformed proposal never reaches a reviewer.
- Only an adjuster (`transition_claim`) may decide. A rejection needs a reason, and the model
  is told the reason.
- The decision is written to `agent_drafts` (who asked, who decided, when, why) and the audit
  log before the run resumes. The write tool itself refuses unless that approval is on
  record for the same request, claim, asker, reviewer and target status, so removing the pause
  can't let a write through, and a different target run under the same request id is refused.
- Every tool call is one OpenTelemetry span (`claim_agent.tool_call`) with ids and the tool name
  only: tool, actor, asker, request id, the claim number if it has the claim-number shape, and
  the outcome. A refusal adds an `agent_refused` event naming its kind, never the text sent.
  With no OpenTelemetry SDK set up the spans cost nothing; a collector can pick them up later.
- Paused runs are kept in a SQLite checkpointer (`.local/agent-checkpoints.db`), so a change
  asked for in the afternoon can be approved the next morning after a restart. Resuming a
  run that is no longer there fails loudly and changes nothing. Finishing an interrupted approval
  is refused if the claim's status changed after the approval was saved, so an approval is
  never applied to a claim that has moved on. Known limit: the check runs just before the
  write, not inside it, so a change landing in those milliseconds isn't caught; the normal
  Approve button has the same gap. The server still refuses any move the claim's current status
  doesn't allow. Closing it fully means checking inside the write itself (after Week 3).
- The status change is keyed by the server's request id, stored in the same transaction, so
  a retry or a repeated resume moves the claim once.

## The approvals page

Adjusters (anyone with `transition_claim`) see **Agent approvals** in the menu (`/approvals`).
It lists each waiting proposal with the claim number, the change in plain words, the reason
the agent gave, who asked and when, plus Approve and Reject buttons. Rejecting needs a reason.
Below that, **Recently decided** shows the last ten decisions with reviewer and reason. The page
reads `agent_drafts` only: no policyholder details, narrative or AS400 reference, and no model
call on page load. A decision goes through `ClaimDesk.review`, which resumes the paused run; if
that resume fails, the decision stays saved and a **Finish** button under Recently decided lets the same adjuster complete it.
Other roles get 403 on both the page and the form.

## Open questions for the client lead

- May an adjuster read any claim, or only claims assigned to them?
- Should a refused read be kept in the audit log, and for how long?
- May the person who asked for a status change also approve it, if they are an adjuster?
- May a reviewer edit a proposed change, or only approve or reject it? (Edit is off for now.)
- How long may paused conversations be kept, and what happens to a draft nobody decides?
