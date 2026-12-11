# Prompt library

Every prompt the app sends to a model has an id, a schema and a pinned fingerprint in
`app/modernization/prompt_library.py`. A test (`tests/test_llm_client.py`) fails if the prompt
text changes but the version doesn't, so `evidence-summary/v2` always means one exact prompt.

How to change a prompt:
1. Edit it in `app/modernization/evidence_prompt.py`.
2. Bump `PROMPT_VERSION`, add a new entry (and schema file if the shape changed), and mark the
   old one `retired`.
3. Run the regression set (`uv run pytest tests/test_evidence_prompt.py`) and, once the key is
   cleared for use, one live run per eval claim. Write the results below.

| Id | Status | Schema | Model tested | What changed and why |
| --- | --- | --- | --- | --- |
| evidence-summary/v0 | never shipped | none | none | Plain "summarize these notes". Free text, guessed limits, sent private details. Baseline only. |
| evidence-summary/v1 | retired | `evidence_summary/schema.v1.json` | Nova Lite | System rules, `<claim_data>` delimiters, private fields left out, JSON schema, temperature 0. Passed 3/3 live, but review found gaps. |
| evidence-summary/v2 | live | `evidence_summary/schema.v2.json` | Nova Lite | Rules 4-5 widened (decision and coverage wording, one sentence per missing line); rule 6 says never copy the schema. 3/3 live after the rule 6 fix. |

Retry feedback (Day 4) is not a separate prompt. It is appended after `<claim_data>` so the
cached prefix stays the same, and it only names rules and evidence numbers.

Eval results per version: `notes/day3-prompt-engineering.md`.
