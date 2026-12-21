# T17: Suggests only, never more access

## User story

As Kwame, I want proof that the assistant can't decide a claim or widen its own access, so that
I can let adjusters use it.

## Status

Not started (21 Dec).

## Done when

- [ ] The assistant's tools only read. It has no tool to approve, deny, pay or change status.
- [ ] Who is asking comes from the sign-in, never from the model or a tool argument.
- [ ] Deny by default: an unknown person, a system account or a role without `view_claim` is
      refused before any claim is read.
- [ ] The tool list is fixed in code. A test proves a request (or a prompt) asking for more
      tools or another role changes nothing.
- [ ] Nadia gets a one-page summary of the above to check.
