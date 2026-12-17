# T11: Every answer opens the exact passage

## User story

As the coverage review lead, I want every result to link to the exact policy document and passage
it came from, so that I can check it in one click instead of hunting through a whole policy.

## Status

Done (17 Dec): built, tested and in the Week 2 pull request [#29](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/29).

## Background

Tomás said citations must open the exact document and passage, not a generic policy page. Each
chunk already keeps its document id and section, so the link can point straight at it.

## Done when

- [x] Every result shows the document id (like JVM-DOC-HO-20481-2026), the section heading and the
      passage text.
- [x] Clicking it opens that document scrolled to that passage, with the passage highlighted.
- [x] If the document was later replaced, the page says which version this is and why it's the one
      used (in force on the loss date).
- [x] A test checks that each citation's passage really is in the document it names.
- [x] Policyholder details on the declarations page stay withheld in what we show and log.
- [x] Only signed-in desk users can open the documents, the same as claims.

## Not in this ticket

Editing documents or showing documents for policies the user has no claim on.

## Pointers

Chunks carry `doc_id`, `section` and `sections` (`app/modernization/chunking.py`). Follow the
existing route and auth pattern in `app/routes/` and `app/auth.py`.
