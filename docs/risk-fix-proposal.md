# Fixing the risks we found: a proposal

For Dana Whitfield, 23 December 2026. In our [honest read](system-read.md) we promised fixes for
every risk, plus the work hand-out gap, each with rough effort so you can prioritise. Here they
are. We checked each risk again against today's code, because some work since Week 1 touched
them, and re-ran risks 3, 4, 5, 7 and 11 on a scratch copy of the sample desk. File names are
for your technical team; you can skip them.

## The short version

- **Twelve risks:** three most urgent, two high, five medium, two low. **None is fully fixed
  yet.** Two are partly fixed: system accounts can no longer use the web desk, and the home
  screen now lists every open claim. The rest are as we found them.
- **Three things can happen today, with no code:** turn off the sample-data reload on the live
  desk, confirm its two secret keys are set, and keep it reachable only inside your network. That
  takes most of the sting out of the urgent three while the real fixes are built.
- **Real sign-in is the biggest piece** (one to two weeks) and needs your IT team to say which
  company sign-in to use. Every other fix is a day to a week.
- **All twelve together:** roughly six weeks of work for one engineer, or about three for two,
  done in the order suggested below.
- **We need a few decisions from you,** listed at the end. Most are about how your team works,
  not about technology.

Effort: **S** is up to a day, **M** is two to five days, **L** is one to two weeks.

| # | Risk | How serious | Today (checked 23 Dec) | Effort | Who decides |
| --- | --- | --- | --- | --- | --- |
| 1 | No real sign-in | Most urgent | Partly fixed | L | You, and your IT team |
| 2 | Built-in default keys | Most urgent | Open | S | Whoever runs the live desk, with the partner |
| 3 | Start-up can wipe every record | Most urgent | Open | S | Whoever runs the live desk |
| 4 | Approvals checked against the wrong limit | High | Open | M | You and your claims leads |
| 5 | One person can sign off all the evidence | High | Open | S to M | You |
| 6 | No way to hand out work | Medium | Partly fixed | M | You |
| 7 | Made-up legacy references repeat | Medium | Open | S to M | Your payments team |
| 8 | Claims with no usable limit skip the check | Medium | Open | S | You |
| 9 | A claim ready for decision can't go back | Medium | Open | S | You |
| 10 | Changed partner resends are thrown away | Medium | Open | M | You |
| 11 | Evidence can be added to a decided claim | Low | Open | S | You |
| 12 | Payment instructions wait for someone to send them | Low | Open | S | Your payments team |

## The most urgent three

### 1. There's no real sign-in

- **Today:** anyone can still open the desk, pick any person, including the adjuster, and approve
  payments with no password (`app/routes/web.py`, `set_session`). The desk remembers the choice
  in a cookie that holds only the person's name tag, which anyone can type in by hand
  (`app/auth.py`, `current_actor`).
- **Fixed since Week 1:** system accounts, such as the partner connection, can no longer be
  picked or used on the web desk (`app/auth.py`, `is_person`; tested in
  `tests/test_system_account_no_web.py`). Pretending to be the partner feed through the feed itself
  is still possible while the default key is in use; that's risk 2.
- **Proposed fix:** connect the desk to your company sign-in, so each person signs in as
  themselves and their desk role comes from a list your team keeps. Sessions end after the working
  day and can be cut off when someone leaves. The desk already checks every action against the
  role on the server, so this is about proving who the person is.
- **Until then (no code):** keep the live desk reachable only from inside your network.
- **Effort:** L, once we know which sign-in system to use.
- **Who decides:** your IT team picks the sign-in system; you decide who gets which role.

### 2. Built-in default keys

- **Today:** unchanged. If the two secret keys aren't set, the desk falls back to ones written in
  the code (`app/config.py`). The form tokens that block forged submissions are on every form
  that changes something (`app/auth.py`, `csrf_token`; tested in `tests/test_security.py`), but
  they're made from that first key, so with the default anyone with a copy of the code can make
  valid ones. The partner feed checks the second key (`app/routes/api_v1.py`).
- **Proposed fix:** the desk refuses to start anywhere but a developer's machine if either key is
  missing or still the built-in one. Before that, one question to whoever runs the live desk:
  are both keys set to private values? If not, set new ones. A new form key just signs everyone
  out once. A new partner key has to reach the partner the same day; the 2019 format doesn't
  change, only the key value.
- **Effort:** S, plus a day agreed with the partner if their key has to change.
- **Who decides:** whoever runs the live desk, and your contact at the partner.

### 3. Start-up can wipe every record

- **Today:** unchanged, and a little worse than we wrote. Each time the desk starts, it reloads
  its sample data (`app/main.py` calls `seed_database` in `app/seed.py`) unless the setting
  `LOSS_DESK_SEED=0` is used. It erases every claim, note and audit entry when the sample data's
  version mark differs from the one stored, **and also when no mark is stored at all**, so a live
  database set up any other way is erased the first time the desk starts. We saw both on a
  scratch copy. By accident, once the AI assistant has saved a draft, the erase fails halfway and
  is undone, so the desk refuses to start instead: an outage rather than a loss, and not a
  safeguard anyone should rely on.
- **Today, no code:** set `LOSS_DESK_SEED=0` on the live desk and take a backup. Check F1 in
  [the live data checks](live-data-checks.md) shows whether your live database carries the
  sample-data mark.
- **Proposed fix:** sample data is loaded only by a command run on purpose on a developer's
  machine, never at start, and that command refuses to run on a database holding real claims.
- **Effort:** S.
- **Who decides:** whoever runs the live desk, for the setting. No business decision needed.

## High

### 4. Approvals are checked against the wrong limit

- **Today:** unchanged. The approval amount is checked against the largest limit on the claim
  (`app/services/claims.py`, `_check_frozen_limit`, using `max_limit_usd` in
  `app/legacy/coverage.py`), because the desk doesn't record which coverage a loss falls under.
  The $100,000 garage roof approval we described would still go through against the $420,000
  dwelling limit instead of the $42,000 other-structures limit.
- **Proposed fix:** the adjuster picks the coverage the loss falls under (dwelling, other
  structures, and so on) before deciding, and the approval is checked against that limit. The
  choice is saved in the claim's history and audit log. The payment instruction format stays as
  it is.
- **Effort:** M. A few existing automated checks lock in today's largest-limit behaviour and are
  updated on purpose as part of this.
- **Who decides:** you and your claims leads: is the deductible taken off before the check, and
  when an amount is over the limit, is it refused, or allowed with a second person's sign-off?

### 5. One person can sign off all the evidence a decision needs

- **Today:** unchanged. An evidence reviewer can verify notes they added themselves
  (`app/services/evidence.py`, `review`, doesn't look at who added the note), and the move to
  "ready for decision" only counts two verified notes, whoever verified them
  (`app/services/claims.py`, `transition`).
- **Proposed fix:** nobody can verify a note they added. If you want it stricter: the two notes a
  decision needs must come from at least two different people.
- **Effort:** S for the first rule, M with the stricter one.
- **Who decides:** you. Worth checking it works for a small weekend team.

## Medium

### 6. There's no way to hand out work

- **Today, partly fixed:** "Open work" on the home screen now lists every open claim, ready for a
  decision first, then the oldest, and leaves decided claims out (`app/repositories.py`,
  `dashboard`; tested in `tests/test_monday_fixes.py`). It shows the first 50; the Claims page
  lists them all.
- **Still open:** every new claim still goes to the same adjuster, written into the code
  (`app/services/claims.py`, `_create_claim`). Nobody can reassign a claim, and assignment isn't
  recorded in the claim's history. So the morning hand-out you described still happens outside
  the desk.
- **Proposed fix:** a supervisor hands out and reassigns claims from Open work, one or several at
  a time. Each assignment is saved in the claim history and audit log. Adjusters get a "my
  claims" view, and the 50-claim cap goes, so a wind-event queue fits.
- **Effort:** M.
- **Who decides:** you: who hands out work (none of today's four roles is a supervisor), and
  whether new claims start unassigned or follow a simple rule.

### 7. New claims get made-up legacy references that repeat

- **Today:** unchanged. The reference is built from the last three digits of the claim number
  (`app/services/claims.py`, `_create_claim`), so it repeats. On a scratch copy we added 203 new
  claims and claim 260219 got the same reference as claim 260014.
- **Proposed fix:** new claims get a reference that can never repeat and can't be mistaken for a
  real one from the old system. The payment instruction format stays the same; only the value
  changes. Existing repeats on decided claims stay as they are; checks B2 and B3 in
  [the live data checks](live-data-checks.md) list them for your payments team.
- **Effort:** S to M, once your payments team agrees what the new references look like.
- **Who decides:** your payments team, and whoever matches payments back to claims.

### 8. Claims with no usable limit skip the limit check

- **Today:** unchanged. When a claim has no limit the desk can read, the approval goes through
  and the audit log notes it wasn't checked (`app/services/claims.py`, `_check_frozen_limit`). The
  Polaris feed still accepts a policy with no limits listed (`app/legacy/polaris.py`). Since Week
  3, the claim page tells the adjuster when a limit never came over and drafts a request to
  underwriting (T18), but the approval itself still isn't stopped.
- **Proposed fix:** an approval with no limit to check against is refused, or needs a second
  person's sign-off and a written reason. Policies arriving with no limits are flagged on the
  System page; the feed's file rules don't change. Best done together with risk 4.
- **Effort:** S.
- **Who decides:** you: refuse, or allow with a second sign-off.

### 9. A claim that's ready for decision can't go back

- **Today:** unchanged. "Ready for decision" leads nowhere except a decision (`app/domain.py`,
  `ALLOWED_TRANSITIONS`).
- **Proposed fix:** an adjuster can send a ready claim back to "evidence required" with a written
  reason, saved in the history like any other move.
- **Effort:** S.
- **Who decides:** you. It's a change to your claims process.

### 10. Changed partner resends are thrown away

- **Today:** unchanged. When a partner resends a claim with different details, the desk counts it
  and writes an audit entry, but keeps none of the new details (`app/legacy/fnol_v1.py`). The
  System page shows only the count.
- **Proposed fix:** the resent details are kept next to the claim, never replacing the original,
  and the claim page and Open work say "the partner resent this claim with different details",
  showing what changed. The reply to the partner, part of the 2019 format, stays exactly the same.
- **Effort:** M.
- **Who decides:** you: who follows these up (the assigned adjuster seems natural).

## Low

### 11. Evidence can be added to a decided claim

- **Today:** unchanged. Adding a note doesn't check whether the claim is decided
  (`app/services/evidence.py`, `add`), and the Add evidence button still shows on decided claims.
- **Proposed fix:** we suggest allowing it, because late information can still matter, but
  marking each such note "added after the decision" on the claim page. Or refuse it, if you
  prefer.
- **Effort:** S.
- **Who decides:** you: label or refuse.

### 12. Payment instructions only go out when someone runs the send job

- **Today:** unchanged. The send job (`scripts/dispatch_outbox.py`) runs only by hand; nothing
  schedules it. The System page shows how many are waiting and since when.
- **Proposed fix:** run the job every few minutes on the live desk, with an alert if an
  instruction waits more than an hour. First, your payments team confirms they ignore a repeat of
  the same instruction, since a crash can send one twice.
- **Effort:** S. A setting on the live desk, no change to the desk itself.
- **Who decides:** your payments team, then whoever runs the live desk.

## Suggested order

1. **Today, settings only:** whoever runs the live desk turns off the sample-data reload and takes
   a backup (3), confirms both keys are private (2), and keeps the desk inside your network (1).
2. **Next, the urgent three in code:** the start-up fix (3) and the key check (2), about two days
   together, then real sign-in (1), one to two weeks.
3. **Then the two high risks:** the right limit (4), together with claims that have no usable
   limit (8), then evidence sign-off (5).
4. **Then the morning hand-out** (6), the job you told us takes your supervisors' mornings.
5. **Then the rest of the medium risks:** references (7) once your payments team has answered,
   the step back from ready for decision (9), and partner resends (10).
6. **Last, the low ones:** evidence on decided claims (11) and the send schedule (12). The
   schedule can move earlier as soon as your payments team confirms repeats are safe.

Every fix keeps what we said we can't break: the 2019 partner format, the Polaris feed's file
rules, payment instructions that may arrive twice, and history that's never rewritten.

## What we need from you

1. Who runs the live desk, so the three settings can happen today (still open from Week 1,
   question 5).
2. Which company sign-in your IT team wants the desk to use, and who gets which role (1).
3. For approvals: is the deductible taken off before the limit check, and is an over-limit or
   unchecked amount refused or sent for a second sign-off (4, 8)?
4. How strict evidence sign-off should be (5).
5. Who hands out work, and how new claims are assigned (6).
6. A contact in your payments team for the references and the send schedule (7, 12).
7. Yes or no on the step back from ready for decision (9), who follows up partner resends (10),
   and label or refuse for late evidence (11).

## Working assumptions until you answer (open)

Dana asked on 24 Dec to keep each open item written as a working assumption, marked open. None of
these is a decision, and nothing below is built. Each one changes as soon as you answer.

1. **Who runs the live desk:** open. Until we know, we assume risks 1 to 3 apply to the live desk
   right now, so the three no-code settings stay the first thing we hand over.
2. **Company sign-in:** open. No sign-in work starts; we assume the desk stays reachable only
   inside your network.
3. **Approvals (4, 8):** open. Today's checks stay as they are. If we have to plan before you
   answer, we plan for the deductible taken off before the check, and for an over-limit or
   unchecked amount going to a second sign-off rather than being refused.
4. **Evidence sign-off (5):** open. We plan for the first rule only: nobody verifies a note they
   added.
5. **Handing out work (6):** open. Open work stays as it is today (open claims, the first 50),
   and nobody is assigned claims until you name who hands them out.
6. **Payments contact (7, 12):** open. References and the send job stay as they are today; the
   send job keeps running only by hand.
7. **Ready for decision, partner resends, late evidence (9, 10, 11):** open. We plan for yes on
   the step back, the assigned adjuster following up resends, and late evidence allowed but
   labelled "added after the decision". Today the desk does none of these.
