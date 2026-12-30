# Storm review graph (printed from the code)

Written by `uv run python -m scripts.storm_graph` from `app/storm_pipeline/graph.py`; a test
(`tests/test_storm_graph.py`) fails if this drawing and the code disagree. Dotted arrows are
conditional edges; "decided?" and "held?" are conditional edges out of `load` and `hold_check`.
`photo_facts` fans out one `photo_look` per photo with `Send` (at most 4 at a time). A `return`
job goes `load`, `hold_check`, the named step, `write_findings`. Limits set on the compiled
graph: `recursion_limit` 25, `max_concurrency` 4.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	load(load)
	hold_check(hold_check)
	photo_gate(photo_gate)
	reported_part(reported_part)
	photo_facts(photo_facts)
	photo_look(photo_look)
	complete(complete)
	paper_checks(paper_checks)
	history_checks(history_checks)
	instruction_check(instruction_check)
	report_match(report_match)
	limits(limits)
	needs_person(needs_person)
	request_draft(request_draft)
	write_findings(write_findings)
	send_request(send_request)
	__end__([<p>__end__</p>]):::last
	__start__ --> load;
	complete -.-> paper_checks;
	complete -.-> write_findings;
	history_checks -.-> instruction_check;
	history_checks -.-> write_findings;
	hold_check -.-> __end__;
	hold_check -.-> complete;
	hold_check -.-> history_checks;
	hold_check -.-> instruction_check;
	hold_check -.-> needs_person;
	hold_check -.-> paper_checks;
	hold_check -.-> photo_facts;
	hold_check -.-> photo_gate;
	hold_check -.-> report_match;
	instruction_check -.-> report_match;
	instruction_check -.-> write_findings;
	limits -.-> needs_person;
	limits -.-> request_draft;
	load -.-> __end__;
	load -.-> hold_check;
	needs_person --> request_draft;
	paper_checks -.-> history_checks;
	paper_checks -.-> write_findings;
	photo_facts -.-> complete;
	photo_facts -.-> photo_look;
	photo_facts -.-> write_findings;
	photo_gate --> reported_part;
	photo_look --> complete;
	report_match -.-> limits;
	report_match -.-> write_findings;
	reported_part --> photo_facts;
	request_draft --> write_findings;
	write_findings --> send_request;
	send_request --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
