# T17: Suggests only, never more access

## User story

As Kwame, I want proof that the assistant can't decide a claim or widen its own access, so that
I can let adjusters use it.

## Status

Done (21 Dec): `app/modernization/next_request.py`, tests in
`tests/test_t16_t17_next_request.py`. Nadia's one-page summary, with the test for each rule, is
[next-request-access.md](../next-request-access.md), emailed to her on 21 Dec.

## Done when

- [x] The assistant's tools only read. It has no tool to approve, deny, pay or change status.
- [x] Who is asking comes from the sign-in, never from the model or a tool argument.
- [x] Deny by default: an unknown person, a system account or a role without `view_claim` is
      refused before any claim is read.
- [x] The tool list is fixed in code. A test proves a request (or a prompt) asking for more
      tools or another role changes nothing.
- [x] Nadia gets a one-page summary of the above to check.

## Working assumption

Nadia (21 Dec) couldn't settle whether anything more needs checking before adjusters use it, and
asked for a working assumption. Assumption: the rules in
[next-request-access.md](../next-request-access.md) are enough for adjusters to use the panel,
because it only reads, has no submit button and sends no private details to the model. If Nadia
asks for more checks, they become a new ticket before the live Bedrock run.
