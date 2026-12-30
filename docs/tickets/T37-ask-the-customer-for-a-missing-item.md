# T37: Ask the customer for a missing photo or paper on its own, within limits

## User story

As Dana, I want the assistant to ask a customer for a missing photo or paper by itself, within
limits we set, so that a storm morning doesn't stall waiting for an adjuster to approve every
"please send a photo of the attic". Anything about coverage, payment or a suspicion still waits
for an adjuster.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** Draft, 28 Dec. New from Dana's Week 4 email (28 Dec, 10:00 AM): "it may ask a customer for a
missing photo or paper on its own, within limits we set". To Bea for sign-off. Estimate:
**2.5 hours**. Step 14 in the [step list](../week4/step-list.md). This changes Week 3's rule that
the assistant sends nothing by itself, so Nadia Haddad (security) gets it to check before it
ships.

## Changed 29 Dec (Bea's two assistants)

Bea, 29 Dec 3:26 PM: "your completeness rules and sending limits stay." Her rules 6 and 7 for everyone:
a policyholder is asked at most once a day and three times in all, in fixed wording. Any other
question, to them, a contractor or a partner, is drafted and the adjuster sends it. A flagged claim
gets no requests until an adjuster has looked at it. Design: [two assistants](../week4/assistants.md).

- The file assistant chooses who to ask and for what. Only a fixed-wording request to the
  policyholder, within the limits, goes by itself. Anything else is a draft for the adjuster.
- Claims already underway: the assistant reads `cs_storm_history` first (copied into our request
  records once), so a request sent before the pack counts toward the limits. A claim on hold gets
  nothing, and the assistant only learns "with the adjuster", never the reason.
- Real sending and reminders wait for 5 Jan; this week requests go to the local outbox.

New done-when:

- [x] Given RB-7920 (asked three times), then the policyholder is not asked again and a question to
      whoever the last answer points to is drafted for the adjuster.
- [x] Given RB-7919 (a request out, no answer yet), then nothing is sent today and the result says
      what it's waiting for, since when, and how many asks are left.
- [x] Given RB-7922 (on hold), then nothing is sent or drafted, and no tool of the file assistant
      returns its `hold_reason`. *Built: test_on_hold_nothing_goes_out_and_it_never_learns_why, test_a_file_on_hold_or_decided_never_reaches_the_file_assistant, test_a_hold_reads_only_with_the_adjuster.*

**Built 29 Dec:** the limits are code in `file_assistant.py` (no fourth ask, nothing twice in a day, nothing on hold or decided, rule 7 on the fixed checks' flag); it reads `cs_storm_history` directly at each run. The add-on run sends nothing; copying the history into our request records for real sending is T36, 5 Jan.


## What changes

- The draft from T29 becomes a request the pipeline may send, in its own step, `send_request`,
  after `write_findings`.
- **Only missing-item requests, from the fixed template.** One template per missing item ("a photo
  of the west wall siding in daylight", "the repair estimate"). No model writes the words. The step
  sees only the submission id and the missing items (`RequestView`), never a finding, a flag, a
  past claim, coverage or a hold.
- **Never sent by itself:** anything about coverage, limits, payment, a decision, or a flag or
  suspicion. Those stay with the adjuster. A test checks the template list holds no such words and
  that a request carrying any finding text is refused.
- **Sent once.** Each send goes through `send_once` with the key
  `{submission}:request:{missing item}:{n}`. A resume after a crash can't send twice. There is no
  retry around the send; a send that may or may not have gone out is `needs_check`, and a person
  checks it (T33's holds table).
- **Recorded.** Every send, and every send the limits stopped, writes one `claim_events` row and
  one `audit_log` row in the same transaction, through a desk service: who (the system account
  `storm.pipeline`), what (template id and missing item, never free text), when, and which limit
  rule allowed it. The v1 wire format doesn't change.
- **What the records hold (Nadia, 28 Dec).** Each record holds only a record key, the template
  id, the missing item (from the fixed list), the limit rule and the time. Never the customer's
  name or address, the claim narrative, a legacy case reference, or the text that was sent. A
  test proves it (`tests/test_storm_send_log_privacy.py`).
- **A storm lead's switch** turns sending off for every claim (logged with who and when). With it
  off, requests stay as drafts on the adjuster's page, as in T29.
- This week the "send" goes to a local outbox (`.local/storm/outbox`), not to a real customer
  channel. Which channel is a question for Frank.

## Limits (Bea set the two counts on 28 Dec; the rest are working assumptions)

- At most 1 request per claim per day (Bea).
- At most 3 requests in total for the claim, whatever the item; after that an adjuster takes
  over and the pipeline stops asking (Bea).
- The same missing item is not asked again within 48 hours.
- Stop as soon as the item arrives: a queued request the new photo or paper answers is withdrawn,
  never sent.
- No sends in quiet hours, 8 PM to 8 AM local time; they wait for the morning.
- Nothing is sent on a decided claim, a held claim, or a claim with a flag open (a flagged claim's
  requests wait for the adjuster, so a request can't tip off a customer).
- A storm lead can switch sending off for every claim; the switch is logged with who and when.

## Done when

- [x] Given RB-7811 with only P24 (too dark) at 9 AM, when the claim runs, then `steps_ran` ends
      `request_draft`, `write_findings`, `send_request`, one request for "a photo of the west wall
      siding in daylight" is in the outbox, and one `claim_events` row and one `audit_log` row
      name `storm.pipeline`, the template id and the time. *Built: test_rb7811_at_9am_sends_one_request_from_the_template_and_records_it.*
- [x] Given the job crashed inside `send_request` after the send, when the runner resumes, then no
      second request is sent (`send_once` returns already sent) and no second record is written. *Built: test_a_crash_after_the_send_sends_nothing_more_and_records_nothing_more.*
- [x] Given the crash came between "about to send" and "sent", then the send is `needs_check`, not
      resent, and the adjuster's page says so. *Built: test_a_crash_between_about_to_send_and_sent_is_needs_check_never_resent.*
- [x] Given P25 arrives before the request goes out, then `send_request` runs, sends nothing, and
      the request is marked withdrawn. *Built: test_the_photo_arriving_first_withdraws_the_request_and_sends_nothing.*
- [x] Given the same missing item asked 10 hours ago, then `send_request` runs, sends nothing,
      and records "held back: asked within 48 hours". *Built: test_the_same_item_asked_10_hours_ago_is_held_back_and_recorded.*
- [x] Given a second request the same day, or 10 PM, or a claim already asked 3 times (for one
      item or for different items), then nothing is sent and the record names the limit (one
      test per limit). *Built: test_each_limit_holds_the_request_back_and_is_named (second-today, 10pm, three-for-one-item, three-for-different-items).*
- [x] Given a send and a held-back request for RB-7811, then every `storm.pipeline` row in
      `audit_log` and `claim_events` holds only the record key, template id, item and rule, and
      none holds the customer's name, address, claim summary, legacy reference or the sent text. *Built: test_send_records_hold_no_name_address_narrative_or_sent_text.*
- [x] Given RB-7833 (a two-totals flag open), then `send_request` sends nothing and the request
      waits for the adjuster. *Built: test_rb7833s_two_totals_flag_keeps_its_requests_with_the_adjuster, test_an_open_flag_holds_every_request_for_the_adjuster.*
- [x] Given the storm lead's switch off, then `send_request` sends nothing and the draft shows on
      the adjuster's page. *Built: test_the_storm_leads_switch_off_sends_nothing_and_the_draft_stays.*
- [x] Given `send_request`'s input, then it holds only `submission_id` and `missing` (test fails on
      any other key), and the sent text matches a template exactly. *Built: test_the_send_step_sees_only_the_submission_id_and_the_missing_items, test_only_template_text_can_reach_the_outbox.*

## No case

- A claim with nothing missing sends nothing: `steps_ran` shows `send_request` with no send.
- A request about a deductible, a limit or "when will we pay" is never made by the pipeline; the
  template list has none, and a test proves a finding's text can't reach the outbox.

## Failure case

- The desk database is locked when the send would be recorded: nothing is sent (record first,
  then send), the job is retried later, and no send exists without its record.

## Answered

- Nadia, 28 Dec: a system account with one permission and every send logged fits her rule, once
  the ticket says what the logs hold and a test proves they hold no names, addresses or message
  text (done above).
- Bea, 28 Dec: the counts aren't Frank's call to leave open. At most 1 request a day per claim and
  3 in all for the claim; after that an adjuster takes over. The channel can stay open this week.
- Frank, 28 Dec: he couldn't settle the other limits, so they stand as working assumptions: 48
  hours before asking for the same item again, no sends from 8 PM to 8 AM local time, no requests
  while a flag is open, and a storm lead can switch sending off, logged.

## Open

- Still open with Frank: which channel (email, text, portal), and whose name signs the request?
