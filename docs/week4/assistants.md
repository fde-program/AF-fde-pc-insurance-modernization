# Week 4: the two assistants (Bea, 29 Dec)

Status: draft, 29 Dec 2026, written for Bea Lindqvist's email of 29 Dec, 3:26 PM ("Changes to
your storm tickets") and Dana Whitfield's rule update the same minute ("what the AI may read").
Goes to Bea with the changed tickets on the morning of Wed 30 Dec. Tickets: [T26 to T38](../tickets/README.md).
Build plan: [build-plan.md](build-plan.md).

## What changed, and why

Our step list said there is no agent in the overnight run, and Bea approved it on 28 Dec. On
29 Dec she wrote that it leaves her people doing the thinking on the hard files, for three reasons:

- every file is missing something different, and what's needed changes once somebody reads the notes;
- one paper often says which one to open next, and a set list of steps opens the same things every time;
- whoever writes to a customer can't know we have doubts, because it shows.

So she asks for two assistants, each an AI agent: it decides what to open next from what it just
read, and it stops when the question is answered or an adjuster has to take over. Dana's update
lets the AI read the made-up claims, notes and papers once personal details are taken out (photos
are still masked and checked by a person first).

Nothing about who decides moves. Only an adjuster decides a claim and sends that decision.

## The run, start to finish

1. **Fixed checks first, as approved** (T29 completeness rules, T31 flags, T33 holds and limits,
   T38 policy on the loss date, T30 photo look). Most storm files are simple, and these settle them.
2. **If the fixed checks can't settle the file**, the two assistants run, apart from each other:
   - the **file assistant** (T29, T37) gets the file complete;
   - the **review assistant** (T31, with T35's look-ups) follows up what doesn't add up.
3. **Every file ends on an adjuster's desk** ready to decide: what was found, where it came from,
   and the next message drafted.

They never talk to each other. The graph runs them as two separate steps with separate tools, and
the only thing that joins them is the adjuster's page.

## The file assistant (getting a file complete)

**For:** a file the completeness rules can't settle. It works out what's missing, looks in the file
before it asks, and asks the right person for one named thing, or tells the adjuster the file is ready.

**Reads (its tools, all read-only except the last two):**

| Tool | What it returns |
| --- | --- |
| `file_papers` | This claim's papers that `desk_may_read` allows: id, kind, date, who sent it. Never a paper marked `no`, or its title |
| `read_papers` | The text of up to five named papers at once, personal details taken out (below) |
| `photo_notes` | What the photo look already said about each cleared photo (saved, never a new call) |
| `people_on_claim` | Roles only (policyholder, contractor, partner, public adjuster), each with a party key; no contact details |
| `asked_so_far` | Requests already sent and replies received, with dates and how many asks are left. Never a `hold_reason` |
| `missing_by_rule` | What the fixed completeness rules still find missing, most important first |
| `draft_request` | Drafts one request for one named item to one role, from the fixed templates |
| `finish` | `ready`, `waiting` (with what and since when) or `to_adjuster` (with why) |

**Never sees:** an older claim, a flag, a finding of the review assistant, a hold reason, coverage
amounts, or a paper marked `desk_may_read: no`. A test asks every one of its tools for these and
finds none.

**Sending:** the limits stay as Bea set them (rule 6): a policyholder is asked at most once a day and
three times in all, in fixed wording. Any other question, to the policyholder, a contractor or a
partner, is drafted and the adjuster sends it. A flagged claim gets no request until an adjuster has
looked at it (rule 7). A claim on hold gets nothing, and the assistant only learns "with the adjuster".

**Simpler version we looked at:** the fixed completeness rules and a template request (what Bea
approved on 28 Dec). **Where it falls short: RB-7905** (roof over the side porch). The rules ask the
policyholder for a photo of the porch down. The policyholder has already said there's nothing left to
photograph and their phone is gone, and the contractor only saw the job after it was cleared. The
partner's night crew made the porch safe at 2 AM and a haulage firm took the timber away, so they
are the ones who saw it. The assistant drafts a question to the partner for the adjuster to send,
and follows the answer to whoever it names. **Also RB-7911**: the rules ask for a photo of the back
bedroom, because no picture is named for it. But the picture sent as `bathroom.jpg` shows a room with
green striped wallpaper and the pane out, and the customer later says the back bedroom has the old
green stripe. The right answer is to ask nobody and say which picture and which message show it.

## The review assistant (what doesn't add up)

**For:** a file where a fixed check leaves a question open, or where the photos, papers and story
don't match. It follows the question up and leaves the adjuster a short note on what it found, or
what cleared it.

**Reads (its tools, all read-only except the last):**

| Tool | What it returns |
| --- | --- |
| `open_checks` | The fixed checks' flags and open questions for this claim, each with its rule and source |
| `file_papers`, `read_papers` | All of this claim's papers, personal details taken out |
| `photo_notes` | The saved photo looks; it may ask for one Sonnet second look when Haiku was unsure or the photo and papers disagree |
| `policy_on_loss_date` | The policy wording and limits as they stood that day, through `coverage_view` (T38) |
| `past_claims` | Claim number, date, cause and part for older claims on this policy or home. No status, reason or amount paid |
| `open_past_claim` | One older claim's papers and photos. It must give its reason first; the reason is kept with the look-up |
| `repair_records` | Work records on the home (`cs_work_records`) |
| `write_note` | The adjuster's note: what doesn't match or what cleared it, each point with its source paper or photo, and what isn't known |

**Never does:** contact anyone outside, draft a customer message, or change a claim. It has no tool
for those. Its note goes to the adjuster only, never to the file assistant or a customer. It never
says what anyone intended and never uses the word fraud. It never asks a model whether a photo is
made up; it compares the photo with what else is on file.

**Older claims:** one at a time, reason written first (rule 2). `AS400-000000` is never matched or
read as a reference. Claim 250902's limit shows as not migrated with the client's sentence.

**Simpler version we looked at:** the fixed checks alone (T31 as approved). **Where it falls short:
RB-7904** (gutter and board down). Two worries come up: the gutter firm was out three days before
the storm, and a 2024 claim on the same board was turned down for rot. Left as they are, both go to
the adjuster as doubts about an honest customer. The assistant reads the firm's visit record and its
26 October picture (gutter straight and sound), opens the 2024 claim (reason: same part of the
house), finds the repair record showing the gutter and board were replaced in August 2024, and ends
with no flag and a note on what cleared each worry. **Also RB-7909** (west slope shingles): the new
Tallgrass estimate (14 squares and three vent caps, $6,570) is the same work and total as the
estimate on the 2025 claim JVM-CL-258001, which was paid, and the roofer says the estimate number is
from its 2025 book. The fixed checks look at this storm's papers and don't open a 2025 claim. The
assistant opens it, says why first, and leaves a flag for the adjuster only, with the two papers that
match and what it can't prove.

## Models

- **Claude Haiku 5.5** runs both assistants and reads each photo once (rule 3).
- **Claude Sonnet 5.6** takes a second look at a photo when Haiku is unsure, or when the photo and
  the papers disagree. Same masked copy, same fixed question.
- Both through the FDE gateway's Anthropic route. With the model off, the fixed checks still run and
  every file the assistants would have taken goes to the adjuster with what the checks found.

## Personal details out before the AI reads (Dana, 29 Dec)

Paper and message text is cleaned in plain code before any assistant sees it:

- the policyholder's name (from the claim) and every name in `cs_storm_people` become a role
  ("the policyholder", "the contractor", "the partner");
- street addresses, phone numbers, email addresses and policy numbers become `[address]`, `[phone]`,
  `[email]`, `[policy]`;
- `AS400-` references are removed;
- photos stay as they are: masked, checked by a second person, and refused if they have no agreed
  box list (T28). A photo marked `photo_waiting` is never opened.

A test runs every tool on every add-on claim and checks the returned text for each person's name,
street, phone and email. The model's raw replies stay out of the logs (Nadia's points stand).

## Limits

- At most **15 look-ups** for each assistant on each claim (the longest add-on file needs about ten).
  At the limit it stops and hands the claim to the adjuster with what's known.
- Papers asked for together when they're already known to be needed (one call, not five).
- The claim's token budget and the day's call limit from T33 still hold. A run that hits either
  goes to the adjuster.

## How we'll know it works (Thursday)

- The first 12 storm claims from start to finish, then the 28 practice files.
- The add-on folders as tests, with the folder names and pages kept away from the assistants:
  clean files end with no ask and no flag; a missing item is found in the file or asked of the right
  person once; honest mix-ups raise no doubt about the customer; possible-fraud files get a flag
  for the adjuster only, with sources; looks-wrong-but-fine files end with no flag and a note on
  what cleared them; underway files send nothing already asked today, no fourth ask, and nothing on hold.
- One claim first, its cost read, then a folder (the pack's advice).
- Tests use saved model answers; real calls only for the runs we look at.
