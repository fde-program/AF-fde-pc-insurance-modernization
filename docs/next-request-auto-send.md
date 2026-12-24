# Should the assistant send requests by itself?

Dana asked (21 December 2026) whether, once it's good enough, the assistant could send requests
on its own. **Our answer: not yet. It drafts, and the adjuster sends.** Here is why, and what would
have to be true before we change that.

## What would change

| | Today: the adjuster sends | If the assistant sent by itself |
| --- | --- | --- |
| **The customer** | Gets one request, written by someone who has read the claim. | Could get a request that is wrong, repeated, or asks for something they already sent. Old-system claims make this likely: claim 250902 has no dwelling limit or deductible, and a draft must never guess them. |
| **The audit trail** | Every request has a named person behind it. Turned-down drafts are recorded too (T22). | Requests would come from a system account. The audit log would show *that* something was sent, but nobody would have decided it should be. |
| **Who is accountable** | The adjuster who sent it. | Nobody clearly. If a request upsets a customer or delays a claim, there is no one to ask why. |
| **The partner claims** | The adjuster sees the claim came through the partner connection and asks the policyholder. | The assistant only knows the partner system account. It could send the request to the wrong place, or to nobody. |

## Why "not yet" and not "never"

The assistant already finds the missing item the same way every time, and we can prove it (T21). What
we can't prove yet is that a request sent with no one reading it first is always right for the
customer. Luis's rule for every ticket also applies here: a person stays accountable.

## What would have to be true first

1. **Numbers from real use.** For a few weeks, we count how often adjusters send the draft as is,
   edit it, or turn it down (T22 already records turn-downs). If adjusters still edit most drafts,
   it isn't ready.
2. **One click, still a person.** The next step is a "send" button the adjuster presses, using the
   same approve-or-reject pattern as the claim agent's Approvals page. The person stays named.
3. **Never for some claims.** No automatic requests on decided claims, old-system claims with
   missing figures, or claims whose reporter we don't know (partner claims today).
4. **Limits and a stop switch.** At most one request per claim per day, and a switch that turns
   sending off at once.
5. **Dana and Nadia sign off**, in writing, on the customer wording and on what goes in the audit
   log.

## In short

The assistant saves the adjuster the checking and the typing. Pressing send stays with a person
until the numbers show it's safe, and even then only for the claims where a mistake can't happen.
