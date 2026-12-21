# T16: Show what it looked at

## User story

As Dana, I want to see what the assistant read before it made a suggestion, so that my
adjusters can check it and trust it.

## Status

Done (21 Dec): `app/modernization/next_request.py` lists every record it read;
tests in `tests/test_t16_t17_next_request.py`. Codex review pending.

## Done when

- [x] Every suggestion lists the records it read: the claim status, which evidence records, and
      the frozen coverage lines, each with its number and date.
- [x] The list comes from what the code actually read, not from the model's own account.
- [ ] Each record in the list opens the same record on the claim page.
- [x] The list never shows evidence text or anything the asker isn't allowed to see.
