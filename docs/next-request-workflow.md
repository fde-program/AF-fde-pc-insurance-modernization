# Next-request assistant: workflow, failure paths and cost

Dana's ask (21 December 2026): find the one item still missing on a claim and draft the
next-step note. It suggests; the adjuster decides. Tickets: [T13 to T22](tickets/README.md). Demo: [on real claims](next-request-demo.md). Sending by itself: [not yet, and why](next-request-auto-send.md).

## Detailed workflow (for the team)

Each step is marked **code**, **model** or **person**. Only one step can use a model.

```mermaid
flowchart TD
    A[Adjuster opens a claim<br/><i>person</i>] --> B{Signed in, a person,<br/>has view_claim?<br/><i>code, T17</i>}
    B -- no --> B1[Same refusal as an unknown claim<br/>nothing is read]
    B -- yes --> C[Read the claim, evidence list<br/>and frozen coverage<br/><i>code, read-only</i>]
    C -- database down --> C1[Say the desk can't read it now<br/>never guess]
    C -- claim not found --> B1
    C --> D{Decided?<br/><i>code</i>}
    D -- yes --> D1[Show 'already decided'<br/>no suggestion]
    D -- no --> E[Find what's missing<br/>rules, most important first<br/><i>code, T14</i>]
    E -- unknown coverage shape --> E1[Say it can't be read,<br/>check the paper policy]
    E --> F{Anything missing?}
    F -- no --> F1[Show 'nothing missing,<br/>ready for a decision review']
    F -- yes --> G[Build the checklist note<br/><i>code</i>]
    G --> H{AI wording on and<br/>budget left?<br/><i>code</i>}
    H -- no --> J[Show the checklist note<br/>with the plain reason, T19]
    H -- yes --> I[Reword the checklist<br/><i>model: Nova Lite on Bedrock</i>]
    I -- slow, down, throttled --> I1[Retry with backoff and jitter,<br/>2 tries inside one deadline] --> J
    I --> K{Checks pass?<br/><i>code, T15</i>}
    K -- no: decision words, private details,<br/>new numbers, claim number missing,<br/>client wording changed --> J
    K -- yes --> L[AI wording + full checklist below it]
    J --> M[Adjuster edits, copies or ignores the note<br/><i>person</i>]
    L --> M
    C --> N[List every record read<br/><i>code, T16</i>]
    N --> M
    E -- limit not migrated --> O[Alert: look up the original or<br/>draft a request to underwriting<br/><i>code, T18</i>]
    O --> M
```

### Failure path for every step

| Step | What can fail | What happens |
| --- | --- | --- |
| Who is asking | Unknown person, system account, role without `view_claim` | One refusal, the same as for an unknown claim. Nothing is read |
| Read the claim | Database unavailable | "The desk can't read this claim right now." No guess (fixed 21 Dec) |
| Read the coverage | A snapshot shape we don't know | Shown as "can't be read here, check the paper policy" (fixed 21 Dec) |
| Coverage value | Generation-1 value of 0 | "Not migrated", never $0, with the two next steps (T18) |
| Find what's missing | A new claim status or evidence status with no rule | Safe default: "isn't one the desk knows, check it by hand" (fixed 21 Dec) |
| Model call | Slow, down, throttled (429), server error (5xx) | Retry with backoff and jitter, 2 tries inside one deadline, then the checklist note with the reason |
| Model call | Bad request (4xx), no key, no price for the model | No retry. Checklist note with the reason |
| Model call | Daily budget used up | No call. Checklist note with "today's AI budget is used up", counted per day |
| Model reply | Cut off, refusal, decision words, private details, invented numbers, client wording changed | Held back, never shown. Checklist note with "held back by our checks" |
| Model reply | Leaves out a missing item | Can't hide it: the full checklist always shows under the AI wording |
| Adjuster | Wants to act on the note | The note is a draft. Nothing is saved or sent from the panel |

### Gaps found by walking each step

1. A database outage in the assistant had no plain message. Fixed 21 Dec.
2. An unknown coverage shape raised an error in the assistant. Fixed 21 Dec. (The coverage block
   above the panel still relies on `coverage_view`; that is existing behaviour, unchanged.)
3. A new claim or evidence status had no default rule. Fixed 21 Dec.
4. Open with Dana and Kwame (T13): required evidence types by loss type, and when a claim
   counts as stuck.

## Client view (for Dana)

```mermaid
flowchart LR
    A[Adjuster opens a claim] --> B[The desk checks status,<br/>evidence and coverage]
    B --> C[It says what to do next,<br/>then any follow-ups]
    C --> D[It drafts the next-step note<br/>and shows what it read]
    D --> E[The adjuster sends it,<br/>edits it or discards it]
```

It suggests; the adjuster decides. It never approves, denies or pays, never gives itself more
access, and shows every record it read.

## Cost

Finding what's missing is plain code: **$0 per claim**. The claim page uses the checklist note
from the rules, so opening a claim costs nothing. Only the optional AI wording (T15) calls a
model: Amazon Nova Lite on Bedrock at $0.06 per million tokens read and $0.24 per million
written (list price; check before any real spend).

| Per note | Reads | Writes | Cost |
| --- | --- | --- | --- |
| Worst case: the most items, and the reply runs to the 1,200-token cap | about 500 tokens | 1,200 tokens | about $0.00032 |
| Typical, from our test notes | about 400 tokens | about 120 tokens | about $0.00005 |

| Notes a month | Worst case | Typical |
| --- | --- | --- |
| 10,000 (a small carrier) | about $3 | about $0.50 |
| 1 million | about $320 | about $53 |
| 20 million (a very large carrier) | about $6,400 | about $1,060 |

Ways to keep it lower: word the note only when the adjuster asks for it (today's choice: the
page makes no call), cap the reply at 300 tokens since a note is at most 700 characters, and keep
the daily budget cap. The worst case is what we quote; the typical figure is what testing shows.
